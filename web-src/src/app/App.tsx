import { useEffect, useState } from "react"
import { TriangleAlertIcon } from "lucide-react"
import { CSPProvider } from "@base-ui/react/csp-provider"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { CLI, DOWN, LOCKED, whenLocked } from "./api"
import { Cmd } from "./bits"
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
        // 401: 화면 전체를 안내로 (읽기 · QR 은 같이 내려감)
        <Lock />
      ) : (
        <BrainProvider>
          <main className="mx-auto flex max-w-6xl flex-col gap-6 px-4 pt-6 pb-16 sm:px-6 sm:pt-10">
            <Header />
            <Down />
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

/** 로그인 안 됨: 이 PC 면 명령 한 줄, 폰이면 폰 QR */
function Lock() {
  const pc = /^(127\.0\.0\.1|localhost)$/.test(location.hostname)
  return (
    <div id="lock" className="mx-auto mt-[24vh] flex max-w-sm flex-col items-center gap-3 px-5 text-center break-keep">
      <h1 className="text-lg font-semibold">{LOCKED}</h1>
      {pc ? (
        <>
          <p className="text-muted-foreground">PowerShell 을 열고 아래 한 줄을 붙여 넣어 주세요</p>
          <Cmd text={CLI + " open"} />
        </>
      ) : (
        <p className="text-muted-foreground">PC 웹앱에서 「폰에서 열기」 를 누르고 QR 을 찍어 주세요</p>
      )}
    </div>
  )
}

/** 뇌와 끊긴 동안: 무엇을 보면 되는지 (다시 붙으면 저절로 사라짐) */
function Down() {
  const { down } = useBrain()
  if (!down) return null
  return (
    <Alert id="down" variant="destructive">
      <TriangleAlertIcon />
      <AlertTitle>{DOWN}</AlertTitle>
      <AlertDescription className="break-keep">
        <p>PC 가 켜져 있는지 봐 주세요. 다시 붙으면 이 화면도 저절로 돌아와요. PC 가 켜져 있는데도 이러면 PC 의 PowerShell 에 아래 한 줄을 붙여 넣으세요.</p>
        <Cmd text={CLI + " open"} className="mt-2 text-foreground" />
      </AlertDescription>
    </Alert>
  )
}

/** 오류 글 (5 초) */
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
