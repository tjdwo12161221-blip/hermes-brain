import { useEffect, useState } from "react"
import { CheckIcon, PencilIcon, SearchIcon } from "lucide-react"
import { cn } from "@/lib/utils"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Field, FieldDescription, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group"
import { Popover, PopoverContent, PopoverTitle, PopoverTrigger } from "@/components/ui/popover"
import { Separator } from "@/components/ui/separator"
import { Switch } from "@/components/ui/switch"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { api, errText } from "./api"
import { Logo, SectionTitle, SES_COLOR, STATE_WORD, StateBadge, SWITCH_HIT, TAB_HIT } from "./bits"
import { useBrain } from "./brain"
import { ago, folder, kindOf } from "./format"
import type { Agent, Session } from "./types"

const SES_FEW = 10 // 처음엔 새것 10 개 + 고른 것만 (나머지는 「더 보기」)
const TITLE_N = 40
const ALL = "_all"

export function Sessions() {
  const { S, ses, sesErr, flash, loadSes, load } = useBrain()
  const [tab, setTab] = useState<string>(ALL)
  const [q, setQ] = useState("")
  const [all, setAll] = useState(false)
  const [want, setWant] = useState<Record<string, boolean>>({}) // 보낸 뒤 답 올 때까지
  const [edit, setEdit] = useState<Session | null>(null)
  const [showHid, setShowHid] = useState(false)
  const [autoWant, setAutoWant] = useState<boolean | null>(null)

  const claudes = (S?.agents || []).filter((a) => kindOf(a) === "claude")
  const byKey: Record<string, Agent> = Object.fromEntries((S?.agents || []).map((a) => [a.key, a]))
  const acct = (k?: string) => {
    const a = k ? byKey[k] : undefined
    return a ? a.name || a.label : ""
  }
  const cur = tab !== ALL && !claudes.some((a) => a.key === tab) ? ALL : tab // 계정을 뺐으면 전체로

  const list = ses || []
  const words = q.trim().toLowerCase()
  const inAcct = list.filter((s) => cur === ALL || (s.agent || "claude") === cur)
  const hidN = inAcct.filter((s) => s.hidden).length
  const inTab = showHid ? inAcct : inAcct.filter((s) => !s.hidden)
  const hits = words ? inTab.filter((s) => [s.name, s.title, s.cwd, s.id].some((x) => (x || "").toLowerCase().includes(words))) : inTab
  const short = !words && !all
  const shown = short ? hits.filter((s, i) => i < SES_FEW || s.picked) : hits
  const picked = list.filter((s) => s.picked).length
  const key = (s: Session) => (s.agent || "") + ":" + s.id

  async function onPick(s: Session, on: boolean) {
    setWant((w) => ({ ...w, [key(s)]: on }))
    try {
      await api("pick", s.agent ? { agent: s.agent, id: s.id, on } : { id: s.id, on })
      s.picked = on
    } catch (e) {
      flash(errText(e))
    }
    setWant((w) => {
      const n = { ...w }
      delete n[key(s)]
      return n
    })
    loadSes()
  }

  async function onAuto(on: boolean) {
    setAutoWant(on)
    try {
      await api("auto_sessions", { on })
      await load()
    } catch (e) {
      flash(errText(e))
    }
    setAutoWant(null)
    loadSes()
  }

  let quiet = ""
  if (ses === null) quiet = sesErr ? "세션 목록을 못 읽어요" : "읽는 중…"
  else if (!list.length) quiet = "아직 세션이 없어요 · 이 PC 에서 클로드로 대화를 한 번 하면 여기 떠요"
  else if (!hits.length) quiet = words ? "맞는 세션이 없어요" : "이 계정 세션이 없어요"

  return (
    <section>
      <SectionTitle right={<span className="text-sm font-medium text-info-foreground">켠 것 {picked}</span>}>기기에 보일 세션</SectionTitle>
      <Card className="gap-0 py-0">
        <div className="flex flex-col gap-2 p-3">
          <Tabs value={cur} onValueChange={(v) => setTab(String(v))}>
            <TabsList className="h-11! w-full justify-start overflow-x-auto">
              <TabsTrigger value={ALL} className={"min-w-16 " + TAB_HIT}>
                전체
              </TabsTrigger>
              {claudes.map((a) => (
                <TabsTrigger key={a.key} value={a.key} className={"min-w-16 " + TAB_HIT}>
                  <span className="truncate">{a.name || a.label}</span>
                </TabsTrigger>
              ))}
            </TabsList>
          </Tabs>
          <InputGroup className="h-12">
            <InputGroupAddon>
              <SearchIcon />
            </InputGroupAddon>
            <InputGroupInput className="h-full" type="search" placeholder="세션 검색" value={q} onChange={(e) => setQ(e.target.value)} aria-label="세션 검색" />
          </InputGroup>
        </div>
        <Separator />
        <label className="flex min-h-16 items-center gap-3 px-4 py-2">
          <div className="min-w-0 flex-1">
            <p className="font-medium">최근 세션 저절로 켜기</p>
            <p className="text-xs text-muted-foreground">하루 안에 쓴 세션 · 계정마다 5 개쯤 · 폰 알림은 멈췄을 때만</p>
          </div>
          <Switch checked={autoWant ?? !!S?.auto_sessions} disabled={!S || autoWant !== null} onCheckedChange={onAuto} aria-label="최근 세션 저절로 켜기" className={SWITCH_HIT} />
        </label>
        <Separator />
        {quiet && <p className="px-4 py-3 text-sm text-muted-foreground">{quiet}</p>}
        {shown.map((s, i) => {
          const renamed = !!s.name
          const title = s.name || s.title || s.id
          const w = STATE_WORD[s.state || ""]
          const sub = [cur === ALL && claudes.length > 1 ? acct(s.agent) : "", folder(s.cwd), ago(s.mtime)].filter(Boolean)
          const on = want[key(s)] ?? s.picked
          return (
            <div key={key(s)}>
              {i > 0 && (
                <div className="ps-15">
                  <Separator />
                </div>
              )}
              <div className="flex min-h-16 items-center gap-3 px-4 py-2" title={s.title || ""}>
                {on ? (
                  <ColorPick s={s} title={title} kind={kindOf(byKey[s.agent || "claude"]) || "claude"} />
                ) : (
                  <Logo kind={kindOf(byKey[s.agent || "claude"]) || "claude"} />
                )}
                <div className="min-w-0 flex-1">
                  <div className="flex min-w-0 items-center gap-1.5">
                    <span className="truncate font-medium">{title}</span>
                    {renamed && (
                      <Badge variant="outline" className="hidden shrink-0 sm:inline-flex">
                        기기 이름
                      </Badge>
                    )}
                    {s.hidden && (
                      <Badge variant="secondary" className="shrink-0">
                        숨김
                      </Badge>
                    )}
                  </div>
                  <p className="truncate text-xs text-muted-foreground">
                    {w && <span className={cn("sm:hidden", s.state === "question" ? "text-warning-foreground" : s.state === "stalled" ? "text-destructive" : "text-info-foreground")}>{w[0]} · </span>}
                    {sub.join(" · ")}
                  </p>
                </div>
                <StateBadge state={s.state} className="hidden shrink-0 sm:inline-flex" />
                <Button variant="ghost" size="icon" className="size-11 shrink-0 text-muted-foreground" aria-label={"이름 · 숨기기: " + title} onClick={() => setEdit(s)}>
                  <PencilIcon />
                </Button>
                <Switch checked={on} disabled={key(s) in want} onCheckedChange={(v) => onPick(s, v)} aria-label={"기기에 보이기: " + title} className={SWITCH_HIT} />
              </div>
            </div>
          )
        })}
        {short && shown.length < hits.length ? (
          <MoreRow onClick={() => setAll(true)}>더 보기 ({hits.length - shown.length} 개)</MoreRow>
        ) : all && !words && hits.length > SES_FEW ? (
          <MoreRow onClick={() => setAll(false)}>접기</MoreRow>
        ) : null}
        {hidN ? <MoreRow onClick={() => setShowHid(!showHid)}>{showHid ? "숨긴 세션 빼고 보기" : `숨긴 세션 보기 (${hidN} 개)`}</MoreRow> : null}
      </Card>
      <p className="mt-2 px-1 text-xs text-muted-foreground">켠 세션만 기기 목록에 보여요. 하나 끄면 그 자리는 비워 두고, 그 뒤에 새로 말을 건 세션만 저절로 켜져요. 끈 세션은 여기서 켜야 다시 보여요. 연필 = 기기에 보일 이름 · 목록에서 숨기기.</p>
      <RenameSession s={edit} onClose={() => setEdit(null)} />
    </section>
  )
}

/** 켠 세션의 색: 로고 귀퉁이 점 (기기 세션 칸과 같은 자리) → 누르면 여섯 색 */
function ColorPick({ s, title, kind }: { s: Session; title: string; kind: string }) {
  const { flash, loadSes } = useBrain()
  const [open, setOpen] = useState(false)
  const [want, setWant] = useState<string | null>(null) // 보낸 뒤 목록에 올 때까지
  const cur = SES_COLOR.find((c) => c.key === (want ?? s.color)) || SES_COLOR[0]
  async function set(color: string) {
    setOpen(false)
    if (!color || color === cur.key) return
    setWant(color)
    try {
      await api("color", { agent: s.agent || "claude", id: s.id, color })
      s.color = color
    } catch (e) {
      flash(errText(e))
    }
    setWant(null)
    loadSes()
  }
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger render={<Button variant="ghost" size="icon" className="-m-1.5 size-11 shrink-0" aria-label={"색 (" + cur.label + "): " + title} />}>
        <span className="relative">
          <Logo kind={kind} />
          <span className="absolute -right-1 -bottom-1 size-3.5 rounded-full ring-2 ring-card" style={{ background: cur.hex }} />
        </span>
      </PopoverTrigger>
      <PopoverContent align="start" className="w-auto">
        <PopoverTitle className="truncate px-1">세션 색</PopoverTitle>
        <ToggleGroup spacing={0} value={[cur.key]} onValueChange={(v) => set(String(v[0] || ""))} aria-label="세션 색">
          {SES_COLOR.map((c) => (
            <ToggleGroupItem key={c.key} value={c.key} className="size-11 rounded-lg! p-0!" aria-label={c.label}>
              <span className="flex size-7 items-center justify-center rounded-full text-white" style={{ background: c.hex }}>
                {c.key === cur.key && <CheckIcon className={cn("size-4", c.key === "yellow" && "text-black")} strokeWidth={3} />}
              </span>
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      </PopoverContent>
    </Popover>
  )
}

function MoreRow({ onClick, children }: { onClick: () => void; children: React.ReactNode }) {
  return (
    <>
      <Separator />
      <Button variant="ghost" className="h-12 w-full rounded-none text-info-foreground" onClick={onClick}>
        {children}
      </Button>
    </>
  )
}

function RenameSession({ s, onClose }: { s: Session | null; onClose: () => void }) {
  const { flash, loadSes } = useBrain()
  const [title, setTitle] = useState("")
  const [busy, setBusy] = useState(false)
  useEffect(() => setTitle(s?.name || ""), [s])
  async function hide(on: boolean) {
    if (!s) return
    setBusy(true)
    try {
      await api("hide", { agent: s.agent || "claude", id: s.id, on })
      onClose()
    } catch (e) {
      flash(errText(e))
    }
    setBusy(false)
    loadSes()
  }
  async function save(v: string) {
    if (!s) return
    setBusy(true)
    try {
      await api("rename", { agent: s.agent || "claude", id: s.id, title: v.trim() }) // "" = 원래 제목으로
      onClose()
    } catch (e) {
      flash(errText(e))
    }
    setBusy(false)
    loadSes()
  }
  return (
    <Dialog open={!!s} onOpenChange={(o) => !o && onClose()}>
      <DialogContent showCloseButton={false}>
        <DialogHeader>
          <DialogTitle>기기에 보일 이름</DialogTitle>
          <DialogDescription className="break-all">원래 제목: {s?.title || s?.id}</DialogDescription>
        </DialogHeader>
        <Field>
          <FieldLabel htmlFor="ses-name">이름</FieldLabel>
          <Input
            id="ses-name"
            className="h-11"
            value={title}
            maxLength={TITLE_N}
            autoComplete="off"
            spellCheck={false}
            placeholder={s?.title || ""}
            onChange={(e) => setTitle(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && save(title)}
          />
          <FieldDescription>짧을수록 기기에서 잘 보여요. 비우면 원래 제목.</FieldDescription>
        </Field>
        <DialogFooter>
          <Button variant="outline" className="h-11 sm:mr-auto" onClick={() => hide(!s?.hidden)} disabled={busy}>
            {s?.hidden ? "목록에 다시 보이기" : "목록에서 숨기기"}
          </Button>
          {s?.name ? (
            <Button variant="outline" className="h-11" onClick={() => save("")} disabled={busy}>
              원래 제목으로
            </Button>
          ) : null}
          <DialogClose render={<Button variant="outline" className="h-11" />}>취소</DialogClose>
          <Button className="h-11" onClick={() => save(title)} isLoading={busy}>
            저장
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
