import { ListChecksIcon, MessageCircleQuestionIcon, PencilIcon, ShieldQuestionIcon } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Item, ItemActions, ItemContent, ItemDescription, ItemMedia, ItemTitle } from "@/components/ui/item"
import { device, type DevicePrompt } from "../bridge"
import { Suggestion, Suggestions } from "./suggestions"

// 세션이 묻는 것. 누르면 기기와 같은 길 (3 초 보내기 막대 → 아래 키 · 취소 단추로 되돌림).
//  perm = shadcn.io confirmation 꼴 (Item + 단추): 도구 · 까닭 · 할 일 + 거부 · 항상 허용 · 허용
//  ask  = 질문 Item + 보기 세로 목록 (이름 + 설명, 1.4.16: 칩 줄은 폰에서 잘려서). 질문이 여럿이면 기기가 하나씩 (head 「· 1/2」),
//         여럿 고르기 = ☐ 보기 + 맨 아래 꽉 찬 「다 골랐어」 · 다 답하면 (1.6.15) 고른 답 확인 = 줄마다 고치기 + 꽉 찬 「보내기」
//  next = suggestion 칩만 (세션 답 끝 「▸ 다음:」 후보), 글 칸 바로 위 자리 (NextChoices)

const toDevice = () => document.getElementById("p2-devbox")?.scrollIntoView({ behavior: "smooth", block: "center" })

function pick(p: DevicePrompt, i: number) {
  device()?.answer(p.sid, p.rid, i)
}

function AskOptions({ prompt }: { prompt: DevicePrompt }) {
  // 1.4.18: 보기만 따로 스크롤, 「다 골랐어」 는 그 아래 고정 (길어도 첫 화면에 보이게). 고른 보기 (☑) = 테두리 · 바탕 진하게.
  const done = prompt.options.findIndex((_, i) => (prompt.acts?.[i] ?? "") === "multiDone")
  const none = !prompt.options.some((o) => o.startsWith("☑")) // 하나도 안 고름 → 못 누르고 까닭을 씀
  return (
    <div className="flex flex-col gap-1.5" data-slot="ask-options">
      <div className="flex max-h-[30dvh] flex-col gap-1.5 overflow-y-auto overscroll-contain" role="group" aria-label={prompt.head || "선택지"}>
        {prompt.options.map((o, i) => {
          if (i === done) return null
          const d = prompt.descs?.[i] ?? ""
          const on = o.startsWith("☑")
          return (
            <Button
              key={i}
              variant="outline"
              className={
                "h-auto min-h-11 w-full shrink-0 flex-col items-start gap-0.5 px-3 py-2 text-start whitespace-normal md:min-h-9" +
                (on ? " border-primary bg-primary/5 ring-1 ring-primary hover:bg-primary/10" : "")
              }
              onClick={() => pick(prompt, i)}
              aria-pressed={o.startsWith("☐") || on ? on : undefined}
              data-option={i}
            >
              <span className="font-medium">{o}</span>
              {d ? <span className="text-xs leading-snug font-normal text-muted-foreground">{d}</span> : null}
            </Button>
          )
        })}
      </div>
      {done >= 0 ? (
        <Button className="h-11 w-full shrink-0 md:h-9" onClick={() => pick(prompt, done)} disabled={none} data-option={done}>
          {none ? "하나 이상 골라 주세요" : prompt.options[done]}
        </Button>
      ) : null}
    </div>
  )
}

function Choices({ prompt, label }: { prompt: DevicePrompt; label: string }) {
  // 1.4.19: 폰에선 옆으로 넘기지 않고 줄바꿈 (세 번째 후보가 잘려 안 보이던 것)
  return (
    <Suggestions aria-label={label} className="max-md:flex-wrap max-md:gap-1.5 max-md:overflow-visible">
      {prompt.options.map((o, i) => (
        <Suggestion key={i} text={o} onPick={() => pick(prompt, i)} data-option={i} className="max-md:h-11 max-md:min-w-11 max-md:px-3.5" />
      ))}
    </Suggestions>
  )
}

function Confirmation({ prompt }: { prompt: DevicePrompt }) {
  const n = prompt.options.length
  // 단추 차례 = 거부 → (항상 허용) → 허용 (confirmation 꼴: 끝이 기본 단추)
  // 위험한 명령 = 거부만 (허용은 기기에서 1.5 초 길게, 뇌도 옆 칸 허용을 막음)
  const order = prompt.danger ? [n - 1] : [n - 1, ...prompt.options.slice(1, -1).map((_, k) => k + 1), 0]
  return (
    <Item size="sm" variant="outline" className="border-warning/60 bg-warning/5" data-slot="prompt-card" data-kind="perm">
      <ItemMedia variant="icon">
        <ShieldQuestionIcon className="text-warning" aria-hidden="true" />
      </ItemMedia>
      <ItemContent className="min-w-0">
        <ItemTitle>{`${prompt.tool || "도구"} 허락 요청`}</ItemTitle>
        {prompt.why ? <ItemDescription className="line-clamp-none">{prompt.why}</ItemDescription> : null}
      </ItemContent>
      {prompt.desc ? (
        <pre className="max-h-32 basis-full overflow-auto rounded-md bg-muted px-2.5 py-1.5 font-mono text-xs break-all whitespace-pre-wrap select-text">
          {prompt.desc}
        </pre>
      ) : null}
      {prompt.what?.length ? (
        <div className="basis-full overflow-hidden rounded-md border px-2.5 py-1.5 font-mono text-xs" data-slot="prompt-what">
          <div className="font-semibold text-muted-foreground">{prompt.what[0]}</div>
          {prompt.what.slice(1).map((x, i) => (
            <div
              key={i}
              className={"truncate " + (x.startsWith("−") ? "text-destructive" : x.startsWith("+") ? "text-success" : "text-muted-foreground")}
            >
              {x}
            </div>
          ))}
        </div>
      ) : null}
      {prompt.danger ? (
        <p className="basis-full text-sm font-medium text-destructive" data-slot="prompt-danger">
          위험한 명령이에요 · 기기 화면에서 「허용」을 고르고 가운데를 1.5초 눌러야 허락돼요
        </p>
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
        {prompt.danger ? (
          <Button size="sm" className="max-md:h-11 max-md:px-4" onClick={toDevice}>
            기기로 가기
          </Button>
        ) : null}
      </ItemActions>
    </Item>
  )
}

/** 질문 여럿에 다 답한 뒤: 고른 답을 한 번에 보고 보냄 (줄 = 그 질문으로 돌아가 고치기) */
function Review({ prompt }: { prompt: DevicePrompt }) {
  const send = prompt.acts.indexOf("sendAll")
  return (
    <Item size="sm" variant="outline" data-slot="prompt-card" data-kind="ask" data-review="1">
      <ItemMedia variant="icon">
        <ListChecksIcon className="text-info" aria-hidden="true" />
      </ItemMedia>
      <ItemContent className="min-w-0">
        <ItemTitle>고른 답 · {send}개</ItemTitle>
        <ItemDescription>아직 안 보냈어요 · 줄을 누르면 고쳐요</ItemDescription>
      </ItemContent>
      <div className="flex max-h-[30dvh] min-w-0 basis-full flex-col gap-1.5 overflow-y-auto overscroll-contain" role="group" aria-label="고른 답">
        {prompt.options.slice(0, send).map((o, i) => (
          <Button
            key={"r" + i}
            variant="outline"
            className="h-auto min-h-11 w-full shrink-0 justify-between gap-2 px-3 py-2 text-start whitespace-normal md:min-h-9"
            onClick={() => pick(prompt, i)}
            aria-label={`${o} 고치기`}
            data-option={i}
          >
            <span className="min-w-0 font-medium">{o}</span>
            <PencilIcon className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
          </Button>
        ))}
      </div>
      <Button className="h-11 w-full shrink-0 md:h-9" onClick={() => pick(prompt, send)} data-option={send}>
        보내기
      </Button>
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
        <ItemTitle className="line-clamp-none">{prompt.head || "질문"}</ItemTitle>
        {prompt.desc ? <ItemDescription className="line-clamp-none text-[15px] text-foreground">{prompt.desc}</ItemDescription> : null}
        {prompt.why ? (
          <ItemDescription className="line-clamp-none font-medium text-destructive" data-slot="prompt-why">
            {prompt.why}
          </ItemDescription>
        ) : null}
      </ItemContent>
      <div className="basis-full min-w-0">
        <AskOptions prompt={prompt} />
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
        {prompt.review ? <Review prompt={prompt} /> : <Question prompt={prompt} />}
      </div>
    )
  return <NextChoices prompt={prompt} />
}

/** 「▸ 다음」 후보 칩 줄 (글 칸 위 자리에 그대로 넣음) */
export function NextChoices({ prompt }: { prompt: DevicePrompt }) {
  return (
    <div className="w-full min-w-0" data-slot="prompt-card" data-kind={prompt.kind || "next"}>
      <Choices prompt={prompt} label="다음 후보" />
    </div>
  )
}
