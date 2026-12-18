import { ShieldQuestionIcon } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { device, type DevicePrompt } from "../bridge"

// 세션이 묻는 것 (3b 에서 shadcn.io AI confirmation · suggestion 으로 바꿀 자리).
// 허락 (perm) = 도구 · 할 일 · 까닭 + 허용 · 항상 허용 · 거부 / 그 밖 (선택지) = 머리 + 고르기.
// 누르면 기기와 같은 길 (3 초 보내기 막대 → 전환 키 · 취소 단추로 되돌림).

export function PromptCard({ prompt }: { prompt: DevicePrompt }) {
  const pick = (i: number) => device()?.answer(prompt.sid, prompt.rid, i)
  const perm = prompt.kind === "perm"
  return (
    <Card size="sm" className="mx-3 mb-2 shrink-0 ring-[#ff9f0a]/50" data-slot="prompt-card" data-kind={prompt.kind}>
      <CardHeader>
        <CardTitle className="flex items-center gap-1.5">
          {perm ? <ShieldQuestionIcon className="size-4 text-[#ff9f0a]" aria-hidden /> : null}
          {perm ? `${prompt.tool || "도구"} 허락 요청` : prompt.head || "질문"}
        </CardTitle>
        {perm && prompt.why ? <CardDescription>{prompt.why}</CardDescription> : null}
      </CardHeader>
      <CardContent className="flex flex-col gap-2.5">
        {perm && prompt.desc ? (
          <pre className="max-h-32 overflow-auto rounded-md bg-muted px-2.5 py-1.5 font-mono text-xs break-all whitespace-pre-wrap select-text">
            {prompt.desc}
          </pre>
        ) : null}
        <div className="flex flex-wrap gap-2">
          {prompt.options.map((o, i) => {
            const deny = perm && i === prompt.options.length - 1
            return (
              <Button
                key={i}
                variant={perm ? (i === 0 ? "default" : deny ? "destructive" : "outline") : "outline"}
                className="h-11 min-w-11 px-4 md:h-9"
                onClick={() => pick(i)}
                data-option={i}
              >
                {o}
              </Button>
            )
          })}
        </div>
      </CardContent>
    </Card>
  )
}
