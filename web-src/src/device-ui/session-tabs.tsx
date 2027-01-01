import { useEffect, useRef } from "react"
import { PlusIcon } from "lucide-react"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { cn } from "@/lib/utils"
import { AddSession } from "./add-session"
import { device, type DeviceSnap, type DeviceTab } from "./bridge"

// 세션 칸 = 기기의 세션 칸 (앱 칸은 없음). 고르면 기기도 그 칸으로, 기기에서 넘기면 여기도 따라옴.
// 맨 앞 「＋ 새 세션」 = 옆 칸에만 있음 (기기 화면엔 없음, 12/18 결정). 고르면 글로 새 세션을 염 (/api/new).
// 줄 끝 「＋」 = 아직 기기에 안 보이는 PC 세션 더하기 (add-session.tsx).

export const NEW = "@new"

// 기기 불빛과 같은 색: 일하는 중 = 파랑 (숨쉼) · 답 기다림 = 주황 · 새 답 = 초록 · 멈춤 = 빨강 (1.6.12)
function dotOf(t: DeviceTab) {
  if (t.state === "working") return "bg-[#0a84ff] animate-pulse"
  if (t.state === "question") return "bg-[#ff9f0a]"
  if (t.state === "stalled") return "bg-destructive"
  if (t.unseen) return "bg-[#34c759]"
  return ""
}

const STATE_TEXT: Record<string, string> = { working: "일하는 중", question: "답 기다림", stalled: "멈춤" }

export function Logo({ kind, className }: { kind: string; className?: string }) {
  const src = device()?.logo(kind) ?? ""
  if (src) return <img src={src} alt="" className={cn("size-4 shrink-0 rounded-[23%] object-contain", className)} />
  return (
    <span className={cn("flex size-4 shrink-0 items-center justify-center rounded-[23%] bg-muted-foreground text-[10px] font-bold text-background", className)}>
      {(kind.charAt(0) || "?").toUpperCase()}
    </span>
  )
}

export function SessionTabs({ snap, isNew, onNew }: { snap: DeviceSnap; isNew: boolean; onNew: (on: boolean) => void }) {
  // 폰처럼 좁으면 탭이 몇 개만 보임 → 고른 탭이 바뀌거나 탭 차례가 바뀌면 (묻는 세션 = 맨 앞) 그 탭을 화면 안으로 (탭 줄만 옆으로 밀림)
  const list = useRef<HTMLDivElement>(null)
  const cur = isNew || !snap.current ? "" : snap.current
  const order = snap.tabs.map((t) => t.id).join("\n")
  useEffect(() => {
    const el = list.current?.querySelector<HTMLElement>(`[data-sid="${CSS.escape(cur)}"]`)
    const box = list.current
    if (!el || !box) return
    const l = el.offsetLeft - box.offsetLeft
    if (l < box.scrollLeft || l + el.offsetWidth > box.scrollLeft + box.clientWidth)
      box.scrollTo({ left: Math.max(0, l - 8), behavior: "smooth" })
  }, [cur, order])
  return (
    <div className="flex min-w-0 items-center gap-1">
      <Tabs
        value={isNew || !snap.current ? NEW : snap.current}
        onValueChange={(v, d) => {
          if (d.reason !== "none" || !v) return
          if (v === NEW) return onNew(true)
          onNew(false)
          device()?.select(String(v))
        }}
        className="min-w-0 flex-1"
      >
        <TabsList
          ref={list}
          aria-label="세션"
          activateOnFocus
          className="hd-noscroll h-auto w-full justify-start overflow-x-auto rounded-xl group-data-horizontal/tabs:h-auto"
        >
          <TabsTrigger value={NEW} className="h-11 flex-none gap-1.5 px-3 md:h-8" data-sid="" aria-label="새 세션">
            <span className="flex size-4 items-center justify-center rounded-[23%] bg-primary text-primary-foreground">
              <PlusIcon className="size-3!" strokeWidth={3} />
            </span>
            <span className="md:hidden">새로</span>
            <span className="max-md:hidden">새 세션</span>
          </TabsTrigger>
          {snap.tabs.map((t) => {
            const dot = dotOf(t)
            const st = STATE_TEXT[t.state] ?? (t.unseen ? "새 답" : "")
            return (
              <TabsTrigger
                key={t.id}
                value={t.id}
                title={t.acct ? `${t.title} · ${t.acct}` : t.title}
                className="h-11 max-w-36 flex-none gap-1.5 px-2.5 md:h-8 md:max-w-56 md:px-3"
                data-sid={t.id}
                onClick={() => {
                  // 기기가 앱 칸이면 옆 칸은 마지막 세션이 이미 골라져 있음 → 같은 탭을 눌러도 기기를 그 칸으로
                  if (t.id === snap.current) {
                    onNew(false)
                    device()?.select(t.id)
                  }
                }}
              >
                <Logo kind={t.kind} />
                <span className="min-w-0 truncate">{t.title}</span>
                {t.acct ? <span className="shrink-0 text-xs font-normal text-muted-foreground">{t.acct}</span> : null}
                {dot ? <span className={cn("size-2 shrink-0 rounded-full", dot)} aria-hidden data-dot={t.state || "new"} /> : null}
                {st ? <span className="sr-only">{st}</span> : null}
              </TabsTrigger>
            )
          })}
        </TabsList>
      </Tabs>
      <AddSession />
    </div>
  )
}
