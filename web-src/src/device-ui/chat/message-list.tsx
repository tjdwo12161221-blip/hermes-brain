import { useEffect, useLayoutEffect, useRef, type ReactNode } from "react"
import { Button } from "@/components/ui/button"
import { Empty, EmptyDescription, EmptyHeader } from "@/components/ui/empty"
import { Message, MessageContent, MessageGroup } from "@/components/ui/message"
import { Spinner } from "@/components/ui/spinner"
import { cn } from "@/lib/utils"
import { device, type DeviceView } from "../bridge"
import type { Turn } from "../feed"
import { FileList } from "./file-list"
import { dropNext, RichText } from "./rich-text"

// 대화 목록 = shadcn.io Message (내 말 align="end" · AI 말 start). 말풍선은 작은 Bubble 하나 (shadcn.io bubble 부품 자리).
// 받는 것: 차례 · 일하는 중 · 멈춤 글 · 기기 뷰어 상태 (답 속 파일 줄 = FileList).
// 1.4.16: 「일하는 중」 줄은 글 칸 위 자리 (side-panel) 로 옮김. 내가 멈춘 것 (뇌 note 「멈춤」) = 회색 안내, 그 밖 멈춤 = 빨간 오류.
// 내 말 칸의 「↳ …」 = 사람이 안 쓴 말 (넘겨받은 지시 · 자동 알림 · 기기 답, 뇌가 한 줄로 줄임) → 작은 회색 글.

function Bubble({ me, wait, err, children }: { me?: boolean; wait?: boolean; err?: boolean; children: ReactNode }) {
  return (
    <div
      className={cn(
        "max-w-[86%] rounded-2xl px-3.5 py-2 text-[15px] leading-relaxed break-words select-text",
        typeof children === "string" && "whitespace-pre-wrap",
        me ? "rounded-ee-md bg-primary text-primary-foreground" : "self-start rounded-es-md bg-muted text-foreground",
        wait && "text-muted-foreground",
        err && "bg-destructive/10 text-destructive",
      )}
      data-slot="bubble"
    >
      {children}
    </div>
  )
}

function Say({ me, wait, err, children }: { me?: boolean; wait?: boolean; err?: boolean; children: ReactNode }) {
  return (
    <Message align={me ? "end" : "start"} data-role={me ? "me" : "ai"}>
      <MessageContent>
        <Bubble me={me} wait={wait} err={err}>
          {children}
        </Bubble>
      </MessageContent>
    </Message>
  )
}

export function MessageList({
  sid,
  turns,
  working,
  stalled,
  loading,
  more,
  onMore,
  view,
  emptyText,
  hideNext,
}: {
  emptyText?: string
  hideNext?: boolean // 아래에 「▸ 다음」 버튼이 떠 있음 → 마지막 답의 그 줄은 숨김 (기기 화면과 같게)
  sid: string
  turns: Turn[]
  working: boolean
  stalled: string | null
  loading: boolean
  more?: boolean
  onMore?: () => void
  view: DeviceView | null
}) {
  const box = useRef<HTMLDivElement>(null)
  const atEnd = useRef(true)
  const last = useRef("")
  const count = useRef(0)
  const keep = useRef(-1)                  // 「이전 대화 더 보기」 누를 때 아래 끝에서의 거리 → 앞이 붙어도 보던 자리 그대로

  // 끝에 붙어 있었으면 · 칸이 바뀌면 맨 아래로
  useLayoutEffect(() => {
    const b = box.current
    if (!b) return
    if (keep.current >= 0 && last.current === sid) {
      if (turns.length !== count.current) {
        b.scrollTop = b.scrollHeight - keep.current
        keep.current = -1
      }
    } else if (atEnd.current || last.current !== sid) b.scrollTop = b.scrollHeight
    if (last.current !== sid) keep.current = -1
    last.current = sid
    count.current = turns.length
  })
  useEffect(() => {
    const b = box.current
    if (!b) return
    const on = () => {
      atEnd.current = b.scrollHeight - b.scrollTop - b.clientHeight < 40
    }
    b.addEventListener("scroll", on, { passive: true })
    return () => b.removeEventListener("scroll", on)
  }, [])

  const empty = !turns.length && !working && !stalled
  return (
    <div
      ref={box}
      className="flex min-h-0 flex-1 flex-col overflow-y-auto overscroll-contain px-4 py-3"
      role="log"
      aria-live="polite"
      aria-label="대화"
      data-slot="message-list"
    >
      {empty ? (
        <Empty className="my-auto border-0 p-4">
          <EmptyHeader>
            <EmptyDescription>
              {loading ? (
                <Spinner className="mx-auto" aria-label="대화 불러오는 중" />
              ) : emptyText ? (
                emptyText
              ) : sid ? (
                "아직 대화가 없어요."
              ) : (
                "PC 에서 세션을 열면 여기 생겨요."
              )}
            </EmptyDescription>
          </EmptyHeader>
        </Empty>
      ) : (
        <MessageGroup>
          {more && onMore ? (
            <Button
              variant="ghost"
              size="sm"
              className="self-center text-muted-foreground"
              onClick={() => {
                const b = box.current
                keep.current = b ? b.scrollHeight - b.scrollTop : -1
                onMore()
              }}
            >
              이전 대화 더 보기
            </Button>
          ) : null}
          {turns.map((t, i) => (
            <MessageGroup key={i}>
              {t.me && t.me.startsWith("↳") ? (
                <Message align="end" data-role="machine">
                  <MessageContent>
                    <p className="max-w-[86%] self-end truncate px-1 text-xs text-muted-foreground" title={t.me}>
                      {t.me}
                    </p>
                  </MessageContent>
                </Message>
              ) : t.me ? (
                <Say me>{t.me}</Say>
              ) : null}
              {t.answer ? (
                <Say>
                  <RichText text={hideNext || i < turns.length - 1 ? dropNext(t.raw) : t.raw} />
                </Say>
              ) : t.mid ? (
                <Say wait>{t.mid}</Say>
              ) : null}
              {t.raw ? <FileList sid={sid} files={device()?.files(t.raw) ?? []} view={view} /> : null}
            </MessageGroup>
          ))}
          {stalled === "멈춤" ? (
            <Say wait>내가 멈춤 · 이어서 말하면 다시 시작해요</Say>
          ) : stalled ? (
            <Say err>{stalled}</Say>
          ) : null}
        </MessageGroup>
      )}
    </div>
  )
}
