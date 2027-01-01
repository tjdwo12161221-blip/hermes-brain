import { useEffect, useRef, useState } from "react"
import { CheckIcon, CircleCheckIcon, CopyIcon, EllipsisIcon, ExternalLinkIcon, PlusIcon, TriangleAlertIcon } from "lucide-react"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Collapsible, CollapsibleContent } from "@/components/ui/collapsible"
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu"
import { Field, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Separator } from "@/components/ui/separator"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import { Switch } from "@/components/ui/switch"
import { api, errText } from "./api"
import { Confirm, Logo, SectionTitle, StatusBadge, SWITCH_HIT } from "./bits"
import { useBrain } from "./brain"
import { accountLine, agentTitle, isGemini, kindOf, planName, shownAgents } from "./format"
import type { Agent, Found, SignedIn, SignIn, WebState } from "./types"

const WORD: Record<string, string> = { ready: "준비됨", missing: "설치 안 됨", nologin: "로그인 필요", logged_out: "로그인 풀림", limit: "한도", off: "꺼짐" }
const MAIN = "claude" // 기본 로그인 계정 (뺄 수 없음)
const NAME_N = 20

export function Accounts() {
  const { S } = useBrain()
  const [rename, setRename] = useState<Agent | null>(null)
  const [remove, setRemove] = useState<Agent | null>(null)
  const [gemAsk, setGemAsk] = useState(false)
  const [login, setLogin] = useState<Ask | null>(null)
  const first = useRef(true)
  useEffect(() => {
    // 폰에서 클로드 화면에 다녀오는 사이 이 화면이 새로 켜졌으면 하던 로그인을 이어서 (처음 한 번만)
    if (!S || !first.current) return
    first.current = false
    if (S.login) setLogin({ key: S.login.key, name: S.login.name, going: S.login })
  }, [S])

  return (
    <section>
      <SectionTitle>AI · 계정</SectionTitle>
      <Card className="gap-0 py-0">
        {!S ? (
          <div className="flex flex-col gap-3 p-4">
            <Skeleton className="h-10" />
            <Skeleton className="h-10" />
          </div>
        ) : (
          <>
            {shownAgents(S.agents).map((a) => (
              <div key={a.key}>
                <AgentRow a={a} onRename={setRename} onRemove={setRemove} onLogin={(x) => setLogin({ key: x.key, name: x.name || (x.key === MAIN ? "메인" : x.label) })} onGemini={() => setGemAsk(true)} gemAsk={gemAsk && isGemini(a)} />
                {gemAsk && isGemini(a) && <GeminiConsent onClose={() => setGemAsk(false)} />}
                <Separator />
              </div>
            ))}
            <AddAccount onLogin={() => setLogin({ key: "", name: "" })} />
          </>
        )}
      </Card>
      <RenameAccount a={rename} onClose={() => setRename(null)} />
      <RemoveAccount a={remove} onClose={() => setRemove(null)} />
      {login && <LoginDialog ask={login} onClose={() => setLogin(null)} />}
    </section>
  )
}

function AgentRow({
  a,
  onRename,
  onRemove,
  onLogin,
  onGemini,
  gemAsk,
}: {
  a: Agent
  onRename: (a: Agent) => void
  onRemove: (a: Agent) => void
  onLogin: (a: Agent) => void
  onGemini: () => void
  gemAsk: boolean
}) {
  const { S, act } = useBrain()
  const [want, setWant] = useState<boolean | null>(null) // 보낸 뒤 답 올 때까지 보일 값
  if (!S) return null
  const gem = isGemini(a)
  const consent = S.gemini.consent
  let st = a.status
  let fix = a.fix || ""
  if (gem && consent && a.on && st === "off") {
    st = "" // 동의 직후: 뇌가 다음 확인 때 바꿈 (표 = 확인 중)
    fix = ""
  }
  if (st === "ready" && a.account?.auth === "none") {
    // 1.6.12 켜 뒀지만 이 계정 로그인이 없음 = 시키면 실패함
    st = "nologin"
  }
  const needConsent = gem && !consent
  const tone = needConsent ? "warn" : st === "ready" ? "ok" : st === "off" || !st ? "muted" : "bad"
  const word = needConsent ? "동의 필요" : WORD[st] || st || "확인 중"
  const checked = want ?? (gem ? (a.on && consent) || gemAsk : a.on)
  const line = needConsent ? "켜려면 동의 한 번" : accountLine(a.account)
  const claude = kindOf(a) === "claude"

  async function onChange(on: boolean) {
    if (gem && on && !consent) return onGemini() // 켤 때 경고 · 동의 먼저
    setWant(on)
    if (gem && !on) await act("gemini", { on: false })
    else await act("agent", { key: a.key, on })
    setWant(null)
  }

  const badge = (
    <StatusBadge tone={tone} className="shrink-0">
      {word}
    </StatusBadge>
  )
  const loginBtn = (
    <Button className="h-11 shrink-0" onClick={() => onLogin(a)}>
      로그인
    </Button>
  )
  return (
    <div className="flex min-h-16 items-center gap-3 px-4 py-2.5">
      <Logo kind={kindOf(a)} label={a.label} />
      <div className="min-w-0 flex-1">
        <div className="flex min-w-0 flex-wrap items-center gap-x-1.5 gap-y-1">
          <span className="font-medium">{a.label}</span>
          {a.name && (
            <Badge variant="secondary" className="h-auto min-h-5 max-w-full shrink whitespace-normal [overflow-wrap:anywhere]">
              {a.name}
            </Badge>
          )}
        </div>
        {line && <p className="truncate text-xs text-muted-foreground">{line}</p>}
        {fix && <p className="text-xs break-keep text-destructive [overflow-wrap:anywhere]">{fix}</p>}
        <div className="mt-1 flex flex-wrap items-center gap-2 sm:hidden">
          {badge}
          {st === "nologin" && loginBtn}
        </div>
      </div>
      <div className="hidden items-center gap-2 sm:flex">
        {badge}
        {st === "nologin" && loginBtn}
      </div>
      {claude && (
        <DropdownMenu>
          <DropdownMenuTrigger render={<Button variant="ghost" size="icon" className="size-11 shrink-0" aria-label={agentTitle(a) + " 메뉴"} />}>
            <EllipsisIcon />
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-40">
            <DropdownMenuItem className="min-h-11" onClick={() => onRename(a)}>
              이름 바꾸기
            </DropdownMenuItem>
            <DropdownMenuItem className="min-h-11" onClick={() => onLogin(a)}>
              다시 로그인
            </DropdownMenuItem>
            {a.key !== MAIN && (
              <DropdownMenuItem className="min-h-11" variant="destructive" onClick={() => onRemove(a)}>
                빼기
              </DropdownMenuItem>
            )}
          </DropdownMenuContent>
        </DropdownMenu>
      )}
      <Switch checked={checked} onCheckedChange={onChange} disabled={want !== null} aria-label={agentTitle(a) + " 켜기"} className={SWITCH_HIT} />
    </div>
  )
}

/** 제미나이 켤 때: 경고를 보이고 동의 (1.1 처럼 그 줄 아래에서) → gemini {on, agree} (+ 꺼 둔 설정이면 agent on) */
function GeminiConsent({ onClose }: { onClose: () => void }) {
  const { S, flash, load } = useBrain()
  const [busy, setBusy] = useState(false)
  async function agree() {
    setBusy(true)
    try {
      await api("gemini", { on: true, agree: true })
      const g = S?.agents.find(isGemini)
      if (g && !g.on) await api("agent", { key: g.key, on: true })
      onClose()
    } catch (e) {
      flash(errText(e))
    }
    setBusy(false)
    await load()
  }
  return (
    <div className="px-4 pb-3">
      <Confirm icon={<TriangleAlertIcon />} title="제미나이를 켤까요?" desc={S?.gemini.warning} yes="동의하고 켜기" busy={busy} onNo={onClose} onYes={agree} />
    </div>
  )
}

function RenameAccount({ a, onClose }: { a: Agent | null; onClose: () => void }) {
  const { act } = useBrain()
  const [name, setName] = useState("")
  const [busy, setBusy] = useState(false)
  useEffect(() => setName(a?.name || ""), [a])
  async function save() {
    if (!a) return
    setBusy(true)
    if (await act("account", { key: a.key, name: name.trim() }, true)) onClose()
    setBusy(false)
  }
  return (
    <Dialog open={!!a} onOpenChange={(o) => !o && onClose()}>
      <DialogContent showCloseButton={false}>
        <DialogHeader>
          <DialogTitle>계정 이름</DialogTitle>
          <DialogDescription>{accountLine(a?.account) || a?.label}</DialogDescription>
        </DialogHeader>
        <Field>
          <FieldLabel htmlFor="acct-name">이름</FieldLabel>
          <Input
            id="acct-name"
            className="h-11"
            value={name}
            maxLength={NAME_N}
            autoComplete="off"
            spellCheck={false}
            placeholder="예: 회사"
            onChange={(e) => setName(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && save()}
          />
        </Field>
        <DialogFooter>
          <DialogClose render={<Button variant="outline" className="h-11" />}>취소</DialogClose>
          <Button className="h-11" onClick={save} isLoading={busy} disabled={!name.trim()}>
            저장
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function RemoveAccount({ a, onClose }: { a: Agent | null; onClose: () => void }) {
  const { act } = useBrain()
  const [busy, setBusy] = useState(false)
  async function go() {
    if (!a) return
    setBusy(true)
    if (await act("account_remove", { key: a.key }, true)) onClose()
    setBusy(false)
  }
  return (
    <Dialog open={!!a} onOpenChange={(o) => !o && onClose()}>
      <DialogContent showCloseButton={false}>
        <DialogHeader>
          <DialogTitle>「{a?.name || a?.label}」 계정을 뺄까요?</DialogTitle>
          <DialogDescription>이 계정 세션은 기기에서 안 보여요. 다시 더할 수 있어요.</DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <DialogClose render={<Button variant="outline" className="h-11" />}>취소</DialogClose>
          <Button variant="destructive" className="h-11" onClick={go} isLoading={busy}>
            빼기
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function defaultName(f: Found, n: number) {
  const s = (f.label || "").replace(/^\.?claude[-_ ]?/i, "").trim()
  return (s || "계정 " + n).slice(0, NAME_N)
}

type Ask = { key: string; name: string; going?: SignIn }

/** 앱에서 클로드 로그인 (1.6.14): 클로드 화면 열기 → 승인하면 나오는 코드 붙여 넣기 → 누구로 됐는지.
    비밀번호 · 승인은 클로드 화면에서 직접. 닫으면 기다리던 로그인도 그만둠 */
function LoginDialog({ ask, onClose }: { ask: Ask; onClose: () => void }) {
  const { load, loadSes } = useBrain()
  const [cur, setCur] = useState<SignIn | null>(ask.going ?? null)
  const [code, setCode] = useState("")
  const [done, setDone] = useState<SignedIn | null>(null)
  const [err, setErr] = useState("")
  const [busy, setBusy] = useState(false)
  const [copied, setCopied] = useState(false)
  const key = done?.key || ask.key
  const alive = useRef(true)

  async function start(k: string) {
    setErr("")
    setCode("")
    setDone(null)
    setCur(null)
    setBusy(true)
    try {
      const d = await api<{ login: SignIn }>("login_start", k ? { key: k } : {})
      if (!alive.current) return void api("login_stop", {}).catch(() => {}) // 주소를 기다리는 사이 닫음
      setCur(d.login)
    } catch (e) {
      if (alive.current) setErr(errText(e))
    }
    setBusy(false)
  }
  useEffect(() => {
    alive.current = true
    if (!ask.going) start(ask.key)
    return () => {
      alive.current = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  async function send() {
    setBusy(true)
    setErr("")
    try {
      setDone(await api<SignedIn & { ok: boolean }>("login_code", { code }))
      setCur(null)
      await Promise.all([load(), loadSes()])
    } catch (e) {
      setErr(errText(e))
      // 코드가 틀리면 클로드가 그 로그인을 끝냄 → 새 주소부터 다시
      const st = await api<WebState>("state").catch(() => null)
      if (st && !st.login) setCur(null)
    }
    setBusy(false)
  }

  function close() {
    if (cur) api("login_stop", {}).then(load, () => {})
    onClose()
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(cur?.url || "")
      setCopied(true)
      window.setTimeout(() => setCopied(false), 2000)
    } catch {
      setErr("복사를 못 했어요 · 위 단추로 열어 주세요")
    }
  }

  return (
    <Dialog open onOpenChange={(o) => !o && close()}>
      <DialogContent showCloseButton={false}>
        <DialogHeader>
          <DialogTitle>{ask.key ? `「${ask.name}」 로그인` : "새 클로드 계정 로그인"}</DialogTitle>
          <DialogDescription>{done ? "로그인됐어요" : "클로드 화면에서 승인하면 코드가 나와요"}</DialogDescription>
        </DialogHeader>
        {done ? (
          <div className="flex flex-col gap-3">
            <p className="flex items-center gap-2 font-medium [overflow-wrap:anywhere]">
              <CircleCheckIcon className="size-5 shrink-0 text-success-foreground" />
              {[done.email, planName(done.plan)].filter(Boolean).join(" · ") || "로그인 정보는 곧 보여요"}
            </p>
            {done.same && (
              <Alert>
                <TriangleAlertIcon />
                <AlertTitle>「{done.same}」 과 같은 계정이에요</AlertTitle>
                <AlertDescription className="break-keep">사용량을 같이 써요. 나눠 쓰려면 다른 계정으로 다시 로그인하세요.</AlertDescription>
              </Alert>
            )}
          </div>
        ) : cur ? (
          <div className="flex flex-col gap-4">
            <div className="flex flex-col gap-2">
              <Button className="h-12 w-full" nativeButton={false} render={<a href={cur.url} target="_blank" rel="noreferrer" />}>
                <ExternalLinkIcon /> 1. 클로드 로그인 화면 열기
              </Button>
              <p className="text-xs break-keep text-muted-foreground">다른 계정이 보이면 승인하지 말고 계정을 바꾸거나, 주소를 복사해 시크릿 창에 붙여 넣으세요.</p>
              <Button variant="outline" className="h-12 self-start" onClick={copy}>
                {copied ? <CheckIcon /> : <CopyIcon />} {copied ? "복사했어요" : "주소 복사"}
              </Button>
            </div>
            <Field>
              <FieldLabel htmlFor="login-code">2. 나온 코드 붙여 넣기</FieldLabel>
              <Input
                id="login-code"
                className="h-12"
                value={code}
                autoComplete="off"
                autoCapitalize="none"
                spellCheck={false}
                placeholder="코드"
                onChange={(e) => setCode(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && code.trim() && !busy && send()}
              />
            </Field>
          </div>
        ) : (
          busy && (
            <p className="flex items-center gap-2 text-sm text-muted-foreground">
              <Spinner /> 로그인 주소를 받는 중…
            </p>
          )
        )}
        {err && (
          <p role="alert" className="text-sm break-keep text-destructive">
            {err}
          </p>
        )}
        <DialogFooter>
          <Button variant="outline" className="h-12" onClick={close}>
            {done ? "닫기" : "취소"}
          </Button>
          {cur ? (
            <Button className="h-12" onClick={send} isLoading={busy} disabled={!code.trim()}>
              로그인
            </Button>
          ) : (
            (err || done?.same) && (
              <Button className="h-12" onClick={() => start(key)} isLoading={busy}>
                {done ? "다른 계정으로 다시" : "다시 하기"}
              </Button>
            )
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function AddAccount({ onLogin }: { onLogin: () => void }) {
  const { S, act, load, loadSes } = useBrain()
  const [open, setOpen] = useState(false)
  const [found, setFound] = useState<Found[] | null>(null)
  const [err, setErr] = useState("")
  const [pick, setPick] = useState<Found | null>(null)
  const [name, setName] = useState("")
  const [busy, setBusy] = useState(false)
  const alive = useRef(true)
  const again = useRef<number | undefined>(undefined)
  useEffect(
    () => () => {
      alive.current = false
      window.clearTimeout(again.current)
    },
    [],
  )

  async function find() {
    window.clearTimeout(again.current)
    setErr("")
    try {
      const d = await api<{ busy?: boolean; found?: Found[] }>("accounts")
      if (!alive.current) return
      setFound(d.found || [])
      if (d.busy) again.current = window.setTimeout(find, 1500) // 뇌가 아직 찾는 중
    } catch (e) {
      if (alive.current) setErr(errText(e))
    }
  }

  function toggle() {
    const o = !open
    setOpen(o)
    if (o) {
      setFound(null)
      find()
    } else window.clearTimeout(again.current)
  }

  async function add() {
    if (!pick) return
    setBusy(true)
    if (await act("account_add", { dir: pick.dir, name: name.trim() })) {
      setPick(null)
      await Promise.all([find(), loadSes()])
    }
    setBusy(false)
    await load()
  }

  const fresh = (found || []).filter((f) => !f.added)
  const nClaude = S ? S.agents.filter((a) => kindOf(a) === "claude").length : 0
  return (
    <Collapsible open={open}>
      <button type="button" onClick={toggle} aria-expanded={open} className="flex min-h-16 w-full items-center gap-3 px-4 py-2.5 text-left outline-none hover:bg-muted/50 focus-visible:bg-muted">
        <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-info/10 text-info-foreground">
          <PlusIcon className="size-4" />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block font-medium text-info-foreground">클로드 계정 더하기</span>
          <span className="block text-xs text-muted-foreground">여기서 바로 로그인하거나, 이 PC 에 로그인된 계정을 골라요</span>
        </span>
      </button>
      <CollapsibleContent>
        <div className="flex flex-col gap-2 px-4 pb-3 sm:pl-15">
          <Button
            className="h-11 self-start"
            onClick={() => {
              setOpen(false) // 더하고 나면 목록이 바뀌니 다시 열 때 새로 찾음
              onLogin()
            }}
          >
            <PlusIcon /> 새 계정 로그인
          </Button>
          {err ? (
            <p className="text-sm text-destructive">{err}</p>
          ) : found === null ? (
            <p className="flex items-center gap-2 text-sm text-muted-foreground">
              <Spinner /> 찾는 중…
            </p>
          ) : (
            <>
              <p className="text-xs text-muted-foreground">{fresh.length ? "찾음 · 새 클로드 로그인 " + fresh.length : "새로 찾은 클로드 로그인이 없어요"}</p>
              {found.map((f) => (
                <div key={f.dir} className="flex items-center gap-3 rounded-lg bg-muted/60 px-3 py-2">
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-sm font-medium">{f.label || f.dir}</div>
                    <div className="truncate text-xs text-muted-foreground">{[f.email, planName(f.plan)].filter(Boolean).join(" · ") || "로그인 정보 없음"}</div>
                  </div>
                  {f.added ? (
                    <Badge variant="outline" className="shrink-0">
                      더함
                    </Badge>
                  ) : (
                    <Button
                      className="h-11 shrink-0"
                      onClick={() => {
                        setPick(f)
                        setName(defaultName(f, nClaude + 1))
                      }}
                    >
                      더하기
                    </Button>
                  )}
                </div>
              ))}
            </>
          )}
        </div>
      </CollapsibleContent>
      <Dialog open={!!pick} onOpenChange={(o) => !o && setPick(null)}>
        <DialogContent showCloseButton={false}>
          <DialogHeader>
            <DialogTitle>클로드 계정 더하기</DialogTitle>
            <DialogDescription>{[pick?.label, pick?.email].filter(Boolean).join(" · ")}</DialogDescription>
          </DialogHeader>
          <Field>
            <FieldLabel htmlFor="acct-add-name">이름</FieldLabel>
            <Input
              id="acct-add-name"
              className="h-11"
              value={name}
              maxLength={NAME_N}
              autoComplete="off"
              spellCheck={false}
              placeholder="예: 회사"
              onChange={(e) => setName(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && name.trim() && add()}
            />
          </Field>
          <DialogFooter>
            <DialogClose render={<Button variant="outline" className="h-11" />}>취소</DialogClose>
            <Button className="h-11" onClick={add} isLoading={busy} disabled={!name.trim()}>
              더하기
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Collapsible>
  )
}
