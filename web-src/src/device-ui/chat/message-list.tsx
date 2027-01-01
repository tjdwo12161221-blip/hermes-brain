import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react"
import { ArrowDownIcon } from "lucide-react"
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
// 객관식으로 고른 답 (「↳ 고른 답 · …」) 은 내가 한 말이라 내 말풍선 (1.6.15).
// 1.4.18: 내가 말을 보내면 맨 아래로. 위로 올려 읽는 중에 새 글이 오면 「↓ 새 답」 단추. 긴 답이 오면 답의 첫 줄 (요약) 부터.
//         일하는 중 중간 글 (생각 칸) = 말풍선 대신 작은 회색 한 줄, 마지막 차례 · 일하는 중일 때만. 내가 멈춤 = 글 칸 위 자리 (side-panel).
//         답 속 파일 경로 = 아래 파일 카드가 있으니 본문에선 파일 이름만.

/** 파일 카드로 나오는 경로는 본문에서 이름만 (폰에서 긴 경로가 몇 줄씩 꺾여서) */
function shortPaths(raw: string, files: { path: string; name: string }[]) {
  let t = raw
  for (const f of files) if (f.path.length > f.name.length + 8) t = t.split(f.path).join(f.name)
  return t
}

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

const PICKED = "↳ 고른 답 · "
const isMachine = (me: string) => me.startsWith("↳") && !me.startsWith(PICKED)

function NoFeed({ onRetry }: { onRetry?: () => void }) {
  return (
    <span className="flex flex-wrap items-center justify-center gap-2 text-sm text-muted-foreground" role="status" data-slot="no-feed">
      대화를 못 읽었어요
      <Button variant="outline" size="sm" className="max-md:h-10" onClick={onRetry}>
        다시 읽기
      </Button>
    </span>
  )
}

export function MessageList({
  sid,
  turns,
  working,
  stalled,
  loading,
  failed,
  onRetry,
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
  failed?: boolean // 대화를 못 읽음 → 「다시 읽기」
  onRetry?: () => void
  more?: boolean
  onMore?: () => void
  view: DeviceView | null
}) {
  const box = useRef<HTMLDivElement>(null)
  const atEnd = useRef(true)
  const last = useRef("")
  const count = useRef(0)
  const keep = useRef(-1)                  // 「이전 대화 더 보기」 누를 때 아래 끝에서의 거리 → 앞이 붙어도 보던 자리 그대로
  const sig = useRef("")
  const [fresh, setFresh] = useState(false) // 위에서 읽는 중에 새 글이 옴
  const [far, setFar] = useState(false)     // 맨 아래에서 한참 위
  const lastT = turns[turns.length - 1]
  const sigNow = `${turns.length}|${lastT?.me.length ?? 0}|${lastT?.answer.length ?? 0}|${working ? 1 : 0}|${stalled ?? ""}`
  const toEnd = () => {
    const b = box.current
    if (!b) return
    b.scrollTop = b.scrollHeight
    atEnd.current = true
    setFresh(false)
    setFar(false)
  }

  // 끝에 붙어 있었으면 · 칸이 바뀌면 맨 아래로
  useLayoutEffect(() => {
    const b = box.current
    if (!b) return
    if (keep.current >= 0 && last.current === sid) {
      if (turns.length !== count.current) {
        b.scrollTop = b.scrollHeight - keep.current
        keep.current = -1
      }
    } else if (last.current !== sid) {
      b.scrollTop = b.scrollHeight
      atEnd.current = true
      setFresh(false)
    } else if (sig.current !== sigNow) {
      const prev = sig.current.split("|")
      const newTurn = turns.length > count.current && !!lastT?.me && !isMachine(lastT.me) && !lastT.answer
      const gotAnswer = !!lastT?.answer && prev[0] === String(turns.length) && prev[2] !== String(lastT.answer.length)
      const a = b.querySelector<HTMLElement>('[data-last-answer="1"]')
      if (newTurn) toEnd() // 내가 보낸 말
      else if (atEnd.current && gotAnswer && a && a.offsetHeight > b.clientHeight * 0.7) {
        b.scrollTop = Math.max(0, b.scrollTop + a.getBoundingClientRect().top - b.getBoundingClientRect().top - 12) // 긴 답 = 첫 줄부터
        atEnd.current = false
      } else if (atEnd.current) b.scrollTop = b.scrollHeight
      else if (sig.current) setFresh(true)
    }
    if (last.current !== sid) keep.current = -1
    last.current = sid
    count.current = turns.length
    sig.current = sigNow
  })
  useEffect(() => {
    const b = box.current
    if (!b) return
    const on = () => {
      const gap = b.scrollHeight - b.scrollTop - b.clientHeight
      atEnd.current = gap < 40
      if (atEnd.current) setFresh(false)
      setFar(gap > b.clientHeight * 1.5)
    }
    b.addEventListener("scroll", on, { passive: true })
    return () => b.removeEventListener("scroll", on)
  }, [])

  const empty = !turns.length && !working && !stalled
  return (
    <div className="relative flex min-h-0 flex-1 flex-col">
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
              ) : failed ? (
                <NoFeed onRetry={onRetry} />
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
          {failed ? <NoFeed onRetry={onRetry} /> : null}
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
              {t.me && isMachine(t.me) ? (
                <Message align="end" data-role="machine">
                  <MessageContent>
                    <p className="max-w-[86%] self-end truncate px-1 text-xs text-muted-foreground" title={t.me}>
                      {t.me}
                    </p>
                  </MessageContent>
                </Message>
              ) : t.me.startsWith(PICKED) ? (
                <Say me>
                  <span className="block text-xs opacity-80">고른 답</span>
                  {t.me.slice(PICKED.length)}
                </Say>
              ) : t.me ? (
                <Say me>{t.me}</Say>
              ) : null}
              {t.answer ? (
                <Message align="start" data-role="ai" data-last-answer={i === turns.length - 1 ? "1" : undefined}>
                  <MessageContent>
                    <Bubble>
                      <RichText text={shortPaths(hideNext || i < turns.length - 1 ? dropNext(t.raw) : t.raw, device()?.files(t.raw) ?? [])} />
                    </Bubble>
                  </MessageContent>
                </Message>
              ) : t.mid && working && i === turns.length - 1 ? (
                <p className="flex min-w-0 items-center gap-1.5 px-1 text-xs text-muted-foreground" data-role="mid">
                  <span className="size-1.5 shrink-0 animate-pulse rounded-full bg-muted-foreground" aria-hidden />
                  <span className="truncate">{t.mid}</span>
                </p>
              ) : null}
              {t.raw || t.files.length ? <FileList sid={sid} files={device()?.files([t.raw, ...t.files].join("\n")) ?? []} view={view} /> : null}
            </MessageGroup>
          ))}
          {stalled && stalled !== "멈춤" ? <Say err>{stalled}</Say> : null}
        </MessageGroup>
      )}
    </div>
      {fresh || far ? (
        <Button
          variant="secondary"
          size="sm"
          className="absolute bottom-3 left-1/2 h-9 -translate-x-1/2 rounded-full px-3.5 shadow-md"
          onClick={toEnd}
          data-slot="to-end"
        >
          <ArrowDownIcon aria-hidden="true" />
          {fresh ? "새 답" : "맨 아래로"}
        </Button>
      ) : null}
    </div>
  )
}
