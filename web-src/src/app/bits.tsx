import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react"
import { CheckIcon, CopyIcon } from "lucide-react"
import { cn } from "@/lib/utils"
import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Item, ItemActions, ItemContent, ItemDescription, ItemMedia, ItemTitle } from "@/components/ui/item"
import { Progress } from "@/components/ui/progress"
import claudeImg from "./assets/claude.png"
import geminiImg from "./assets/gemini.png"
import { svgUri } from "./format"
import type { QrData } from "./types"

export function Logo({ kind, label, className }: { kind?: string; label?: string; className?: string }) {
  if (kind === "claude") return <img src={claudeImg} alt="" className={cn("size-8 shrink-0 rounded-lg", className)} />
  if (kind === "gemini")
    return (
      <span className={cn("flex size-8 shrink-0 items-center justify-center rounded-lg bg-white ring-1 ring-foreground/10", className)}>
        <img src={geminiImg} alt="" className="size-5" />
      </span>
    )
  return (
    <Avatar className={cn("size-8 rounded-lg after:rounded-lg", className)}>
      <AvatarFallback className="rounded-lg">{(label || "?").slice(0, 1)}</AvatarFallback>
    </Avatar>
  )
}

/** 세션 색 (1.6.28): 뇌 colors.KEYS · 가짜 기기 SES_COLOR 와 같은 차례 · 같은 값 */
export const SES_COLOR = [
  { key: "orange", label: "주황", hex: "#E8590C" },
  { key: "blue", label: "파랑", hex: "#2F6FED" },
  { key: "green", label: "초록", hex: "#2E9E5B" },
  { key: "purple", label: "보라", hex: "#8B5CF6" },
  { key: "pink", label: "분홍", hex: "#E64980" },
  { key: "yellow", label: "노랑", hex: "#F2B705" },
]

export function SectionTitle({ children, right }: { children: ReactNode; right?: ReactNode }) {
  return (
    <div className="mb-2 flex items-baseline justify-between gap-3 px-1">
      <h2 className="text-sm font-medium text-muted-foreground">{children}</h2>
      {right}
    </div>
  )
}

/** 터미널에 붙여 넣을 명령 한 줄 + 복사 */
export function Cmd({ text, className }: { text: string; className?: string }) {
  const [ok, setOk] = useState(false)
  async function copy() {
    try {
      await navigator.clipboard.writeText(text)
      setOk(true)
      window.setTimeout(() => setOk(false), 2000)
    } catch {
      /* 못 하면 글을 직접 골라 복사 (select-all) */
    }
  }
  return (
    <div className={cn("flex w-full items-center gap-1 rounded-md bg-muted pl-3 text-left", className)}>
      <code className="min-w-0 flex-1 py-2 text-xs break-all select-all">{text}</code>
      <Button variant="ghost" size="icon" className="size-11 shrink-0" onClick={copy} aria-label={ok ? "복사했어요" : "명령 복사"}>
        {ok ? <CheckIcon /> : <CopyIcon />}
      </Button>
    </div>
  )
}

type Tone = "ok" | "bad" | "warn" | "blue" | "muted"

const DOT: Record<Tone, string> = {
  ok: "bg-success",
  bad: "bg-destructive",
  warn: "bg-warning",
  blue: "bg-info",
  muted: "bg-muted-foreground/50",
}

/** 상태 표 (● 글) */
export function StatusBadge({ tone, children, className }: { tone: Tone; children: ReactNode; className?: string }) {
  return (
    <Badge variant="outline" className={cn("gap-1.5 text-muted-foreground", tone === "bad" && "text-destructive", className)}>
      <span className={cn("size-1.5 rounded-full", DOT[tone])} aria-hidden="true" />
      {children}
    </Badge>
  )
}

/** 세션 상태 표 (색 바탕) */
export function StateBadge({ state, className }: { state?: string; className?: string }) {
  const w = STATE_WORD[state || ""]
  if (!w) return null
  return <Badge className={cn(w[1], className)}>{w[0]}</Badge>
}

export const STATE_WORD: Record<string, [string, string]> = {
  working: ["일하는 중", "bg-info/10 text-info-foreground"],
  question: ["허락 기다림", "bg-warning/15 text-warning-foreground"],
  stalled: ["멈춤", "bg-destructive/10 text-destructive"],
}

export function useMedia(q: string) {
  const [m, setM] = useState(() => window.matchMedia(q).matches)
  useEffect(() => {
    const mq = window.matchMedia(q)
    const f = () => setM(mq.matches)
    f()
    mq.addEventListener("change", f)
    return () => mq.removeEventListener("change", f)
  }, [q])
  return m
}

/** 넓은 화면 = 오른쪽 · 폰 = 아래에서 올라오는 시트 */
export function useSheetSide(): "right" | "bottom" {
  return useMedia("(min-width: 640px)") ? "right" : "bottom"
}

export const SHEET_CLS = "gap-0 overflow-y-auto data-[side=bottom]:max-h-[88dvh] data-[side=bottom]:rounded-t-xl data-[side=right]:w-full data-[side=right]:sm:max-w-md"

// ---- QR (그림으로만 · 시간이 지나면 DOM 에서 지움) ----

export interface Qr {
  data: QrData | null // 보이는 QR (없으면 그림 없음)
  busy: boolean
  left: number // 남은 밀리초
  total: number
  msg: string // 끝난 뒤 글 (시간 지남 · 연결됨)
  ok: boolean
}

const NO_QR: Qr = { data: null, busy: false, left: 0, total: 0, msg: "", ok: false }

export function useQr(expired: string) {
  const [qr, setQr] = useState<Qr>(NO_QR)
  const timer = useRef<number | undefined>(undefined)
  const stop = () => {
    window.clearInterval(timer.current)
    timer.current = undefined
  }
  useEffect(() => stop, [])

  const show = useCallback(
    (d: QrData) => {
      stop()
      const total = (d.expires_s || 60) * 1000
      const end = Date.now() + total
      setQr({ data: d, busy: false, left: total, total, msg: "", ok: false })
      timer.current = window.setInterval(() => {
        const left = end - Date.now()
        if (left <= 0) {
          stop()
          setQr({ ...NO_QR, msg: expired })
        } else setQr((q) => (q.data ? { ...q, left } : q))
      }, 200)
    },
    [expired],
  )
  const finish = useCallback((msg: string, ok = false) => {
    stop()
    setQr({ ...NO_QR, msg, ok })
  }, [])
  const busy = useCallback(() => {
    stop()
    setQr({ ...NO_QR, busy: true })
  }, [])
  const reset = useCallback(() => {
    stop()
    setQr(NO_QR)
  }, [])
  return { qr, show, finish, busy, reset }
}

export function QrImage({ svg, alt, className }: { svg: string; alt: string; className?: string }) {
  const src = useMemo(() => svgUri(svg), [svg])
  return <img src={src} alt={alt} className={cn("aspect-square rounded-md bg-white p-1.5", className)} />
}

export function QrTimer({ qr }: { qr: Qr }) {
  if (!qr.data) return null
  return (
    <div className="flex w-full items-center gap-3">
      <Progress value={(100 * qr.left) / (qr.total || 1)} aria-label="QR 남은 시간" className="flex-1" />
      <span className="w-12 shrink-0 text-right text-xs text-muted-foreground tabular-nums">{Math.ceil(qr.left / 1000)} 초</span>
    </div>
  )
}

/** 누르는 자리 44 px 이상 (모양은 shadcn 그대로, 보이지 않는 가장자리만 넓힘) */
export const SWITCH_HIT = "after:-inset-y-3.5"
export const TAB_HIT = "before:absolute before:inset-x-0 before:-inset-y-1"

/** 한 번 더 묻기 (shadcn.io Confirmation 모양 = Item + 단추 둘) */
export function Confirm(props: {
  icon: ReactNode
  title: string
  desc?: ReactNode
  yes: string
  danger?: boolean
  busy?: boolean
  onNo: () => void
  onYes: () => void
  className?: string
}) {
  return (
    <Item size="sm" variant="outline" className={props.className} role="alertdialog" aria-label={props.title}>
      <ItemMedia variant="icon" className={props.danger ? "text-destructive" : "text-warning"}>
        {props.icon}
      </ItemMedia>
      <ItemContent className="min-w-0">
        <ItemTitle>{props.title}</ItemTitle>
        {props.desc && <ItemDescription className="line-clamp-none">{props.desc}</ItemDescription>}
      </ItemContent>
      <ItemActions className="ms-auto max-sm:w-full max-sm:justify-end">
        <Button size="sm" variant="outline" className="h-11 px-3" onClick={props.onNo}>
          취소
        </Button>
        <Button size="sm" variant={props.danger ? "destructive" : "default"} className="h-11 px-3" onClick={props.onYes} isLoading={props.busy}>
          {props.yes}
        </Button>
      </ItemActions>
    </Item>
  )
}
