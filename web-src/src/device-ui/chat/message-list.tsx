import { useEffect, useLayoutEffect, useRef } from "react"
import { Empty, EmptyDescription, EmptyHeader } from "@/components/ui/empty"
import { Spinner } from "@/components/ui/spinner"
import { cn } from "@/lib/utils"
import type { Turn } from "../feed"

// 대화 목록 (3b 에서 shadcn.io AI message 로 바꿀 자리). 받는 것: 차례 · 일하는 중 · 멈춤 글.

function Bubble({ me, wait, err, children }: { me?: boolean; wait?: boolean; err?: boolean; children: string }) {
  return (
    <div className={cn("flex", me ? "justify-end" : "justify-start")} data-role={me ? "me" : "ai"}>
      <div
        className={cn(
          "max-w-[86%] rounded-2xl px-3.5 py-2 text-[15px] leading-relaxed break-words whitespace-pre-wrap select-text",
          me ? "rounded-br-md bg-primary text-primary-foreground" : "rounded-bl-md bg-muted text-foreground",
          wait && "text-muted-foreground",
          err && "bg-destructive/10 text-destructive",
        )}
      >
        {children}
      </div>
    </div>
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
      className="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto overscroll-contain px-4 py-3"
      role="log"
      aria-live="polite"
      aria-label="대화"
      data-slot="message-list"
    >
      {empty ? (
        <Empty className="my-auto border-0 p-4">
          <EmptyHeader>
            <EmptyDescription>
              {loading ? <Spinner className="mx-auto" /> : sid ? "아직 대화가 없어요." : "할 일을 적으면 PC 에 새 세션이 열려요."}
            </EmptyDescription>
          </EmptyHeader>
        </Empty>
      ) : (
        <>
          {turns.map((t, i) => (
            <div key={i} className="flex flex-col gap-2">
              {t.me ? <Bubble me>{t.me}</Bubble> : null}
              {t.answer ? <Bubble>{t.answer}</Bubble> : t.mid ? <Bubble wait>{t.mid}</Bubble> : null}
            </div>
          ))}
          {working ? (
            <div className="flex items-center gap-2 px-1 text-sm text-muted-foreground" data-role="working">
              <Spinner />
              일하는 중…
            </div>
          ) : null}
          {stalled ? <Bubble err>{stalled}</Bubble> : null}
        </>
      )}
    </div>
  )
}
