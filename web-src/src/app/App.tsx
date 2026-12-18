import { useEffect, useState } from "react"
import { TriangleAlertIcon } from "lucide-react"
import { CSPProvider } from "@base-ui/react/csp-provider"
import { Alert, AlertTitle } from "@/components/ui/alert"
import { whenLocked } from "./api"
import { BrainProvider, useBrain } from "./brain"
import { Header, Hero } from "./Hero"
import { Accounts } from "./Accounts"
import { Sessions } from "./Sessions"
import { More } from "./More"

// 뇌 CSP = 'self' 만 → Base UI 가 <style> 을 넣지 않게 (같은 규칙은 app.css 에)
export function App() {
  const [lockMsg, setLockMsg] = useState<string | null>(null)
  useEffect(() => whenLocked(setLockMsg), [])
  return (
    <CSPProvider disableStyleElements>
      {lockMsg !== null ? (
        // 401: 화면 전체를 안내 한 줄로 (읽기 · QR 은 같이 내려감)
        <p id="lock" className="mx-5 mt-[30vh] text-center text-muted-foreground">
          {lockMsg}
        </p>
      ) : (
        <BrainProvider>
          <main className="mx-auto flex max-w-6xl flex-col gap-6 px-4 pt-6 pb-16 sm:px-6 sm:pt-10">
            <Header />
            <Hero />
            <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-2">
              <Accounts />
              <Sessions />
            </div>
            <More />
          </main>
          <Flash />
        </BrainProvider>
      )}
    </CSPProvider>
  )
}

/** 오류 글 (5 초) · 뇌 연결 끊김 */
function Flash() {
  const { msg } = useBrain()
  return (
    <div className="pointer-events-none fixed inset-x-3 bottom-3 z-[60] mx-auto max-w-md" aria-live="polite">
      {msg && (
        <Alert id="err" variant="destructive" className="shadow-lg">
          <TriangleAlertIcon />
          <AlertTitle className="font-normal">{msg}</AlertTitle>
        </Alert>
      )}
    </div>
  )
}
