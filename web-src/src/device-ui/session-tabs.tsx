import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { cn } from "@/lib/utils"
import { device, type DeviceSnap, type DeviceTab } from "./bridge"

// 세션 칸 = 기기의 세션 칸 (앱 칸은 없음). 고르면 기기도 그 칸으로, 기기에서 넘기면 여기도 따라옴.

// 기기 불빛과 같은 색: 일하는 중 = 파랑 (숨쉼) · 물음 = 주황 · 새 답 = 초록
function dotOf(t: DeviceTab) {
  if (t.state === "working") return "bg-[#0a84ff] animate-pulse"
  if (t.state === "question") return "bg-[#ff9f0a]"
  if (t.unseen) return "bg-[#34c759]"
  return ""
}

const STATE_TEXT: Record<string, string> = { working: "일하는 중", question: "물음", stalled: "멈춤" }

function Logo({ kind }: { kind: string }) {
  const src = device()?.logo(kind) ?? ""
  if (src) return <img src={src} alt="" className="size-4 shrink-0 rounded-[23%] object-contain" />
  return (
    <span className="flex size-4 shrink-0 items-center justify-center rounded-[23%] bg-muted-foreground text-[10px] font-bold text-background">
      {(kind.charAt(0) || "?").toUpperCase()}
    </span>
  )
}

export function SessionTabs({ snap }: { snap: DeviceSnap }) {
  if (!snap.tabs.length) return null
  return (
    <Tabs
      value={snap.current}
      onValueChange={(v, d) => {
        if (d.reason === "none" && v) device()?.select(String(v))
      }}
      className="min-w-0"
    >
      <TabsList
        aria-label="세션"
        activateOnFocus
        className="hd-noscroll h-auto w-full justify-start overflow-x-auto rounded-xl group-data-horizontal/tabs:h-auto"
      >
        {snap.tabs.map((t) => {
          const dot = dotOf(t)
          const st = STATE_TEXT[t.state] ?? (t.unseen ? "새 답" : "")
          return (
            <TabsTrigger
              key={t.id}
              value={t.id}
              title={t.acct ? `${t.title} · ${t.acct}` : t.title}
              className="h-11 max-w-56 flex-none gap-1.5 px-3 md:h-8"
              data-sid={t.id}
              onClick={() => {
                // 기기가 앱 칸이면 옆 칸은 마지막 세션이 이미 골라져 있음 → 같은 탭을 눌러도 기기를 그 칸으로
                if (t.id === snap.current) device()?.select(t.id)
              }}
            >
              <Logo kind={t.kind} />
              <span className="min-w-0 truncate">{t.title}</span>
              {t.acct ? <span className="shrink-0 text-xs font-normal text-muted-foreground">{t.acct}</span> : null}
              {dot ? <span className={cn("size-2 shrink-0 rounded-full", dot)} aria-hidden /> : null}
              {st ? <span className="sr-only">{st}</span> : null}
            </TabsTrigger>
          )
        })}
      </TabsList>
    </Tabs>
  )
}
