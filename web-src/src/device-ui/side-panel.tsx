import { useEffect, useRef, useState } from "react"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Separator } from "@/components/ui/separator"
import { Spinner } from "@/components/ui/spinner"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { currentTab, device, useDevice, type DeviceSnap, type DeviceTab } from "./bridge"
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
    return "뇌에 못 보냈어요"
  }
}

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

// 다른 세션들 한눈에: 「물음 N」 · 「일하는 중 N」 (지금 칸 빼고). 누르면 그 상태인 다음 세션으로.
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
        <Button variant="outline" size="xs" className="h-7 gap-1.5 rounded-full px-2.5 max-md:h-8" onClick={() => go("question")}>
          <span className="size-2 rounded-full bg-[#ff9f0a]" aria-hidden />
          물음 {q}
        </Button>
      ) : null}
      {w ? (
        <Button variant="outline" size="xs" className="h-7 gap-1.5 rounded-full px-2.5 max-md:h-8" onClick={() => go("working")}>
          <span className="size-2 animate-pulse rounded-full bg-[#0a84ff]" aria-hidden />
          일하는 중 {w}
        </Button>
      ) : null}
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
  const before = useRef<Set<string> | null>(null)
  const tab = isNew ? null : currentTab(snap)
  const newMode = !tab

  // 기기에서 칸을 넘기면 새 세션 탭에서 나옴
  useEffect(() => setIsNew(false), [snap.current])
  // 새 세션을 보낸 뒤 처음 보이는 새 탭 = 방금 연 세션 → 그 칸으로
  useEffect(() => {
    if (!before.current) return
    const fresh = snap.tabs.find((t) => !before.current?.has(t.id))
    if (!fresh) return
    before.current = null
    setNote("")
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
    before.current = ids
    setNote("새 세션 여는 중… 열리면 이 탭으로 넘어가요")
    return true
  }
  const { turns, loading, more, loadMore } = useSessionFeed(tab)
  const prompt = snap.prompt && snap.prompt.sid === snap.current ? snap.prompt : null
  const title = tab ? tab.title : "새 세션"
  const sec = useElapsed(tab)
  const working = tab?.state === "working"
  const state = tab ? stateText(tab, sec) : ""
  const big = !!prompt && (prompt.kind === "perm" || prompt.kind === "ask")
  const pending = tab && snap.pending ? snap.pending : null
  const next = tab && prompt && !big ? prompt : null
  // 글 칸 바로 위 한 자리 (1.4.16): 다음 후보 칩 → 3 초 보내기 막대 → 일하는 중 줄이 같은 높이로 바뀜 (화면이 안 덜컹)
  // 1.4.18: 세션 칸이면 늘 있음 (내가 멈춤 · 질문 기다림 · 빈 때도 같은 높이)
  const slot = !!tab
  const myStop = tab?.state === "stalled" && tab.note === "멈춤"
  return (
    <div onKeyDown={guardKeys} onKeyUp={guardKeys}>
      <Card className="h-[min(640px,78vh)] min-h-[440px] gap-0 py-0 max-[900px]:h-auto max-[900px]:min-h-0" data-slot="session-panel">
        <div className="flex flex-col gap-2.5 px-3 pt-3 pb-2.5">
          <div className="flex min-w-0 items-center gap-2 px-1">
            <h2 className="min-w-0 truncate text-base font-semibold" data-slot="panel-title">
              {title}
            </h2>
            {state ? <span className="shrink-0 truncate text-xs text-muted-foreground">{state}</span> : null}
            <Glance snap={snap} />
          </div>
          <SessionTabs snap={snap} isNew={newMode} onNew={setIsNew} />
        </div>
        <Separator />
        <div
          className={
            "flex min-h-0 flex-1 flex-col " +
            (big && tab ? "max-[900px]:max-h-[26vh] max-[900px]:min-h-[170px]" : "max-[900px]:max-h-[56vh] max-[900px]:min-h-[300px]") // 질문 · 허락 카드가 뜨면 폰에선 대화 칸을 줄여 카드가 첫 화면에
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
            more={more}
            onMore={loadMore}
            view={snap.view}
          />
        </div>
        {big && tab ? <PromptCard prompt={prompt!} /> : null}
        {slot ? (
          <div className="flex h-14 shrink-0 items-center px-3 md:h-12" data-slot="bottom-slot">
            {pending ? (
              <PendingBar pending={pending} />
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
          placeholder={tab ? "이 세션에 할 말" : "새 세션에 맡길 일"}
          talk={snap.talk}
          onSend={newMode ? sendNew : undefined}
          working={!newMode && working}
          stopping={!!tab?.stopping || (!!pending && pending.label.startsWith("멈추기"))}
          onStop={() => device()?.stop()}
        />
      </Card>
    </div>
  )
}
