import { useEffect, useRef, useState } from "react"
import { Card } from "@/components/ui/card"
import { Separator } from "@/components/ui/separator"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { currentTab, device, useDevice } from "./bridge"
import { MessageList } from "./chat/message-list"
import { PendingBar } from "./chat/pending-bar"
import { PromptCard } from "./chat/prompt-card"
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
  const state = tab ? [STATE[tab.state] ?? "", tab.state === "working" ? tab.note : ""].filter(Boolean).join(" · ") : ""
  return (
    <div onKeyDown={guardKeys} onKeyUp={guardKeys}>
      <Card className="h-[min(640px,78vh)] min-h-[440px] gap-0 py-0 max-[900px]:h-auto max-[900px]:min-h-0" data-slot="session-panel">
        <div className="flex flex-col gap-2.5 px-3 pt-3 pb-2.5">
          <div className="flex min-w-0 items-baseline gap-2 px-1">
            <h2 className="truncate text-base font-semibold" data-slot="panel-title">
              {title}
            </h2>
            {state ? <span className="shrink-0 truncate text-xs text-muted-foreground">{state}</span> : null}
          </div>
          <SessionTabs snap={snap} isNew={newMode} onNew={setIsNew} />
        </div>
        <Separator />
        <div className="flex min-h-0 flex-1 flex-col max-[900px]:max-h-[56vh] max-[900px]:min-h-[300px]">
          <MessageList
            sid={tab ? snap.current : ""}
            emptyText={newMode ? note || "할 일을 적으면 PC 에 새 세션이 열려요." : undefined}
            hideNext={!!prompt && !!tab && prompt.kind !== "perm" && prompt.kind !== "ask"}
            turns={turns}
            working={tab?.state === "working"}
            stalled={tab?.state === "stalled" ? tab.note || "멈춤" : null}
            loading={loading}
            more={more}
            onMore={loadMore}
            view={snap.view}
          />
        </div>
        {prompt && tab ? <PromptCard prompt={prompt} /> : null}
        {snap.pending && tab ? <PendingBar pending={snap.pending} /> : null}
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
          placeholder={tab ? `${tab.title} 에 할 말` : "새 세션에 맡길 일"}
          talk={snap.talk}
          onSend={newMode ? sendNew : undefined}
        />
      </Card>
    </div>
  )
}
