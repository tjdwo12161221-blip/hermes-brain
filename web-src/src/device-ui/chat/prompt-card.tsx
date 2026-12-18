import { MessageCircleQuestionIcon, ShieldQuestionIcon } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Item, ItemActions, ItemContent, ItemDescription, ItemMedia, ItemTitle } from "@/components/ui/item"
import { device, type DevicePrompt } from "../bridge"
import { Suggestion, Suggestions } from "./suggestions"

// 세션이 묻는 것. 누르면 기기와 같은 길 (3 초 보내기 막대 → 전환 키 · 취소 단추로 되돌림).
//  perm = shadcn.io confirmation 꼴 (Item + 단추): 도구 · 까닭 · 할 일 + 거부 · 항상 허용 · 허용
//  ask  = 질문 Item + suggestion 칩 (선택지). 질문이 여럿이면 기기가 하나씩 (head 「· 1/2」), 여럿 고르기 = ☐ 칩 + 「다 골랐어」
//  next = suggestion 칩만 (세션 답 끝 「▸ 다음:」 후보), 글 칸 바로 위

function pick(p: DevicePrompt, i: number) {
  device()?.answer(p.sid, p.rid, i)
}

function Choices({ prompt, label }: { prompt: DevicePrompt; label: string }) {
  return (
    <Suggestions aria-label={label}>
      {prompt.options.map((o, i) => (
        <Suggestion key={i} text={o} onPick={() => pick(prompt, i)} data-option={i} />
      ))}
    </Suggestions>
  )
}

function Confirmation({ prompt }: { prompt: DevicePrompt }) {
  const n = prompt.options.length
  // 단추 차례 = 거부 → (항상 허용) → 허용 (confirmation 꼴: 끝이 기본 단추)
  const order = [n - 1, ...prompt.options.slice(1, -1).map((_, k) => k + 1), 0]
  return (
    <Item size="sm" variant="outline" className="border-warning/60 bg-warning/5" data-slot="prompt-card" data-kind="perm">
      <ItemMedia variant="icon">
        <ShieldQuestionIcon className="text-warning" aria-hidden="true" />
      </ItemMedia>
      <ItemContent className="min-w-0">
        <ItemTitle>{`${prompt.tool || "도구"} 허락 요청`}</ItemTitle>
        {prompt.why ? <ItemDescription>{prompt.why}</ItemDescription> : null}
      </ItemContent>
      {prompt.desc ? (
        <pre className="max-h-32 basis-full overflow-auto rounded-md bg-muted px-2.5 py-1.5 font-mono text-xs break-all whitespace-pre-wrap select-text">
          {prompt.desc}
        </pre>
      ) : null}
      <ItemActions className="basis-full flex-wrap justify-end">
        {order.map((i) => (
          <Button
            key={i}
            size="sm"
            variant={i === 0 ? "default" : "outline"}
            className="max-md:h-11 max-md:px-4"
            onClick={() => pick(prompt, i)}
            data-option={i}
          >
            {prompt.options[i]}
          </Button>
        ))}
      </ItemActions>
    </Item>
  )
}

function Question({ prompt }: { prompt: DevicePrompt }) {
  return (
    <Item size="sm" variant="outline" data-slot="prompt-card" data-kind="ask">
      <ItemMedia variant="icon">
        <MessageCircleQuestionIcon className="text-info" aria-hidden="true" />
      </ItemMedia>
      <ItemContent className="min-w-0">
        <ItemTitle>{prompt.head || "질문"}</ItemTitle>
        {prompt.desc ? <ItemDescription>{prompt.desc}</ItemDescription> : null}
      </ItemContent>
      <div className="basis-full min-w-0">
        <Choices prompt={prompt} label={prompt.head || "선택지"} />
      </div>
    </Item>
  )
}

export function PromptCard({ prompt }: { prompt: DevicePrompt }) {
  if (prompt.kind === "perm")
    return (
      <div className="shrink-0 px-3 pb-2">
        <Confirmation prompt={prompt} />
      </div>
    )
  if (prompt.kind === "ask")
    return (
      <div className="shrink-0 px-3 pb-2">
        <Question prompt={prompt} />
      </div>
    )
  return (
    <div className="shrink-0 px-3 pb-2" data-slot="prompt-card" data-kind={prompt.kind || "next"}>
      <Choices prompt={prompt} label="다음 후보" />
    </div>
  )
}
