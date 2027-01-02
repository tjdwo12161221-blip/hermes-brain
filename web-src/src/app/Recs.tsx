import { useCallback, useEffect, useRef, useState, type ReactNode } from "react"
import { ChevronDownIcon } from "lucide-react"
import { cn } from "@/lib/utils"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { call, errText } from "./api"
import { useBrain } from "./brain"
import { size } from "./format"
import { Group, Head } from "./More"

// 1.6.6 녹음 목록: 기기 회의 녹음 + 폰에서 가져온 녹음 전부 (보낸 것 · 치운 것도). 듣고 · 이름 붙이고 · 다시 보냄.
// 1.6.26 숨긴 통화 상대 (기기 통화 카드 → 「이 사람 통화 숨기기」) = 맨 아래 접어 둠, 펼치면 사람마다 다시 보이기.

type Rec = { id: string; kind: string; who?: string; at: string; dur: number; status: string; title: string; sent_to: string; size: number; miss?: { at: number; s: number }[] }
type Ses = { id: string; title: string }

const NAME_N = 60
const PAGE = 50
const SHOW = { all: "전체", rec: "녹음만", call: "통화만" }

function clock(s: number) {
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const x = String(Math.floor(s % 60)).padStart(2, "0")
  return h ? h + ":" + String(m).padStart(2, "0") + ":" + x : m + ":" + x
}

function when(at: string) {
  const d = new Date(at)
  return Number.isNaN(d.getTime()) ? "" : d.getMonth() + 1 + "월 " + d.getDate() + "일 " + String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0")
}

const nameOf = (r: Rec) => r.title || when(r.at) + " " + r.kind

export function RecsPane() {
  const [recs, setRecs] = useState<Rec[] | null>(null)
  const [ses, setSes] = useState<Ses[]>([])
  const [hid, setHid] = useState<string[]>([])
  const [err, setErr] = useState("")
  const [open, setOpen] = useState<string | null>(null)
  const [show, setShow] = useState<keyof typeof SHOW>("all")
  const [n, setN] = useState(PAGE)

  const load = useCallback(async () => {
    try {
      const [a, b] = await Promise.all([call<{ recs: Rec[] }>("/api/recs"), call<{ sessions: Ses[]; hidden_calls?: string[] }>("/api/state")])
      setRecs(a.recs)
      setSes(b.sessions || [])
      setHid(b.hidden_calls || [])
      setErr("")
    } catch (e) {
      setErr(errText(e))
    }
  }, [])
  useEffect(() => {
    load()
  }, [load])

  const isHid = (r: Rec) => r.kind === "통화" && !!r.who && hid.includes(r.who)
  const seen = (recs || []).filter((r) => !isHid(r))
  const hidden = (recs || []).filter(isHid)
  const calls = seen.filter((r) => r.kind === "통화").length
  const mixed = calls > 0 && calls < seen.length
  const row = (r: Rec) => <RecRow key={r.id} r={r} ses={ses} open={open === r.id} toggle={() => setOpen((o) => (o === r.id ? null : r.id))} load={load} />
  const list = seen.filter((r) => !mixed || show === "all" || (r.kind === "통화") === (show === "call"))
  return (
    <>
      <Head title="녹음 목록" desc="기기로 녹음한 것과 폰에서 온 것 전부예요. 이미 보냈거나 치운 녹음도 여기 남아 있어요" />
      {err && <p className="mx-4 mb-4 text-sm text-destructive">{err}</p>}
      {!err && !recs && <p className="mx-4 mb-4 text-sm text-muted-foreground">읽는 중…</p>}
      {recs && !recs.length && <p className="mx-4 mb-4 text-sm text-muted-foreground">아직 녹음이 없어요</p>}
      {mixed && (
        <ToggleGroup
          variant="outline"
          value={[show]}
          onValueChange={(v) => {
            if (!v[0]) return
            setShow(v[0] as keyof typeof SHOW)
            setN(PAGE)
          }}
          className="mx-4 mb-3"
        >
          {Object.entries(SHOW).map(([k, t]) => (
            <ToggleGroupItem key={k} value={k} className="h-11 px-4">
              {t}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      )}
      {list.length > 0 && (
        <Group>
          {list.slice(0, n).map(row)}
          {list.length > n && (
            <Button variant="ghost" className="h-12 w-full rounded-none border-t text-info-foreground" onClick={() => setN(n + PAGE)}>
              {list.length - n}개 더 보기
            </Button>
          )}
        </Group>
      )}
      {hidden.length > 0 && !(mixed && show === "rec") && <HiddenCalls recs={hidden} row={row} load={load} />}
    </>
  )
}

function HiddenCalls({ recs, row, load }: { recs: Rec[]; row: (r: Rec) => ReactNode; load: () => Promise<void> }) {
  const { flash } = useBrain()
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState("")
  const names = [...new Set(recs.map((r) => r.who || ""))]

  async function show(name: string) {
    setBusy(name)
    try {
      await call("/api/callhide", { name, on: false })
      flash("「" + name + "」 통화 다시 보여요")
      await load()
    } catch (e) {
      flash(errText(e))
    }
    setBusy("")
  }
  return (
    <Group>
      <Collapsible open={open} onOpenChange={setOpen}>
        <CollapsibleTrigger className="flex min-h-12 w-full items-center gap-3 px-4 py-2.5 text-left text-sm font-medium text-muted-foreground outline-none hover:bg-muted/50 focus-visible:bg-muted">
          <span className="flex-1">숨긴 통화 {recs.length}</span>
          <ChevronDownIcon className={cn("size-4 shrink-0 transition-transform", open && "rotate-180")} />
        </CollapsibleTrigger>
        <CollapsibleContent>
          {names.map((name) => (
            <div key={name} className="border-t">
              <div className="flex items-center gap-3 bg-muted/40 py-1.5 pr-2 pl-4">
                <span className="min-w-0 flex-1 truncate text-sm font-medium">{name}</span>
                <Button variant="ghost" className="h-11 text-info-foreground" isLoading={busy === name} disabled={!!busy} aria-label={name + " 통화 다시 보이기"} onClick={() => show(name)}>
                  다시 보이기
                </Button>
              </div>
              {recs.filter((r) => r.who === name).map(row)}
            </div>
          ))}
        </CollapsibleContent>
      </Collapsible>
    </Group>
  )
}

function RecRow({ r, ses, open, toggle, load }: { r: Rec; ses: Ses[]; open: boolean; toggle: () => void; load: () => Promise<void> }) {
  const [name, setName] = useState(r.title)
  const [to, setTo] = useState<string | null>(null)
  const [busy, setBusy] = useState("")
  const [msg, setMsg] = useState("")
  const [bad, setBad] = useState("")
  const [mute, setMute] = useState(false)
  const cid = useRef("") // 답이 사라져 다시 눌러도 세션엔 한 번만

  async function run(what: string, f: () => Promise<string>) {
    setBusy(what)
    setMsg("")
    setBad("")
    try {
      setMsg(await f())
      await load()
    } catch (e) {
      setBad(errText(e))
    }
    setBusy("")
  }
  const save = () =>
    run("name", async () => {
      await call("/api/rec", { id: r.id, act: "name", title: name })
      return "이름을 바꿨어요"
    })
  const send = () =>
    run("send", async () => {
      cid.current ||= "rec-" + r.id + "-" + Math.random().toString(36).slice(2, 10)
      const d = await call<{ ok: boolean; how: string; error?: string }>("/api/recs/hand", { ids: [r.id], sid: to, cid: cid.current })
      if (!d.ok) throw new Error(d.error || "못 보냈어요")
      cid.current = ""
      return d.how === "queued" ? "지금 하는 일이 끝나면 들어가요" : "보냈어요"
    })

  const sent = r.status === "sent" || r.status === "queued"
  const target = sent ? ses.find((s) => s.id === r.sent_to)?.title : ""
  return (
    <Collapsible open={open} className="[&+&]:border-t">
      <button type="button" onClick={toggle} aria-expanded={open} className="flex min-h-14 w-full items-center gap-3 px-4 py-2.5 text-left outline-none hover:bg-muted/50 focus-visible:bg-muted">
        <span className="min-w-0 flex-1">
          <span className="block truncate text-sm font-medium">{nameOf(r)}</span>
          <span className="block truncate text-xs text-muted-foreground">
            {[r.kind, r.title && when(r.at), r.dur ? clock(r.dur) : "", size(r.size)].filter(Boolean).join(" · ")}
          </span>
        </span>
        {!r.size ? <Badge variant="destructive">파일 없음</Badge> : sent && <Badge variant="outline">{r.status === "queued" ? "보낼 차례" : "보냄"}</Badge>}
        <ChevronDownIcon className={cn("size-4 shrink-0 text-muted-foreground transition-transform", open && "rotate-180")} />
      </button>
      <CollapsibleContent>
        <div className="flex flex-col gap-3 px-4 pb-4">
          {!!r.size &&
            (mute ? (
              <p className="text-xs text-muted-foreground">이 브라우저가 못 트는 형식이에요. 세션에는 그대로 보낼 수 있어요</p>
            ) : (
              <audio controls preload="none" src={"/api/rec/sound?id=" + r.id} aria-label={nameOf(r) + " 듣기"} className="h-11 w-full" onError={() => setMute(true)} />
            ))}
          {!!r.miss?.length && (
            <p className="text-xs text-warning-foreground">빠진 곳 {r.miss.map((m) => clock(m.at) + "에 " + Math.round(m.s) + "초").join(", ")}</p>
          )}
          <div className="flex gap-2">
            <Input value={name} maxLength={NAME_N} onChange={(e) => setName(e.target.value)} placeholder="이름 붙이기" aria-label="녹음 이름" className="h-11 flex-1" />
            <Button variant="outline" className="h-11" isLoading={busy === "name"} disabled={!!busy || name.trim() === r.title} onClick={save}>
              이름 저장
            </Button>
          </div>
          {!!r.size && (
            <div className="flex gap-2">
              <Select
                value={to}
                onValueChange={(v) => {
                  setTo(v as string | null)
                  cid.current = ""
                }}
                items={ses.map((s) => ({ value: s.id, label: s.title }))}
              >
                <SelectTrigger className="min-w-0 flex-1 data-[size=default]:h-11" aria-label="보낼 세션" disabled={!ses.length}>
                  <SelectValue placeholder={ses.length ? "보낼 세션 고르기" : "열린 세션이 없어요"} />
                </SelectTrigger>
                <SelectContent>
                  {ses.map((s) => (
                    <SelectItem key={s.id} value={s.id} className="min-h-11">
                      {s.title}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Button className="h-11" isLoading={busy === "send"} disabled={!!busy || !to} onClick={send}>
                {sent ? "다시 보내기" : "보내기"}
              </Button>
            </div>
          )}
          {bad ? <p className="text-xs text-destructive">{bad}</p> : msg ? <p className="text-xs text-success-foreground">{msg}</p> : target ? <p className="truncate text-xs text-muted-foreground">보낸 곳: {target}</p> : null}
        </div>
      </CollapsibleContent>
    </Collapsible>
  )
}
