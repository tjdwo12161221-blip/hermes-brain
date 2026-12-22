import { StrictMode, type ReactNode } from "react"
import { createRoot } from "react-dom/client"
import { CSPProvider } from "@base-ui/react/csp-provider"
import "@/index.css"
import "./device-ui.css"
import { followSystemTheme } from "@/lib/theme"
import { DeviceHeader } from "./header"
import { CHAT } from "./mode"
import { KeyGuide } from "./key-guide"
import { SidePanel } from "./side-panel"

// 가상 기기 바깥 화면: device.html 의 자리 셋 (머리 #hd-head · 옆 칸 #hd-side · 키 안내 #hd-keys) 을 채움.
// 기기 화면 (#p2-devbox) 은 device.js 가 그리고, 둘 사이는 window.HermesDevice 다리 (./bridge).
// CSP = 'self' 만: Base UI 의 <style> 주입은 끄고 (CSPProvider) 같은 규칙은 device-ui.css 에.

followSystemTheme()

function mount(id: string, node: ReactNode) {
  const el = document.getElementById(id)
  if (!el) return
  createRoot(el).render(
    <StrictMode>
      <CSPProvider disableStyleElements>{node}</CSPProvider>
    </StrictMode>,
  )
}

mount("hd-head", <DeviceHeader />)
if (CHAT) {
  document.body.classList.add("chat")
  mount("hd-side", <SidePanel />)
  mount("hd-keys", <KeyGuide />)
}
