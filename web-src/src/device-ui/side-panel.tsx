import { useCallback, useEffect, useRef, useState } from "react"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Item, ItemActions, ItemContent, ItemDescription, ItemTitle } from "@/components/ui/item"
import { Separator } from "@/components/ui/separator"
import { Spinner } from "@/components/ui/spinner"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { currentTab, device, useDevice, type DeviceFail, type DeviceSnap, type DeviceTab } from "./bridge"
import { MessageList } from "./chat/message-list"
import { PendingBar } from "./chat/pending-bar"
import { NextChoices, PromptCard } from "./chat/prompt-card"
import { PromptInput } from "./chat/prompt-input"
import { useSessionFeed } from "./feed"
import { guardKeys } from "./keys"
import { Logo, SessionTabs } from "./session-tabs"

// 새 세션 = 옆 칸 맨 앞 탭에서만 (기기 화면엔 없음). 보내면 /api/new → 새 탭이 생기면 그 칸으로 감.
// 계정이 둘 이상이면 고른 계정 (agent) 으로 엶. 하나뿐이면 안 보냄 = 뇌 기본.
async function openNew(text: string, agent: string): Promise<string> {
  try {
    const body = JSON.stringify(agent ? { text, agent } : { text })
    const r = await fetch("/api/new", { method: "POST", headers: { "Content-Type": "application/json" }, body })
    const j = await r.json().catch(() => ({}))
    return j.ok ? "" : String(j.error || "안 열렸어요")
  } catch {
    return "PC 에 못 보냈어요 · PC 가 켜져 있는지 봐 주세요"
  }
}

const LIMIT = 2000 // 한 번에 보내는 글자 (뇌와 같음)
const NEW_WAIT_MS = 20000 // 새 세션이 이 안에 안 보이면 글을 돌려주고 볼 곳을 말함
const NEW = "new"

const STATE: Record<string, string> = { working: "일하는 중", question: "답 기다림", stalled: "멈춤", done: "준비됨" }
const PLAIN_NOTE = new Set(["", "작업 중", "생각 중", "일하는 중"])

const dur = (s: number) => (s < 60 ? s + "초" : s < 3600 ? Math.floor(s / 60) + "분" : Math.floor(s / 3600) + "시간")

/** 일하는 중이면 몇 초째인지 (뇌 값 + 받은 뒤 흐른 시간, 1 초마다). 뇌 값이 없으면 (PC 앱에 넣는 중 등) 여기서 본 때부터. 아니면 null. */
function useElapsed(tab: DeviceTab | null): number | null {
  const on = tab?.state === "working"
  const key = on ? `${tab!.id}|${tab!.since ?? "here"}` : ""
  const [base, setBase] = useState({ key: "", at: 0 })
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (!key) return
    setBase({ key, at: Date.now() })
    setNow(Date.now())
    const t = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(t)
  }, [key])
  if (!on) return null
  if (base.key !== key) return tab!.since ?? 0
  return (tab!.since ?? 0) + Math.max(0, Math.floor((now - base.at) / 1000))
}

function stateText(t: DeviceTab, sec: number | null): string {
  if (t.state === "working") return t.stopping ? "멈추는 중" : "일하는 중" + (sec != null ? " · " + dur(sec) : "")
  if (t.state === "stalled") return t.note === "멈춤" ? "내가 멈춤" : "멈춤"
  return STATE[t.state] ?? ""
}

// 다른 세션들 한눈에: 「답 기다림 N」 · 「일하는 중 N」 (지금 칸 빼고). 누르면 그 상태인 다음 세션으로.
function Glance({ snap }: { snap: DeviceSnap }) {
  const others = snap.tabs.filter((t) => t.id !== snap.current)
  const go = (st: string) => {
    const L = others.filter((t) => t.state === st)
    if (L.length) device()?.select(L[0].id)
  }
  const q = others.filter((t) => t.state === "question").length
  const w = others.filter((t) => t.state === "working").length
  if (!q && !w) return null
  return (
    <div className="ms-auto flex shrink-0 items-center gap-1" data-slot="glance">
      {q ? (
        <Button variant="outline" size="xs" className="h-7 gap-1.5 rounded-full px-2.5 max-md:h-11" onClick={() => go("question")}>
          <span className="size-2 rounded-full bg-[#ff9f0a]" aria-hidden />
          답 기다림 {q}
        </Button>
      ) : null}
      {w ? (
        <Button variant="outline" size="xs" className="h-7 gap-1.5 rounded-full px-2.5 max-md:h-11" onClick={() => go("working")}>
          <span className="size-2 animate-pulse rounded-full bg-[#0a84ff]" aria-hidden />
          일하는 중 {w}
        </Button>
      ) : null}
    </div>
  )
}

/** 끝내 못 들어간 말 (1.6.12): 까닭 + 글 칸에 다시 넣기 · 지우기. */
function FailList({ fails, onAgain, onDrop }: { fails: DeviceFail[]; onAgain: (f: DeviceFail) => void; onDrop: (f: DeviceFail) => void }) {
  return (
    <div className="flex max-h-[30dvh] shrink-0 flex-col gap-1.5 overflow-y-auto px-3 pb-2" data-slot="fail-list">
      {fails.map((f) => (
        <Item key={f.mid} size="sm" variant="outline" className="border-destructive/40 bg-destructive/5">
          <ItemContent className="min-w-0">
            <ItemTitle className="line-clamp-none text-destructive">{f.why || "못 넣었어요"}</ItemTitle>
            <ItemDescription className="line-clamp-3 text-foreground select-text">{f.text}</ItemDescription>
          </ItemContent>
          <ItemActions className="basis-full justify-end">
            <Button size="sm" variant="ghost" className="max-md:h-10" onClick={() => onDrop(f)}>
              지우기
            </Button>
            <Button size="sm" variant="outline" className="max-md:h-10" onClick={() => onAgain(f)}>
              글 칸에 넣기
            </Button>
          </ItemActions>
        </Item>
      ))}
    </div>
  )
}

export function SidePanel() {
  const snap = useDevice()
  const [isNew, setIsNew] = useState(false)
  const [note, setNote] = useState("")
  const [acct, setAcct] = useState("")
  const accts = snap.accts
  const pick = accts.some((a) => a.key === acct) ? acct : ((accts.find((a) => a.def) ?? accts[0])?.key ?? "")
  const before = useRef<{ ids: Set<string>; text: string; late: number } | null>(null)
  const tab = isNew ? null : currentTab(snap)
  const newMode = !tab
  // 1.6.12 쓰던 글 = 세션마다 따로 (탭을 옮겨도 남의 세션에 안 섞임) · 글 칸 위 한 줄 안내 (say) 도 그 세션 것만
  const key = tab ? tab.id : NEW
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const [say, setSay] = useState({ key: "", text: "" })
  const giveBack = useCallback((k: string, text: string) => {
    setDrafts((d) => ({ ...d, [k]: d[k]?.trim() && d[k] !== text ? text + "\n" + d[k] : text }))
  }, [])
  const type = (t: string) => {
    const cut = t.length - LIMIT
    setDrafts((d) => ({ ...d, [key]: cut > 0 ? t.slice(0, LIMIT) : t }))
    setSay({ key, text: cut > 0 ? `2,000자까지예요 · 뒤 ${cut.toLocaleString("en")}자가 잘렸어요` : "" })
  }
  const tell = (text: string) => {
    const r = device()?.send(text)
    if (r?.ok) {
      setSay({ key: "", text: "" })
      return true
    }
    setSay({
      key,
      text: (r?.error === "perm" ? "위 선택지에 먼저 답해 주세요" : "이 세션이 목록에서 빠졌어요") + " · 쓴 글은 그대로 있어요",
    })
    return false
  }
  // 뇌가 거절한 글 · 취소한 글 = 그 세션 글 칸으로 돌려받음
  const back = snap.back
  const seen = useRef(back?.n ?? 0)
  useEffect(() => {
    if (!back || back.n === seen.current) return
    seen.current = back.n
    giveBack(back.sid, back.text)
    setSay({ key: back.sid, text: back.why ? (back.why.startsWith("못 보냈") ? back.why : "못 보냈어요 · " + back.why) : "" })
  }, [back, giveBack])

  // 기기에서 칸을 넘기면 새 세션 탭에서 나옴
  useEffect(() => setIsNew(false), [snap.current])
  // 새 세션을 보낸 뒤 처음 보이는 새 탭 = 방금 연 세션 → 그 칸으로
  useEffect(() => {
    if (!before.current) return
    const { ids, text, late } = before.current
    const fresh = snap.tabs.find((t) => !ids.has(t.id))
    if (!fresh) return
    window.clearTimeout(late)
    before.current = null
    setNote("")
    setDrafts((d) => (d[NEW] === text ? { ...d, [NEW]: "" } : d)) // 늦게라도 열렸으면 돌려준 글은 치움
    setIsNew(false)
    device()?.select(fresh.id)
  }, [snap.tabs])
  const sendNew = async (text: string) => {
    const ids = new Set(snap.tabs.map((t) => t.id))
    setNote("새 세션 여는 중…")
    const err = await openNew(text, accts.length > 1 ? pick : "")
    if (err) {
      setNote(err)
      return false
    }
    if (before.current) window.clearTimeout(before.current.late)
    const late = window.setTimeout(() => {
      giveBack(NEW, text)
      setNote("아직 안 열렸어요 · PC 에서 클로드 로그인을 확인하고 다시 보내 주세요")
    }, NEW_WAIT_MS)
    before.current = { ids, text, late }
    setNote("새 세션 여는 중… 열리면 이 탭으로 넘어가요")
    return true
  }
  const { turns, loading, failed, retry, more, loadMore } = useSessionFeed(tab)
  const prompt = snap.prompt && snap.prompt.sid === snap.current ? snap.prompt : null
  const title = tab ? tab.title : "새 세션"
  const sec = useElapsed(tab)
  const working = tab?.state === "working"
  const off = snap.conn === "off"
  const st = tab ? stateText(tab, off ? null : sec) : ""
  const state = off && st ? "끊기기 전: " + st : st
  const big = !!prompt && (prompt.kind === "perm" || prompt.kind === "ask")
  const pending = tab && snap.pending ? snap.pending : null
  const next = tab && prompt && !big ? prompt : null
  // 글 칸 바로 위 한 자리 (1.4.16): 다음 후보 칩 → 3 초 보내기 막대 → 일하는 중 줄이 같은 높이로 바뀜 (화면이 안 덜컹)
  // 1.4.18: 세션 칸이면 늘 있음 (내가 멈춤 · 질문 기다림 · 빈 때도 같은 높이)
  // 1.6.12: 안내 (못 보낸 까닭 · 잘린 글자) → 끊김 · 쌓아 둔 말 → 그다음이 평소 것
  const kept = snap.kept ? `못 보낸 말 ${snap.kept} · 다시 붙으면 보내요` : ""
  const line = say.key === key && say.text ? say.text : off ? "PC 와 끊겼어요 · PC 가 켜져 있는지 봐 주세요" + (kept ? " · " + kept : "") : kept
  const slot = !!tab || !!line
  const myStop = tab?.state === "stalled" && tab.note === "멈춤"
  return (
    <div onKeyDown={guardKeys} onKeyUp={guardKeys}>
      <Card className="h-[min(640px,78vh)] min-h-[440px] gap-0 py-0 max-md:h-auto max-md:min-h-0" data-slot="session-panel">
        <div className="flex flex-col gap-2.5 px-3 pt-3 pb-2.5">
          <div className="flex min-w-0 items-center gap-2 px-1 max-[400px]:flex-wrap max-[400px]:gap-y-1">
            {/* 왼쪽 위 = 이 세션의 AI 아이콘 (기기 세션 머리와 같게, 1.6.18) */}
            <div className="flex min-w-0 items-center gap-2 max-[400px]:basis-full" data-slot="panel-icon">
              {tab ? <Logo kind={tab.kind} className="size-6 text-xs" /> : null}
              <h2 className="min-w-0 truncate text-base font-semibold max-[400px]:line-clamp-2 max-[400px]:whitespace-normal" data-slot="panel-title">
                {title}
              </h2>
            </div>
            {state ? <span className="shrink-0 truncate text-xs text-muted-foreground">{state}</span> : null}
            <Glance snap={snap} />
          </div>
          <SessionTabs snap={snap} isNew={newMode} onNew={setIsNew} />
        </div>
        <Separator />
        <div
          className={
            "flex min-h-0 flex-1 flex-col " +
            (big && tab ? "max-md:max-h-[26vh] max-md:min-h-[170px]" : "max-md:max-h-[56vh] max-md:min-h-[300px]") // 질문 · 허락 카드가 뜨면 폰에선 대화 칸을 줄여 카드가 첫 화면에
          }
        >
          <MessageList
            sid={tab ? snap.current : ""}
            emptyText={newMode ? note || "할 일을 적으면 PC 에 새 세션이 열려요." : undefined}
            hideNext={!!prompt && !!tab && prompt.kind !== "perm" && prompt.kind !== "ask"}
            turns={turns}
            working={working}
            stalled={tab?.state === "stalled" ? tab.note || "멈춤" : null}
            loading={loading}
            failed={failed}
            onRetry={retry}
            more={more}
            onMore={loadMore}
            view={snap.view}
          />
        </div>
        {big && tab ? <PromptCard prompt={prompt!} /> : null}
        {tab?.fails?.length ? (
          <FailList
            fails={tab.fails}
            onAgain={(f) => {
              giveBack(tab.id, f.text)
              device()?.drop(tab.id, f.mid)
            }}
            onDrop={(f) => device()?.drop(tab.id, f.mid)}
          />
        ) : null}
        {slot ? (
          <div className="flex min-h-14 shrink-0 items-center px-3 py-1.5" data-slot="bottom-slot">
            {pending ? (
              <PendingBar pending={pending} />
            ) : line ? (
              <p className={"line-clamp-2 min-w-0 px-1 text-sm leading-5 font-medium" + (off ? " text-destructive" : "")} role="status" data-slot="say">
                {line}
              </p>
            ) : next ? (
              <NextChoices prompt={next} />
            ) : working ? (
              <div className="flex min-w-0 items-center gap-2 px-1 text-sm text-muted-foreground" role="status" data-slot="working">
                <Spinner aria-hidden="true" role="presentation" />
                <span className="shrink-0">{tab?.stopping ? "멈추는 중…" : "일하는 중" + (sec != null ? " · " + dur(sec) : "…")}</span>
                {!tab?.stopping && tab && !PLAIN_NOTE.has(tab.note) ? <span className="min-w-0 truncate">· {tab.note}</span> : null}
              </div>
            ) : myStop || big ? (
              <p className="min-w-0 truncate px-1 text-sm text-muted-foreground" role="status" data-slot="idle-note">
                {myStop ? "내가 멈춤 · 이어서 말하면 다시 시작해요" : prompt?.kind === "perm" ? "위 허락 요청에 답하면 이어서 해요" : "위 질문에 답하면 이어서 해요"}
              </p>
            ) : null}
          </div>
        ) : null}
        {newMode && accts.length > 1 ? (
          <div className="flex items-center gap-2 border-t px-3 pt-2.5" data-slot="new-acct">
            <span className="shrink-0 text-xs text-muted-foreground">열 계정</span>
            <ToggleGroup
              variant="outline"
              size="sm"
              value={[pick]}
              onValueChange={(v) => v[0] && setAcct(String(v[0]))}
              className="flex-wrap"
            >
              {accts.map((a) => (
                <ToggleGroupItem key={a.key} value={a.key} aria-label={a.label} className="gap-1.5 px-2.5">
                  <Logo kind={a.kind} />
                  {a.label}
                </ToggleGroupItem>
              ))}
            </ToggleGroup>
          </div>
        ) : null}
        <PromptInput
          key={newMode ? "new" : "tell"}
          value={drafts[key] ?? ""}
          onChange={type}
          placeholder={tab ? "이 세션에 할 말" : "새 세션에 맡길 일"}
          talk={snap.talk}
          onSend={newMode ? sendNew : tell}
          working={!newMode && working}
          stopping={!!tab?.stopping || (!!pending && pending.label.startsWith("멈추기"))}
          onStop={() => device()?.stop()}
        />
      </Card>
    </div>
  )
}
