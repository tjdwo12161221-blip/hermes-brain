import type { KeyboardEvent } from "react"

// 기기 키 (화살표 · Enter · Esc · Tab · H · L) 는 window 에서 받음. 바깥 화면 부품이 스스로 쓰는 키만 여기서 멈춤:
// 글 칸 = 모든 키 · 세션 탭 = 화살표 · Home · End · Enter · 띄어쓰기 · 단추 = Enter · 띄어쓰기. 나머지는 기기로 감 (예전 바깥 페이지와 같음).
const TAB_KEYS = new Set(["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End", "Enter", " "])
const BUTTON_KEYS = new Set(["Enter", " "])

export function guardKeys(e: KeyboardEvent) {
  const t = e.target as HTMLElement
  if (t.closest("textarea, input")) e.stopPropagation()
  else if (t.closest('[role="tab"]') && TAB_KEYS.has(e.key)) e.stopPropagation()
  else if (t.closest("button") && BUTTON_KEYS.has(e.key)) e.stopPropagation()
}
