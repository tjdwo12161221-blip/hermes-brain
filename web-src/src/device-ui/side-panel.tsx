import { Card } from "@/components/ui/card"
import { Separator } from "@/components/ui/separator"
import { currentTab, useDevice } from "./bridge"
import { MessageList } from "./chat/message-list"
import { PendingBar } from "./chat/pending-bar"
import { PromptCard } from "./chat/prompt-card"
import { PromptInput } from "./chat/prompt-input"
import { useSessionFeed } from "./feed"
import { guardKeys } from "./keys"
import { SessionTabs } from "./session-tabs"

const STATE: Record<string, string> = { working: "일하는 중", question: "답 기다림", stalled: "멈춤", done: "준비됨" }

export function SidePanel() {
  const snap = useDevice()
  const tab = currentTab(snap)
  const { turns, loading, more, loadMore } = useSessionFeed(tab)
  const prompt = snap.prompt && snap.prompt.sid === snap.current ? snap.prompt : null
  const title = tab ? tab.title : "PC 세션 없음"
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
          <SessionTabs snap={snap} />
        </div>
        <Separator />
        <div className="flex min-h-0 flex-1 flex-col max-[900px]:max-h-[56vh] max-[900px]:min-h-[300px]">
          <MessageList
            sid={snap.current}
            turns={turns}
            working={tab?.state === "working"}
            stalled={tab?.state === "stalled" ? tab.note || "멈춤" : null}
            loading={loading}
            more={more}
            onMore={loadMore}
            view={snap.view}
          />
        </div>
        {prompt ? <PromptCard prompt={prompt} /> : null}
        {snap.pending ? <PendingBar pending={snap.pending} /> : null}
        <PromptInput placeholder={tab ? `${tab.title} 에 할 말` : "PC 세션이 열리면 여기서 말해요"} talk={snap.talk} disabled={!tab} />
      </Card>
    </div>
  )
}
