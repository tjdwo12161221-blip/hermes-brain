import { useEffect, useRef, useState, type ReactNode } from "react"
import { ChevronRightIcon, ClockIcon, CpuIcon, PlusIcon, ShieldIcon, TabletSmartphoneIcon, XIcon } from "lucide-react"
import { cn } from "@/lib/utils"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Separator } from "@/components/ui/separator"
import { Sheet, SheetClose, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { Switch } from "@/components/ui/switch"
import { api, errText } from "./api"
import { QrImage, QrTimer, SHEET_CLS, SWITCH_HIT, useQr, useSheetSide } from "./bits"
import { useBrain } from "./brain"
import { ago, size } from "./format"
import type { QrData } from "./types"

type Which = "dev" | "allow" | "fw" | "ver" | null

/** 아래 작은 카드 넷: 실물 기기 · 허락 · 펌웨어 · 판 · 확인 (누르면 시트) */
export function More() {
  const { S } = useBrain()
  const [open, setOpen] = useState<Which>(null)
  const side = useSheetSide()
  const n = S?.devices.length ?? 0
  const lines = S?.doctor?.lines
  const bad = (lines || []).filter(([ok]) => !ok).length
  const fw = S?.fw?.v3 || S?.fw?.v1
  const u = S?.update || {}
  const ver = u.current || S?.version || ""

  const cards: { k: Exclude<Which, null>; icon: ReactNode; title: string; sub: ReactNode }[] = [
    { k: "dev", icon: <TabletSmartphoneIcon />, title: "실물 기기", sub: !S ? "" : S.devices_error ? <Bad>gate.json 확인</Bad> : "짝 " + n + (n ? "" : " · 더하기") },
    { k: "allow", icon: <ShieldIcon />, title: "허락", sub: !S ? "" : S.allow_all ? <Bad>다 허용 켜짐</Bad> : "다 허용 꺼짐" },
    {
      k: "fw",
      icon: <CpuIcon />,
      title: "펌웨어",
      sub: !S ? "" : S.crash_count ? <Bad>고장 기록 {S.crash_count}</Bad> : fw?.ver ? "받아 둠 · " + fw.ver : "받은 판 없음",
    },
    {
      k: "ver",
      icon: <ClockIcon />,
      title: "판 · 확인",
      sub: !S ? "" : u.newer && u.latest ? <span className="text-blue-600 dark:text-blue-400">새 판 {u.latest}</span> : !lines ? ver + " · 확인 중" : bad ? <Bad>{ver} · 확인 {bad} 건</Bad> : ver + " · 모두 정상",
    },
  ]

  return (
    <>
      <div className="grid grid-cols-1 gap-3 min-[400px]:grid-cols-2 lg:grid-cols-4">
        {cards.map((c) => (
          <Card key={c.k} className="py-0">
            <button type="button" onClick={() => setOpen(c.k)} disabled={!S} className="flex min-h-16 w-full items-center gap-3 px-4 py-3 text-left outline-none hover:bg-muted/50 focus-visible:bg-muted disabled:opacity-60">
              <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-muted text-muted-foreground [&_svg]:size-4.5">{c.icon}</span>
              <span className="min-w-0 flex-1">
                <span className="block font-medium">{c.title}</span>
                <span className="block truncate text-xs text-muted-foreground">{c.sub}</span>
              </span>
              <ChevronRightIcon className="size-4 shrink-0 text-muted-foreground" />
            </button>
          </Card>
        ))}
      </div>
      <Sheet open={open !== null} onOpenChange={(o) => !o && setOpen(null)}>
        <SheetContent side={side} showCloseButton={false} className={SHEET_CLS}>
          {open === "dev" && <DevicesPane />}
          {open === "allow" && <AllowPane />}
          {open === "fw" && <FwPane />}
          {open === "ver" && <VerPane />}
          <SheetClose render={<Button variant="ghost" size="icon" className="absolute top-2 right-2 size-11" />}>
            <XIcon />
            <span className="sr-only">닫기</span>
          </SheetClose>
        </SheetContent>
      </Sheet>
    </>
  )
}

function Bad({ children }: { children: ReactNode }) {
  return <span className="text-destructive">{children}</span>
}

function Head({ title, desc }: { title: string; desc?: ReactNode }) {
  return (
    <SheetHeader className="pr-14">
      <SheetTitle className="text-lg">{title}</SheetTitle>
      {desc && <SheetDescription>{desc}</SheetDescription>}
    </SheetHeader>
  )
}

/** 시트 안 묶음 (1.1 의 카드) */
function Group({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn("mx-4 mb-4 overflow-hidden rounded-xl ring-1 ring-foreground/10", className)}>{children}</div>
}

function Row({ title, sub, right, className }: { title: ReactNode; sub?: ReactNode; right?: ReactNode; className?: string }) {
  return (
    <div className={cn("flex min-h-12 items-center gap-3 px-4 py-2.5 [&+&]:border-t", className)}>
      <div className="min-w-0 flex-1">
        <div className="text-sm font-medium break-words">{title}</div>
        {sub && <div className="text-xs text-muted-foreground">{sub}</div>}
      </div>
      {right != null && <div className="max-w-[60%] shrink-0 text-right text-sm text-muted-foreground [overflow-wrap:anywhere]">{right}</div>}
    </div>
  )
}

function Quiet({ children }: { children: ReactNode }) {
  return <div className="px-4 py-3 text-sm text-muted-foreground">{children}</div>
}

// ---- 실물 기기 ----

const ARM_MS = 4000
const NAME_N = 40
const SSID_N = 32
const PW_N = 64
const PAIR_GONE = "시간이 지나 QR 을 지웠어요 · 이미 찍었으면 10 분 안에 연결돼요"

function DevicesPane() {
  const { S, act, flash, load } = useBrain()
  const [armed, setArmed] = useState<string | null>(null)
  const armT = useRef<number | undefined>(undefined)
  const [adding, setAdding] = useState(false)
  const [name, setName] = useState("")
  const [ssid, setSsid] = useState("")
  const [pw, setPw] = useState("")
  const [busy, setBusy] = useState(false)
  const { qr, show, finish, reset } = useQr(PAIR_GONE)
  const [qrOpen, setQrOpen] = useState(false)
  const nameRef = useRef<HTMLInputElement>(null)

  useEffect(() => () => window.clearTimeout(armT.current), [])
  useEffect(() => {
    // 짝 맞춘 기기가 연결하면 QR 을 닫고 알림 (5 초마다 읽는 상태로)
    const d = qr.data
    if (d && S?.devices.some((x) => x.name === d.name && x.seen)) {
      finish("연결됨 ✓", true)
      setPw("")
    }
  }, [S, qr.data, finish])
  useEffect(() => {
    if (!qr.data && qr.msg) setPw("") // QR 이 끝나면 비밀번호 칸 비움
  }, [qr.data, qr.msg])

  if (!S) return null

  async function unpair(n: string) {
    if (armed !== n) {
      // 한 번 더 눌러야 끊김
      setArmed(n)
      window.clearTimeout(armT.current)
      armT.current = window.setTimeout(() => setArmed(null), ARM_MS)
      return
    }
    setArmed(null)
    await act("unpair", { name: n })
  }

  function openAdd() {
    setAdding(true)
    setName("")
    window.setTimeout(() => nameRef.current?.focus(), 0)
  }

  function closeAdd() {
    setAdding(false)
    setPw("")
  }

  async function sendPair() {
    const n = name.trim()
    if (!n) {
      flash("기기 이름을 적으세요")
      return nameRef.current?.focus()
    }
    setBusy(true)
    try {
      const d = await api<QrData>("pair", { name: n, ssid, pw })
      setPw("")
      setAdding(false)
      setQrOpen(true)
      show({ ...d, name: d.name || n })
      await load()
    } catch (e) {
      flash(errText(e))
    }
    setBusy(false)
  }

  function closeQr() {
    reset()
    setPw("")
    setQrOpen(false)
  }

  const keys = (e: React.KeyboardEvent) => {
    if (e.key === "Enter") sendPair()
  }

  return (
    <>
      <Head title="실물 기기" desc="짝 맞춘 Hermes 기기" />
      <Group>
        {S.devices_error ? (
          <Quiet>{S.devices_error}</Quiet> // gate.json 이 깨짐 = 그 한 줄만 (더하기도 숨김)
        ) : (
          <>
            {S.devices.map((d) => (
              <Row
                key={d.name}
                title={d.name}
                sub={d.seen ? "마지막 연결 " + ago(d.seen) : "아직 연결 안 됨"}
                right={
                  <Button variant={armed === d.name ? "default" : "ghost"} className={cn("h-11 text-destructive", armed === d.name && "bg-destructive text-white hover:bg-destructive/90")} onClick={() => unpair(d.name)}>
                    {armed === d.name ? "끊기 확인" : "끊기"}
                  </Button>
                }
              />
            ))}
            {!S.devices.length && <Quiet>짝 맞춘 기기 없음</Quiet>}
            {!adding && !qrOpen && (
              <>
                <Separator />
                <Button variant="ghost" className="h-12 w-full justify-start gap-2 rounded-none px-4 text-blue-600 dark:text-blue-400" onClick={openAdd}>
                  <PlusIcon />
                  기기 더하기
                </Button>
              </>
            )}
          </>
        )}
      </Group>

      {adding && (
        <Group className="p-4">
          <FieldGroup className="gap-4">
            <Field>
              <FieldLabel htmlFor="a-name">이름</FieldLabel>
              <Input id="a-name" ref={nameRef} className="h-11" maxLength={NAME_N} autoComplete="off" spellCheck={false} placeholder="예: 책상" value={name} onChange={(e) => setName(e.target.value)} onKeyDown={keys} />
            </Field>
            <Field>
              <FieldLabel htmlFor="a-ssid">와이파이</FieldLabel>
              <Input id="a-ssid" className="h-11" maxLength={SSID_N} autoComplete="off" spellCheck={false} placeholder="비우면 이 PC 의 와이파이" value={ssid} onChange={(e) => setSsid(e.target.value)} onKeyDown={keys} />
            </Field>
            <Field>
              <FieldLabel htmlFor="a-pw">비밀번호</FieldLabel>
              <Input id="a-pw" className="h-11" type="password" maxLength={PW_N} autoComplete="new-password" placeholder="기기가 이미 알면 비움" value={pw} onChange={(e) => setPw(e.target.value)} onKeyDown={keys} />
            </Field>
            <div className="flex justify-end gap-2">
              <Button variant="outline" className="h-11" onClick={closeAdd}>
                취소
              </Button>
              <Button className="h-11" onClick={sendPair} disabled={busy}>
                QR 만들기
              </Button>
            </div>
          </FieldGroup>
        </Group>
      )}

      {qrOpen && (
        <Group className="flex flex-col items-center gap-3 p-4">
          {qr.data && <QrImage svg={qr.data.svg} alt="짝 맞추기 QR" className="size-56 max-w-full" />}
          <p className={cn("text-center text-sm", qr.ok ? "font-medium text-green-600 dark:text-green-400" : "text-muted-foreground")}>{qr.data ? "기기에서 짝 맞추기로 찍으세요" : qr.msg}</p>
          <QrTimer qr={qr} />
          <Button variant="outline" className="h-11 w-full" onClick={closeQr}>
            닫기
          </Button>
        </Group>
      )}
    </>
  )
}

// ---- 허락 ----

function AllowPane() {
  const { S, act } = useBrain()
  const [ask, setAsk] = useState(false)
  const [busy, setBusy] = useState(false)
  if (!S) return null
  async function set(on: boolean) {
    setBusy(true)
    await act("allow_all", { on })
    setBusy(false)
    setAsk(false)
  }
  function onChange(on: boolean) {
    if (on) return setAsk(true) // 켤 때 한 번 더 확인
    setAsk(false)
    set(false)
  }
  return (
    <>
      <Head title="허락" />
      <Group>
        <Row title="다 허용" right={<Switch checked={S.allow_all || ask} onCheckedChange={onChange} disabled={busy} aria-label="다 허용" className={SWITCH_HIT} />} />
        {ask && (
          <div className="flex flex-col gap-3 border-t px-4 py-3">
            <p className="text-sm text-destructive">기기에 묻지 않고 실행해요. 켤까요?</p>
            <div className="flex justify-end gap-2">
              <Button variant="outline" className="h-11" onClick={() => setAsk(false)}>
                취소
              </Button>
              <Button className="h-11 bg-destructive text-white hover:bg-destructive/90" onClick={() => set(true)} disabled={busy}>
                켜기
              </Button>
            </div>
          </div>
        )}
      </Group>
      <p className="mx-4 mb-4 text-xs text-destructive">켜면 뇌가 연 세션과 고른 세션은 묻지 않고 실행해요 · 뇌를 다시 켜면 꺼져요</p>
    </>
  )
}

// ---- 펌웨어 ----

function FwPane() {
  const { S } = useBrain()
  if (!S) return null
  const fw = S.fw || {}
  return (
    <>
      <Head title="기기 펌웨어" desc="뇌가 받아 둔 판 · 기기가 여기서 받아 감" />
      <Group>
        {(["v3", "v1"] as const).map((k) => {
          const f = fw[k]
          return <Row key={k} title={k} sub={f?.date || undefined} right={f ? [f.ver, size(f.size)].filter(Boolean).join(" · ") : "없음"} />
        })}
        <Row title="고장 기록" right={(S.crash_count || 0) + " 개"} />
      </Group>
    </>
  )
}

// ---- 판 · 확인 ----

function VerPane() {
  const { S, flash, load } = useBrain()
  const [busy, setBusy] = useState(false)
  if (!S) return null
  const u = S.update || {}
  const g = S.gate || {}
  const mdns = g.mdns ? (g.mdns.includes(".") ? g.mdns : g.mdns + ".local") : ""
  const d = S.doctor || {}
  async function recheck() {
    setBusy(true)
    try {
      await api("recheck", {})
    } catch (e) {
      flash(errText(e))
    }
    await load()
    setBusy(false)
  }
  return (
    <>
      <Head title="판 · 확인" />
      <Group>
        <Row title="지금 판" right={u.current || S.version || ""} />
        {u.newer && u.latest && <Row title="새 판" right={<span className="text-blue-600 dark:text-blue-400">{u.latest}</span>} />}
        <Row title="기기 문" sub={mdns || undefined} right={g.host ? g.host + ":" + g.port : "모름"} />
      </Group>
      {u.newer && u.latest && <p className="mx-4 -mt-2 mb-4 text-xs text-muted-foreground">PC 터미널에서 hermes update</p>}
      <Group>
        {(d.lines || []).map(([ok, text], i) => (
          <div key={i} className="flex items-start gap-3 px-4 py-2.5 [&+&]:border-t">
            <Badge variant={ok ? "secondary" : "destructive"} className="mt-0.5 w-8 shrink-0">
              {ok ? "OK" : "!!"}
            </Badge>
            <span className="min-w-0 flex-1 text-sm [overflow-wrap:anywhere]">{text}</span>
          </div>
        ))}
        {!d.lines && <Quiet>확인 중…</Quiet>}
        <Separator />
        <Button variant="ghost" className="h-12 w-full rounded-none text-blue-600 dark:text-blue-400" onClick={recheck} disabled={busy || !!d.busy}>
          {d.busy || busy ? "확인 중…" : "다시 확인"}
        </Button>
      </Group>
    </>
  )
}
