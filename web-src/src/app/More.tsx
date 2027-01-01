import { useEffect, useRef, useState, type ReactNode } from "react"
import { ChevronRightIcon, ClockIcon, CpuIcon, FolderOpenIcon, Gamepad2Icon, KeyRoundIcon, MailIcon, MessageSquareTextIcon, MicIcon, SendIcon, PlusIcon, AudioLinesIcon, ListMusicIcon, ShieldAlertIcon, ShieldIcon, TabletSmartphoneIcon, Trash2Icon, XIcon } from "lucide-react"
import { cn } from "@/lib/utils"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Separator } from "@/components/ui/separator"
import { Sheet, SheetClose, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { Switch } from "@/components/ui/switch"
import { api, call, CLI, errText } from "./api"
import { Cmd, Confirm, QrImage, QrTimer, SHEET_CLS, SWITCH_HIT, useQr, useSheetSide } from "./bits"
import { useBrain } from "./brain"
import { ago, size } from "./format"
import { MailPane, TgPane, mailSub, tgSub } from "./Links"
import { RecInPane } from "./RecIn"
import { RecsPane } from "./Recs"
import type { QrData } from "./types"

type Which = "dev" | "allow" | "fw" | "ver" | "stt" | "games" | "tg" | "mail" | "phr" | "key" | "rec" | "recs" | null

/** 아래 작은 카드: 실물 기기 · 허락 · 펌웨어 · 판 · 확인 · 받아쓰기 · 게임 롬 · 웹앱 열쇠 (누르면 시트) */
export function More() {
  const { S } = useBrain()
  // 1.6.1 기기 화면의 「연결 화면 열기」 (/#tg · /#mail · /#rec) 로 오면 그 시트부터. 닫으면 기기 화면으로 돌아감
  const [open, setOpen] = useState<Which>(() => (location.hash === "#tg" ? "tg" : location.hash === "#mail" ? "mail" : location.hash === "#rec" ? "rec" : location.hash === "#recs" ? "recs" : null))
  const back = useRef(open !== null)
  // 1.6.12 시트를 열면 뒤로 갈 자리를 하나 넣음 → 폰의 뒤로 가기 = 시트 닫기 (전엔 앱이 나가짐)
  useEffect(() => {
    if (history.state?.sheet) history.replaceState(null, "")
    const pop = () => setOpen(null)
    window.addEventListener("popstate", pop)
    return () => window.removeEventListener("popstate", pop)
  }, [])
  function show(k: Which) {
    history.pushState({ sheet: k }, "")
    setOpen(k)
  }
  function close() {
    setOpen(null)
    if (history.state?.sheet) return history.back()
    if (!back.current) return
    back.current = false
    if (history.length > 1) history.back()
    else location.href = "/device"
  }
  const side = useSheetSide()
  const n = S?.devices.length ?? 0
  const lines = S?.doctor?.lines
  const bad = (lines || []).filter(([ok]) => !ok).length
  const fw = S?.fw?.v3 || S?.fw?.v1
  const u = S?.update || {}
  const ver = u.current || S?.version || ""

  const cards: { k: Exclude<Which, null>; icon: ReactNode; title: string; sub: ReactNode }[] = [
    { k: "dev", icon: <TabletSmartphoneIcon />, title: "실물 기기", sub: !S ? "" : S.devices_error ? <Bad>gate.json 확인</Bad> : S.net?.public ? <Bad>공용 네트워크 · 못 붙음</Bad> : "짝 " + n + (n ? "" : " · 더하기") },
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
      sub: !S ? "" : u.newer && u.latest ? <span className="text-info-foreground">새 판 {u.latest}</span> : !lines ? ver + " · 확인 중" : bad ? <Bad>{ver} · 확인 {bad} 건</Bad> : ver + " · 모두 정상",
    },
    { k: "stt", icon: <MicIcon />, title: "받아쓰기", sub: !S?.stt ? "" : S.stt.key ? STT_SHORT[S.stt.key] : <Bad>키 없음</Bad> },
    { k: "games", icon: <Gamepad2Icon />, title: "게임 롬", sub: !S?.games ? "" : S.games.n ? "롬 " + S.games.n + " 개" : "롬 없음" },
    { k: "rec", icon: <AudioLinesIcon />, title: "폰 녹음 가져오기", sub: "다른 앱으로 녹음한 파일" },
    { k: "recs", icon: <ListMusicIcon />, title: "녹음 목록", sub: "듣기 · 이름 · 다시 보내기" },
    { k: "tg", icon: <SendIcon />, title: "텔레그램", sub: tgSub(S?.tg) },
    { k: "mail", icon: <MailIcon />, title: "메일", sub: mailSub(S?.mail) },
    { k: "phr", icon: <MessageSquareTextIcon />, title: "자주 쓰는 말", sub: "기기 세션 화면에서 골라 보냄" },
    { k: "key", icon: <KeyRoundIcon />, title: "웹앱 열쇠", sub: "다시 켜도 그대로" },
  ]
  // 뇌가 아직 안 주는 칸 (받아쓰기 · 게임 롬) 은 숨김. 읽기 전에는 자리만 (카드 수가 안 바뀌게)
  const shown = cards.filter((c) => !S || ((c.k !== "stt" || !!S.stt) && (c.k !== "games" || !!S.games) && (c.k !== "tg" || !!S.tg) && (c.k !== "mail" || !!S.mail)))

  return (
    <>
      <div className="grid grid-cols-1 gap-3 min-[400px]:grid-cols-2 lg:grid-cols-3">
        {shown.map((c) => (
          <Card key={c.k} className="py-0">
            <button type="button" onClick={() => show(c.k)} disabled={!S} className="flex min-h-16 w-full items-center gap-3 px-4 py-3 text-left outline-none hover:bg-muted/50 focus-visible:bg-muted disabled:opacity-60">
              <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-muted text-muted-foreground [&_svg]:size-4.5">{c.icon}</span>
              <span className="min-w-0 flex-1">
                <span className="block font-medium">{c.title}</span>
                <span className="line-clamp-2 block text-xs break-keep text-muted-foreground [overflow-wrap:anywhere]">{c.sub}</span>
              </span>
              <ChevronRightIcon className="size-4 shrink-0 text-muted-foreground" />
            </button>
          </Card>
        ))}
      </div>
      <Sheet open={open !== null} onOpenChange={(o) => !o && close()}>
        <SheetContent side={side} showCloseButton={false} className={SHEET_CLS} initialFocus={side === "bottom" ? sheetFocus : undefined}>
          {open === "dev" && <DevicesPane />}
          {open === "allow" && <AllowPane />}
          {open === "fw" && <FwPane />}
          {open === "ver" && <VerPane />}
          {open === "stt" && <SttPane />}
          {open === "games" && <GamesPane />}
          {open === "rec" && <RecInPane />}
          {open === "recs" && <RecsPane />}
          {open === "tg" && <TgPane />}
          {open === "mail" && <MailPane />}
          {open === "phr" && <PhrasesPane />}
          {open === "key" && <KeyPane />}
          <SheetClose render={<Button variant="ghost" size="icon" className="absolute top-2 right-2 size-11" />}>
            <XIcon />
            <span className="sr-only">닫기</span>
          </SheetClose>
        </SheetContent>
      </Sheet>
    </>
  )
}

/** 폰 (아래 시트): 처음 포커스를 입력칸 말고 시트 자체에 (자판이 바로 떠서 시트를 가리지 않게) */
function sheetFocus() {
  return document.querySelector<HTMLElement>("[data-slot=sheet-content]")
}

export function Bad({ children }: { children: ReactNode }) {
  return <span className="text-destructive">{children}</span>
}

export function Head({ title, desc }: { title: string; desc?: ReactNode }) {
  return (
    <SheetHeader className="pr-14">
      <SheetTitle className="text-lg">{title}</SheetTitle>
      {desc && <SheetDescription className="break-keep">{desc}</SheetDescription>}
    </SheetHeader>
  )
}

/** 시트 안 묶음 (1.1 의 카드) */
export function Group({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn("mx-4 mb-4 overflow-hidden rounded-xl ring-1 ring-foreground/10", className)}>{children}</div>
}

export function Row({ title, sub, right, className }: { title: ReactNode; sub?: ReactNode; right?: ReactNode; className?: string }) {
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

// 공용 네트워크 경고 (1.6.8): 윈도우가 기기 문을 막는 흔한 까닭. 바꾸는 건 사람이, 여기선 설정 창만 엶
function NetWarn() {
  const { S, flash } = useBrain()
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(false)
  if (!S?.net?.public) return null
  async function open() {
    setBusy(true)
    try {
      await api("net_open", {})
      setDone(true)
    } catch (e) {
      flash(errText(e))
    }
    setBusy(false)
  }
  return (
    <Alert id="netwarn" variant="destructive" className="mx-4 mb-4 w-auto">
      <ShieldAlertIcon />
      <AlertTitle>공용 네트워크라 실물 기기가 못 붙어요</AlertTitle>
      <AlertDescription className="break-keep">
        윈도우 설정 → 네트워크 및 인터넷 → 연결된 네트워크의 속성 → 「개인 네트워크」 로 바꾸면 돼요. 가상 기기는 그대로 됩니다.
        <Button variant="outline" size="sm" className="mt-2 flex h-11 w-fit text-foreground" onClick={open} disabled={busy}>
          PC에서 윈도우 설정 열기
        </Button>
        {done && <p className="mt-2">PC 화면에 설정 창을 열었어요 · 「개인 네트워크」 로 바꾸면 이 글이 사라져요</p>}
      </AlertDescription>
    </Alert>
  )
}

function Quiet({ children }: { children: ReactNode }) {
  return <div className="px-4 py-3 text-sm text-muted-foreground">{children}</div>
}

// ---- 실물 기기 ----

export const ARM_MS = 4000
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
  const [noSsid, setNoSsid] = useState(false) // 와이파이를 비웠는데 PC 도 이름을 못 읽음 = QR 에 와이파이가 없음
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

  /** 지워진 QR 다시: 이름 · 와이파이는 그대로, 비밀번호만 새로 (QR 이 끝나면 비우므로) */
  function again() {
    reset()
    setQrOpen(false)
    setAdding(true)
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
      setNoSsid(d.ssid === "")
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
      <Head title="실물 기기" desc="짝 맞춘 Collo 기기" />
      <NetWarn />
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
                  <Button variant={armed === d.name ? "destructive" : "ghost"} className="h-11 text-destructive" onClick={() => unpair(d.name)}>
                    {armed === d.name ? "끊기 확인" : "끊기"}
                  </Button>
                }
              />
            ))}
            {!S.devices.length && <Quiet>짝 맞춘 기기 없음</Quiet>}
            {!adding && !qrOpen && (
              <>
                <Separator />
                <Button variant="ghost" className="h-12 w-full justify-start gap-2 rounded-none px-4 text-info-foreground" onClick={openAdd}>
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
              <Button className="h-11" onClick={sendPair} isLoading={busy}>
                QR 만들기
              </Button>
            </div>
          </FieldGroup>
        </Group>
      )}

      {qrOpen && (
        <Group className="flex flex-col items-center gap-3 p-4">
          {qr.data && <QrImage svg={qr.data.svg} alt="짝 맞추기 QR" className="size-56 max-w-full" />}
          <p className={cn("text-center text-sm", qr.ok ? "font-medium text-success-foreground" : "text-muted-foreground")}>{qr.data ? "기기에서 짝 맞추기로 찍으세요" : qr.msg}</p>
          {noSsid && !qr.ok && (
            <p className="text-center text-xs break-keep text-warning-foreground">이 PC 의 와이파이 이름을 못 읽었어요 (랜선만 꽂은 PC 등). 기기에 넣은 와이파이가 없으면 닫고 와이파이 이름 · 비밀번호를 적어 다시 만드세요.</p>
          )}
          <QrTimer qr={qr} />
          {!qr.data && !qr.ok && (
            <Button className="h-11 w-full" onClick={again}>
              QR 다시 만들기
            </Button>
          )}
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
          <div className="border-t p-3">
            <Confirm icon={<ShieldAlertIcon />} title="다 허용을 켤까요?" desc="기기에 묻지 않고 실행해요." yes="켜기" danger busy={busy} onNo={() => setAsk(false)} onYes={() => set(true)} />
          </div>
        )}
      </Group>
      <p className="mx-4 mb-4 text-xs text-destructive">켜면 기기에서 연 세션과 켜 둔 세션은 묻지 않고 실행해요 · PC 를 다시 켜면 꺼져요</p>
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
      <Head title="기기 펌웨어" desc="PC 가 받아 둔 판 · 기기가 여기서 받아 가요" />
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
      <NetWarn />
      <Group>
        <Row title="지금 판" right={u.current || S.version || ""} />
        {u.newer && u.latest && <Row title="새 판" right={<span className="text-info-foreground">{u.latest}</span>} />}
        <Row title="기기 문" sub={mdns || undefined} right={g.host ? g.host + ":" + g.port : "모름"} />
      </Group>
      {u.newer && u.latest && (
        <div className="mx-4 -mt-2 mb-4 flex flex-col gap-1.5">
          <p className="text-xs text-muted-foreground">새 판 받기 = PC 의 PowerShell 에 아래 한 줄</p>
          <Cmd text={CLI + " update"} />
        </div>
      )}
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
        <Button variant="ghost" className="h-12 w-full rounded-none text-info-foreground" onClick={recheck} disabled={busy || !!d.busy}>
          {d.busy || busy ? "확인 중…" : "다시 확인"}
        </Button>
      </Group>
    </>
  )
}

// ---- 받아쓰기 (제미나이 API 키) ----

const STT_SHORT: Record<string, string> = { set: "직접 넣은 키", env: "환경 변수 키" }
const STT_LINE: Record<string, string> = {
  set: "직접 넣은 키를 써요 · 되는지는 「확인」 으로 봐요",
  env: "PC 환경 변수 GEMINI_API_KEY 를 써요 · 되는지는 「확인」 으로 봐요",
  "": "키 없음 — 가상 기기 말하기 · 녹음 중 자막이 안 돼요",
}
const KEY_N = 200
const KEY_RE = /^[A-Za-z0-9._-]{20,200}$/ // 뇌 (stt.py) 와 같은 규칙: 20~200 자 · 영숫자 · . - _ (AQ. 로 시작하는 새 키)

function SttPane() {
  const { S, act, flash } = useBrain()
  const [key, setKey] = useState("") // 입력칸에만 있고 저장하면 바로 비움 (뇌도 원문을 다시 안 줌)
  const [busy, setBusy] = useState<"" | "save" | "clear" | "check">("")
  const [armed, setArmed] = useState(false)
  const armT = useRef<number | undefined>(undefined)
  const [got, setGot] = useState<{ ok: boolean; text: string; at: string } | null>(null)
  useEffect(() => () => window.clearTimeout(armT.current), [])
  if (!S?.stt) return null
  const st = S.stt
  const res = got && got.at === st.key ? got : null // 키가 바뀌면 지난 확인 결과는 안 보임

  async function save() {
    const k = key.trim()
    if (!KEY_RE.test(k)) return flash("키 모양이 아니에요 · 제미나이 API 키를 그대로 붙여 넣으세요")
    setBusy("save")
    if (await act("stt_key", { key: k })) setKey("")
    setBusy("")
  }

  async function clear() {
    if (!armed) {
      // 한 번 더 눌러야 지움
      setArmed(true)
      window.clearTimeout(armT.current)
      armT.current = window.setTimeout(() => setArmed(false), ARM_MS)
      return
    }
    setArmed(false)
    setBusy("clear")
    await act("stt_key", { key: "" })
    setBusy("")
  }

  async function check() {
    const at = st.key
    setBusy("check")
    setGot(null)
    try {
      const d = await api<{ ok?: boolean; error?: string }>("stt_check", {})
      setGot(d.ok ? { ok: true, text: "키가 맞아요 · 받아쓰기 돼요", at } : { ok: false, text: d.error || "확인이 안 됐어요", at })
    } catch (e) {
      setGot({ ok: false, text: errText(e), at })
    }
    setBusy("")
  }

  const label = st.key === "set" ? "다른 키로 바꾸기" : st.key === "env" ? "직접 넣기 (환경 변수보다 먼저 써요)" : "키 넣기"
  return (
    <>
      <Head title="받아쓰기" desc="말하기 · 녹음 중 자막을 제미나이로 받아 써요 (녹음 파일 받아쓰기는 넘긴 세션이). 키는 이 PC 자료 폴더에만 저장" />
      <Group>
        <Row
          title="제미나이 API 키"
          sub={<span className={cn("break-keep", !st.key && "text-destructive")}>{STT_LINE[st.key] ?? STT_LINE[""]}</span>}
          right={
            st.key ? (
              <Button variant="outline" className="h-11" onClick={check} isLoading={busy === "check"} disabled={!!busy}>
                확인
              </Button>
            ) : null
          }
        />
        {res && (
          <div role="status" className={cn("border-t px-4 py-2.5 text-sm [overflow-wrap:anywhere]", res.ok ? "text-success-foreground" : "text-destructive")}>
            {res.ok ? "✓ " : ""}
            {res.text}
          </div>
        )}
        {st.model && <Row title="모델" right={st.model} className="border-t" />}
      </Group>
      <Group className="p-4">
        <Field>
          <FieldLabel htmlFor="stt-key">{label}</FieldLabel>
          <Input
            id="stt-key"
            className="h-11"
            type="password"
            maxLength={KEY_N}
            autoComplete="off"
            spellCheck={false}
            placeholder="제미나이 API 키 붙여 넣기"
            value={key}
            onChange={(e) => setKey(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && key.trim() && save()}
          />
        </Field>
        <div className="mt-4 flex gap-2">
          {st.key === "set" && (
            <Button variant={armed ? "destructive" : "ghost"} className="h-11 text-destructive" onClick={clear} isLoading={busy === "clear"} disabled={!!busy}>
              {armed ? "지우기 확인" : "지우기"}
            </Button>
          )}
          <Button className="ml-auto h-11" onClick={save} isLoading={busy === "save"} disabled={!key.trim() || !!busy}>
            저장
          </Button>
        </div>
      </Group>
      <p className="mx-4 mb-4 text-xs text-muted-foreground">넣은 키는 다시 보여 주지 않아요 · 키 받는 곳 (브라우저 주소칸에 붙여 넣기)</p>
      <div className="mx-4 mb-4">
        <Cmd text="aistudio.google.com/apikey" />
      </div>
    </>
  )
}

// ---- 게임 롬 ----

function GamesPane() {
  const { S, flash, load } = useBrain()
  const [busy, setBusy] = useState(false)
  const [opened, setOpened] = useState(false)
  if (!S?.games) return null
  const g = S.games

  async function open() {
    setBusy(true)
    try {
      await api("games_open", {})
      setOpened(true)
    } catch (e) {
      flash(errText(e))
    }
    await load()
    setBusy(false)
  }

  return (
    <>
      <Head title="게임 롬" desc=".gba 롬을 넣으면 가상 기기 게임 칸에 떠요. 롬은 직접 구한 것만" />
      <Group>
        <Row title="폴더" sub={<span className="[overflow-wrap:anywhere]">{g.dir}</span>} />
        <Row title="롬" right={g.n ? g.n + " 개" : "없음"} />
        <Separator />
        <Button variant="ghost" className="h-12 w-full gap-2 rounded-none text-info-foreground" onClick={open} isLoading={busy}>
          <FolderOpenIcon />
          PC에서 폴더 열기
        </Button>
      </Group>
      {opened && <p className="mx-4 -mt-2 mb-4 text-xs text-muted-foreground">PC 에 탐색기로 열었어요 · 롬을 넣고 이 화면으로 돌아오면 숫자가 바뀌어요</p>}
    </>
  )
}

// ---- 자주 쓰는 말 (1.4.25) ----

type Phrase = { t: string; mine: boolean }
type PhraseRes = { ok: boolean; items?: Phrase[]; busy?: boolean; error?: string }
const PHRASE_N = 80

function PhrasesPane() {
  const { flash } = useBrain()
  const [items, setItems] = useState<Phrase[] | null>(null)
  const [busy, setBusy] = useState(false)
  const [text, setText] = useState("")
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    let alive = true
    let t = 0
    async function read() {
      try {
        const j = await call<PhraseRes>("/api/phrases")
        if (!alive) return
        setItems(j.items || [])
        setBusy(!!j.busy)
        if (j.busy) t = window.setTimeout(read, 2500)
      } catch (e) {
        if (alive) flash(errText(e))
      }
    }
    read()
    return () => {
      alive = false
      window.clearTimeout(t)
    }
  }, [flash])

  async function edit(body: { add?: string; del?: string }) {
    setSaving(true)
    try {
      const j = await call<PhraseRes>("/api/phrases", body)
      setItems(j.items || [])
      if (body.add) setText("")
    } catch (e) {
      flash(errText(e))
    }
    setSaving(false)
  }

  const t = text.trim()
  return (
    <>
      <Head title="자주 쓰는 말" desc="기기 세션 화면 맨 아래 「자주 쓰는 말 ›」 에 떠요. 추천은 내가 여러 번 보낸 말에서 골라요" />
      <form
        className="mx-4 mb-4 flex gap-2"
        onSubmit={(e) => {
          e.preventDefault()
          if (t) edit({ add: t })
        }}
      >
        <Input value={text} maxLength={PHRASE_N} onChange={(e) => setText(e.target.value)} placeholder="예: 커밋하고 업데이트까지 해" aria-label="더할 말" className="h-11" />
        <Button type="submit" disabled={!t} isLoading={saving} className="h-11 shrink-0 gap-1">
          <PlusIcon />
          더하기
        </Button>
      </form>
      <Group>
        {items === null ? (
          <Quiet>읽는 중…</Quiet>
        ) : !items.length ? (
          <Quiet>{busy ? "추천을 고르는 중…" : "아직 없어요"}</Quiet>
        ) : (
          items.map((x) => (
            <Row
              key={x.t}
              title={x.t}
              sub={x.mine ? undefined : "추천"}
              right={
                <Button variant="ghost" size="icon" className="size-11" disabled={saving} onClick={() => edit({ del: x.t })} aria-label={(x.mine ? "빼기: " : "추천 숨기기: ") + x.t}>
                  <Trash2Icon />
                </Button>
              }
            />
          ))
        )}
      </Group>
      {busy && !!items?.length && <p className="mx-4 -mt-2 mb-4 text-xs text-muted-foreground">추천을 더 고르는 중…</p>}
    </>
  )
}

// ---- 웹앱 열쇠 (1.3.1) ----

const KEY_HOW = "폰은 PC 웹앱 「폰에서 열기」 의 QR 을 다시 찍고, 다른 브라우저는 PC 의 PowerShell 에서 " + CLI + " open --url 로 새 주소를 받아 열어요"

function KeyPane() {
  const { flash } = useBrain()
  const [ask, setAsk] = useState(false)
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(false)

  async function renew() {
    setBusy(true)
    try {
      await api("key_new", {})
      setDone(true)
      setAsk(false)
    } catch (e) {
      flash(errText(e))
    }
    setBusy(false)
  }

  return (
    <>
      <Head title="웹앱 열쇠" desc="이 웹앱 · 가상 기기를 여는 키예요. PC 를 다시 켜도 그대로라 폰 링크도 안 바뀌어요" />
      <Group>
        {ask ? (
          <div className="p-3">
            <Confirm icon={<KeyRoundIcon />} title="키를 새로 만들까요?" desc="폰과 다른 브라우저는 로그아웃되고 폰 알림도 끊겨요. 쓰던 폰은 다시 로그인해 기기 화면을 한 번 열면 알림이 이어져요. 이 브라우저는 그대로예요." yes="새로 만들기" danger busy={busy} onNo={() => setAsk(false)} onYes={renew} />
          </div>
        ) : (
          <Button
            variant="ghost"
            className="h-12 w-full gap-2 rounded-none text-destructive"
            onClick={() => {
              setDone(false)
              setAsk(true)
            }}
          >
            <KeyRoundIcon />키 새로 만들기
          </Button>
        )}
      </Group>
      <p className="mx-4 mb-4 text-xs break-keep text-muted-foreground [overflow-wrap:anywhere]">{done ? "새 키로 바꿨어요 · " + KEY_HOW : "링크가 샜거나 폰을 잃어버렸을 때 바꾸세요 · " + KEY_HOW}</p>
    </>
  )
}
