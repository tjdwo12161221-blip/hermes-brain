import { useState } from "react"
import { MessageSquareIcon, MonitorIcon, SmartphoneIcon } from "lucide-react"
import { cn } from "@/lib/utils"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Popover, PopoverContent, PopoverDescription, PopoverTitle, PopoverTrigger } from "@/components/ui/popover"
import { Separator } from "@/components/ui/separator"
import { Spinner } from "@/components/ui/spinner"
import deviceImg from "./assets/device.webp"
import { api, CLI, errText } from "./api"
import { Cmd, QrImage, QrTimer, useQr } from "./bits"
import { useBrain } from "./brain"
import { isOn } from "./format"
import type { QrData } from "./types"

export function Header() {
  const { S, down } = useBrain()
  const u = S?.update || {}
  const ver = u.current || S?.version || ""
  return (
    <header className="flex items-center gap-2.5">
      <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">Hermes</h1>
      <Badge variant="outline" className="h-7 gap-1.5 px-2.5 text-sm">
        <span className={cn("size-2 rounded-full", !S && !down ? "bg-muted-foreground/50" : down ? "bg-destructive" : "bg-success")} aria-hidden="true" />
        {down ? "PC 와 끊김" : S ? "PC 연결됨" : "확인 중"}
      </Badge>
      {ver && (
        <span className="ml-auto truncate text-sm text-muted-foreground">
          {ver}
          {u.newer && u.latest ? <span className="text-info-foreground"> · 새 판 {u.latest}</span> : u.latest ? " · 최신" : ""}
        </span>
      )}
    </header>
  )
}

function useCounts() {
  const { S, dev } = useBrain()
  const rows = (dev?.sessions || []).filter((s) => !s.id.endsWith(":_") && s.state !== "stalled") // 상태 줄 (로그인 풀림 등) 은 뺌
  const have = !!dev?.sessions
  return {
    have,
    shown: rows.length,
    working: rows.filter((s) => s.state === "working").length,
    asking: rows.filter((s) => s.state === "question").length,
    ai: S ? S.agents.filter((a) => isOn(a, S.gemini.consent)).length : 0,
  }
}

const NO_DEVICE = "이 판엔 가상 기기 화면이 없어요"

function OpenHere({ can, chat, className, children }: { can: boolean; chat?: boolean; className?: string; children: React.ReactNode }) {
  const cls = cn("h-11 gap-2 px-4", className)
  if (!can)
    return (
      <Button size="lg" variant={chat ? "outline" : "default"} className={cls} disabled>
        {children}
      </Button>
    )
  return (
    <Button size="lg" variant={chat ? "outline" : "default"} className={cls} nativeButton={false} render={<a href={chat ? "/device?chat=1" : "/device"} />}>
      {children}
    </Button>
  )
}

export function Hero() {
  const { S, down } = useBrain()
  const c = useCounts()
  const can = !!S && !down && S.device === true // 가상 기기 (/device) 는 뇌가 켜 둔 판만 · 연결 끊기면 못 엶
  const note = S && S.device === false ? NO_DEVICE : ""
  const sub = !c.have ? "" : c.asking ? "허락 기다림 " + c.asking : c.working ? "일하는 중 " + c.working : "기기에 보이는 세션 " + c.shown

  return (
    <Card className="gap-0 py-0">
      {/* 폰: 한 줄 */}
      <div className="flex items-center gap-3 p-3 sm:hidden">
        <img src={deviceImg} alt="" className="h-24 w-auto shrink-0 rounded-lg ring-1 ring-foreground/10" />
        <div className="min-w-0 flex-1">
          <div className="text-lg font-semibold">가상 기기</div>
          <div className={cn("truncate text-sm text-muted-foreground", c.asking > 0 && "text-warning-foreground")}>{note || sub}</div>
          <div className="mt-2 flex flex-wrap gap-2">
            <OpenHere can={can}>열기</OpenHere>
            <OpenHere can={can} chat>
              글로 대화
            </OpenHere>
          </div>
        </div>
      </div>

      {/* PC: 그림 + 단추 + 숫자 */}
      <div className="hidden sm:grid sm:grid-cols-[minmax(0,15rem)_1fr] lg:grid-cols-[minmax(0,20rem)_1fr]">
        <div className="flex items-center justify-center bg-muted p-6">
          <img src={deviceImg} alt="가상 기기 화면 예시" className="w-full max-w-64 rounded-xl shadow-sm ring-1 ring-foreground/10" />
        </div>
        <div className="flex min-w-0 flex-col gap-5 p-6">
          <div>
            <div className="text-2xl font-semibold tracking-tight">가상 기기</div>
            <p className="mt-1 text-muted-foreground">기기 없이 이 PC 에서 Hermes 화면으로 써요</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <OpenHere can={can}>
              <MonitorIcon />이 PC 에서 열기
            </OpenHere>
            <OpenHere can={can} chat>
              <MessageSquareIcon />글로 대화
            </OpenHere>
            <PhoneOpen can={can} />
          </div>
          {note && <p className="text-sm text-muted-foreground">{note}</p>}
          <Separator className="mt-auto" />
          <dl className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <Num n={c.shown} have={c.have} label="기기에 보이는 세션" />
            <Num n={c.working} have={c.have} label="일하는 중" />
            <Num n={c.asking} have={c.have} label="허락 기다림" warn />
            <Num n={c.ai} have={!!S} label="켜진 AI" />
          </dl>
        </div>
      </div>
    </Card>
  )
}

function Num({ n, have, label, warn }: { n: number; have: boolean; label: string; warn?: boolean }) {
  return (
    <div className="flex flex-col-reverse">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className={cn("text-2xl font-semibold tabular-nums", warn && n > 0 && "text-warning")}>{have ? n : "–"}</dd>
    </div>
  )
}

const PHONE_GONE = "시간이 지나 QR 을 지웠어요"

/** 「폰에서 열기」: PC 화면에만 QR 잠깐 (60 초) → 폰 카메라로 */
function PhoneOpen({ can }: { can: boolean }) {
  const [open, setOpen] = useState(false)
  const { qr, show, finish, busy, reset } = useQr(PHONE_GONE)
  const [hint, setHint] = useState("")
  const [setup, setSetup] = useState(false) // 폰용 주소가 아직 없음 → QR 보다 먼저 하는 법

  async function make() {
    busy()
    try {
      const d = await api<QrData>("phone", {})
      setHint(d.hint || "")
      setSetup(!!d.setup)
      show(d)
    } catch (e) {
      finish(errText(e))
    }
  }

  function onOpenChange(o: boolean) {
    setOpen(o)
    if (o) make()
    else reset() // 닫으면 QR 그림을 DOM 에서 지움
  }

  return (
    <Popover open={open} onOpenChange={onOpenChange}>
      <PopoverTrigger render={<Button variant="outline" size="lg" className="h-11 gap-2 px-4" disabled={!can} />}>
        <SmartphoneIcon />
        폰에서 열기
      </PopoverTrigger>
      <PopoverContent align="start" className="w-[min(22rem,calc(100vw-2rem))] p-3">
        {setup && open ? (
          <div className="flex flex-col gap-2 text-sm break-keep">
            <PopoverTitle>처음 한 번만 준비해요</PopoverTitle>
            <PopoverDescription className="sr-only">폰용 주소 만들기</PopoverDescription>
            <ol className="flex list-decimal flex-col gap-1.5 pl-5">
              <li>PC 와 폰에 테일스케일 (tailscale.com/download, 무료) 을 깔고 같은 계정으로 로그인</li>
              <li>PC 의 PowerShell 에 아래 한 줄</li>
            </ol>
            <Cmd text={CLI + " phone"} />
            <p>끝나면 「폰에서 열기」 를 다시 누르세요. 그때 뜨는 QR 을 폰으로 찍으면 돼요.</p>
            <Button variant="ghost" className="h-11 self-start px-2 text-xs text-muted-foreground" onClick={() => setSetup(false)}>
              SSH 포트 전달로 여는 QR 보기
            </Button>
          </div>
        ) : (
          <>
        <div className="flex items-center gap-3">
          <div className="flex size-32 shrink-0 items-center justify-center rounded-md bg-muted">
            {qr.data ? <QrImage svg={qr.data.svg} alt="폰에서 열기 QR" className="size-32" /> : qr.busy ? <Spinner className="size-5" /> : null}
          </div>
          <div className="flex min-w-0 flex-col gap-1">
            <PopoverTitle>폰 카메라로 찍기</PopoverTitle>
            <PopoverDescription className="text-xs">
              {qr.data ? hint || "PC 화면에만 잠깐 보여요" : qr.busy ? "만드는 중…" : qr.msg}
            </PopoverDescription>
            {qr.data && <p className="text-xs text-muted-foreground">PC 화면에만 · {Math.ceil(qr.left / 1000)} 초 뒤 사라짐</p>}
            {!qr.data && !qr.busy && qr.msg && (
              <Button variant="outline" className="mt-1 h-11 w-fit" onClick={make}>
                다시 만들기
              </Button>
            )}
          </div>
        </div>
        <QrTimer qr={qr} />
          </>
        )}
      </PopoverContent>
    </Popover>
  )
}
