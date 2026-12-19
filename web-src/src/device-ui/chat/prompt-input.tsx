import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react"
import { ArrowUpIcon, SquareIcon } from "lucide-react"
import { Spinner } from "@/components/ui/spinner"
import { InputGroup, InputGroupAddon, InputGroupButton, InputGroupText, InputGroupTextarea } from "@/components/ui/input-group"
import { device } from "../bridge"

// 글 입력칸 + 보내기 = shadcn.io prompt-input 꼴 (InputGroup · Textarea · 아래 줄에 둥근 보내기 단추).
// Enter = 보내기 · Shift+Enter = 줄 바꿈 · Esc = 칸 나가기. 기기 L1 · 키보드 L 짧게 = 이 칸으로 (talk).
// 보내기 = 기기와 같은 길 (/api/tell, 3 초 되돌리기). 못 보내면 글을 남겨 둠. 세션이 없으면 칸을 막음.
// onSend 가 있으면 그쪽으로 (새 세션 = /api/new).
// 1.4.16: 세션이 일하는 중이고 칸이 비었으면 보내기 단추 = 「멈추기」 (onStop, 기기 길게 누르기와 같은 길). 멈추는 중이면 도는 표시.
// 1.4.18: 폰 (좁은 화면) 은 단추를 글 줄 오른쪽에 (키보드가 올라와도 글과 단추가 같이 보이게). 일하는 중에 글을 쓰면 멈추기 · 보내기 둘 다.
//         터치 화면 (폴드 펼침 등) 은 Enter 안내 숨김.

function useNarrow() {
  const q = "(max-width: 767px)"
  const [n, setN] = useState(() => matchMedia(q).matches)
  useEffect(() => {
    const m = matchMedia(q)
    const on = () => setN(m.matches)
    m.addEventListener("change", on)
    return () => m.removeEventListener("change", on)
  }, [])
  return n
}

export function PromptInput({
  placeholder,
  talk,
  disabled,
  onSend,
  working,
  stopping,
  onStop,
}: {
  placeholder: string
  talk: number
  disabled?: boolean
  onSend?: (text: string) => Promise<boolean>
  working?: boolean
  stopping?: boolean
  onStop?: () => void
}) {
  const [text, setText] = useState("")
  const [busy, setBusy] = useState(false)
  const ta = useRef<HTMLTextAreaElement>(null)
  const seen = useRef(talk)
  const narrow = useNarrow()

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
    if (onSend) {
      if (busy || !text.trim()) return
      setBusy(true)
      onSend(text)
        .then((ok) => {
          if (ok) setText("")
        })
        .finally(() => setBusy(false))
      return
    }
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
          disabled={disabled}
          className={(narrow ? "max-h-32 min-h-11 py-2.5 ps-3 pe-1 " : "max-h-40 min-h-11 p-3 ") + "text-base select-text"}
        />
        <InputGroupAddon align={narrow ? "inline-end" : "block-end"} className={narrow ? "gap-1.5 self-end pb-1.5" : undefined}>
          <InputGroupText className="text-xs font-normal max-md:hidden pointer-coarse:hidden">Enter 보내기 · Shift+Enter 줄 바꿈</InputGroupText>
          {working && onStop ? (
            <InputGroupButton
              type="button"
              variant={text.trim() ? "outline" : "default"}
              size="icon-sm"
              pill
              className={(text.trim() ? "" : "ms-auto ") + "max-md:size-10"}
              aria-label={stopping ? "멈추는 중" : "멈추기"}
              title={stopping ? "멈추는 중" : "멈추기"}
              disabled={disabled || stopping}
              onClick={onStop}
              data-slot="stop"
            >
              {stopping ? <Spinner aria-hidden="true" role="presentation" /> : <SquareIcon aria-hidden="true" className="fill-current" />}
            </InputGroupButton>
          ) : null}
          {!(working && onStop) || text.trim() ? (
            <InputGroupButton
              type="submit"
              variant="default"
              size="icon-sm"
              pill
              className="ms-auto max-md:size-10"
              aria-label="보내기"
              disabled={disabled || busy || !text.trim()}
            >
              <ArrowUpIcon aria-hidden="true" strokeWidth={2.5} />
            </InputGroupButton>
          ) : null}
        </InputGroupAddon>
      </InputGroup>
    </form>
  )
}
