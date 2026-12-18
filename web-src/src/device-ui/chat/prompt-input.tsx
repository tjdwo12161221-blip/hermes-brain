import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react"
import { ArrowUpIcon } from "lucide-react"
import { InputGroup, InputGroupAddon, InputGroupButton, InputGroupTextarea } from "@/components/ui/input-group"
import { device } from "../bridge"

// 글 입력칸 + 보내기 (3b 에서 shadcn.io AI prompt-input 으로 바꿀 자리).
// Enter = 보내기 · Shift+Enter = 줄 바꿈 · Esc = 칸 나가기. 기기 L1 · 키보드 L = 이 칸으로 (talk).
// 보내기 = 기기와 같은 길 (세션 칸 = /api/tell, 새 세션 칸 = /api/new). 못 보내면 글을 남겨 둠.

export function PromptInput({ placeholder, talk }: { placeholder: string; talk: number }) {
  const [text, setText] = useState("")
  const ta = useRef<HTMLTextAreaElement>(null)
  const seen = useRef(talk)

  useEffect(() => {
    if (talk === seen.current) return
    seen.current = talk
    // 키 L 을 누른 그 글자가 칸에 들어가지 않게 다음 차례에
    const t = window.setTimeout(() => {
      ta.current?.focus({ preventScroll: true })
      ta.current?.scrollIntoView({ block: "nearest" })
    }, 0)
    return () => window.clearTimeout(t)
  }, [talk])

  useEffect(() => {
    const vv = window.visualViewport
    if (!vv) return
    const on = () => {
      if (document.activeElement === ta.current) ta.current?.scrollIntoView({ block: "nearest" })
    }
    vv.addEventListener("resize", on)
    return () => vv.removeEventListener("resize", on)
  }, [])

  const send = () => {
    const r = device()?.send(text)
    if (r?.ok) setText("")
  }
  const onSubmit = (e: FormEvent) => {
    e.preventDefault()
    send()
  }
  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.nativeEvent.isComposing || e.keyCode === 229) return
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault()
      send()
    } else if (e.key === "Escape") {
      e.preventDefault()
      e.currentTarget.blur()
    }
  }

  return (
    <form onSubmit={onSubmit} className="shrink-0 px-3 pb-3" data-slot="prompt-input">
      <InputGroup className="rounded-2xl bg-background">
        <InputGroupTextarea
          ref={ta}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={onKeyDown}
          placeholder={placeholder}
          aria-label={placeholder}
          maxLength={2000}
          rows={1}
          className="max-h-40 min-h-11 px-3.5 py-2.5 text-base select-text"
        />
        <InputGroupAddon align="inline-end" className="self-end pb-1.5">
          <InputGroupButton
            type="submit"
            variant="default"
            size="icon-sm"
            className="size-11 rounded-full md:size-8"
            aria-label="보내기"
            disabled={!text.trim()}
          >
            <ArrowUpIcon className="size-4" strokeWidth={2.5} />
          </InputGroupButton>
        </InputGroupAddon>
      </InputGroup>
    </form>
  )
}
