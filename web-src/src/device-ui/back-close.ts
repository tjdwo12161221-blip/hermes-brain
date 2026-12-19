import { useEffect, useRef } from "react"

// 창 (뷰어 · 대화 상자) 이 열린 동안 브라우저 기록에 한 칸을 넣어, 폰 뒤로 가기 = 창 닫기 (앱 화면을 떠나지 않게).
// 단추로 닫으면 넣은 칸을 되돌림.
export function useBackClose(open: boolean, onClose: () => void) {
  const close = useRef(onClose)
  close.current = onClose
  useEffect(() => {
    if (!open) return
    const mark = { hermesBack: Date.now() }
    history.pushState(mark, "")
    let popped = false
    const onPop = () => {
      popped = true
      close.current()
    }
    addEventListener("popstate", onPop)
    return () => {
      removeEventListener("popstate", onPop)
      if (!popped && history.state && history.state.hermesBack === mark.hermesBack) history.back()
    }
  }, [open])
}
