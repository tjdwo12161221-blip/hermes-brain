import { useEffect, useLayoutEffect, useRef } from "react"
import { Empty, EmptyDescription, EmptyHeader } from "@/components/ui/empty"
import { Message, MessageContent, MessageGroup } from "@/components/ui/message"
import { Spinner } from "@/components/ui/spinner"
import { cn } from "@/lib/utils"
import type { Turn } from "../feed"

// 대화 목록 = shadcn.io Message (내 말 align="end" · AI 말 start). 말풍선은 작은 Bubble 하나 (shadcn.io bubble 부품 자리).
// 받는 것: 차례 · 일하는 중 · 멈춤 글.

function Bubble({ me, wait, err, children }: { me?: boolean; wait?: boolean; err?: boolean; children: string }) {
  return (
    <div
      className={cn(
        "max-w-[86%] rounded-2xl px-3.5 py-2 text-[15px] leading-relaxed break-words whitespace-pre-wrap select-text",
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

function Say({ me, wait, err, children }: { me?: boolean; wait?: boolean; err?: boolean; children: string }) {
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
}: {
  sid: string
  turns: Turn[]
  working: boolean
  stalled: string | null
  loading: boolean
}) {
  const box = useRef<HTMLDivElement>(null)
  const atEnd = useRef(true)
  const last = useRef("")

  // 끝에 붙어 있었으면 · 칸이 바뀌면 맨 아래로
  useLayoutEffect(() => {
    const b = box.current
    if (!b) return
    if (atEnd.current || last.current !== sid) b.scrollTop = b.scrollHeight
    last.current = sid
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
              ) : sid ? (
                "아직 대화가 없어요."
              ) : (
                "할 일을 적으면 PC 에 새 세션이 열려요."
              )}
            </EmptyDescription>
          </EmptyHeader>
        </Empty>
      ) : (
        <MessageGroup>
          {turns.map((t, i) => (
            <MessageGroup key={i}>
              {t.me ? <Say me>{t.me}</Say> : null}
              {t.answer ? <Say>{t.answer}</Say> : t.mid ? <Say wait>{t.mid}</Say> : null}
            </MessageGroup>
          ))}
          {working ? (
            <Message data-role="working">
              <MessageContent className="flex-row items-center gap-2 px-1 text-muted-foreground">
                <Spinner aria-hidden="true" role="presentation" />
                일하는 중…
              </MessageContent>
            </Message>
          ) : null}
          {stalled ? <Say err>{stalled}</Say> : null}
        </MessageGroup>
      )}
    </div>
  )
}
