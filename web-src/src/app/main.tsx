import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import "@/index.css"
import { followSystemTheme } from "@/lib/theme"
import { Button } from "@/components/ui/button"

// 준비 단계 자리표시 (갈래 2 가 컨트롤 앱으로 바꿈)
followSystemTheme()
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <main className="mx-auto max-w-xl p-6">
      <h1 className="text-2xl font-bold">Hermes</h1>
      <Button className="mt-4">준비 중</Button>
    </main>
  </StrictMode>,
)
