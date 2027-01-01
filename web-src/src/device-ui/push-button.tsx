import { useEffect, useState } from "react"
import { BellIcon, BellRingIcon } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Popover, PopoverContent, PopoverDescription, PopoverTitle, PopoverTrigger } from "@/components/ui/popover"
import { Spinner } from "@/components/ui/spinner"

// 폰 알림 (1.4.12): 뇌 웹 푸시 (hermes/webpush.py) 를 이 화면에서 켜고 끔. 서비스 워커 = /sw.js. 뇌 주소 = /api/push*
// 아이폰은 사파리 탭에선 안 되고 「공유 → 홈 화면에 추가」 한 앱에서만 됨 (iOS 16.4 이상).

type St = "load" | "no" | "home" | "off" | "on" | "denied"
const H = { "X-Hermes-Web": "1", "Content-Type": "application/json" }

const isIos = () => /iP(hone|ad|od)/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1)
const PHONE = /Android|iP(hone|ad|od)/.test(navigator.userAgent)
const TEXT: Record<St, string> = {
  load: "확인 중…",
  no: "이 브라우저는 알림을 못 받아요. 크롬에서 이 주소를 열어 주세요.",
  home: "아이폰은 사파리 탭에선 안 돼요. 공유 → 「홈 화면에 추가」 → 홈 화면의 Collo 아이콘으로 열고 여기서 켜세요 (iOS 16.4 이상). 앱이 잠겨 있으면 아래 숫자를 받아 넣으세요.",
  off: "AI 가 물어보거나 멈췄을 때, 직접 켠 세션이 끝날 때 알려 줘요. 기기 설정 「알림 소리」 를 따라요.",
  on: "켜짐. AI 가 물어보거나 멈췄을 때, 직접 켠 세션이 끝날 때 알려 줘요 (같은 세션의 끝은 10 분에 한 번).",
  denied: isIos()
    ? "알림을 막아 두었어요. 폰 설정 → 알림 → Collo 에서 허용해 주세요."
    : PHONE
      ? "알림을 막아 두었어요. 크롬 주소창 왼쪽 아이콘 → 권한 → 알림을 허용해 주세요."
      : "알림을 막아 두었어요. 브라우저 주소창 왼쪽 아이콘 → 알림을 허용해 주세요.",
}

function keyBytes(k: string) {
  const s = atob((k + "=".repeat((4 - (k.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/"))
  return Uint8Array.from(s, (c) => c.charCodeAt(0))
}
// 켤 때 쓴 키와 뇌의 지금 키가 같은가 (자료 폴더를 새로 만들면 달라짐 = 켜져 있어 보여도 안 옴)
function sameKey(sub: PushSubscription, key: string) {
  const old = sub.options?.applicationServerKey
  if (!old) return true
  const a = new Uint8Array(old), b = keyBytes(key)
  return a.length === b.length && a.every((x, i) => x === b[i])
}
const isHomeApp = () =>
  matchMedia("(display-mode: standalone)").matches || (navigator as Navigator & { standalone?: boolean }).standalone === true
const canPush = () => "serviceWorker" in navigator && "PushManager" in window && "Notification" in window

async function call(what: string, body?: object) {
  const r = await fetch("/api/push" + what, body ? { method: "POST", headers: H, body: JSON.stringify(body) } : { headers: H, cache: "no-store" })
  const d = await r.json().catch(() => ({}))
  if (!r.ok || d.ok === false) throw new Error(d.error || "PC 답 " + r.status)
  return d
}
const errText = (e: unknown) => (e instanceof Error ? e.message : String(e))
// 안 될 때 원인 보기 (아이폰 시험용): 보안 연결 · 홈 화면 앱 · 서비스 워커 · 푸시
const diag = () =>
  [
    ["보안 연결", window.isSecureContext],
    ["홈 화면 앱", isHomeApp()],
    ["워커", "serviceWorker" in navigator],
    ["푸시", "PushManager" in window],
  ]
    .map(([k, v]) => k + " " + (v ? "○" : "✕"))
    .join(" · ")

export function PushButton() {
  const [st, setSt] = useState<St>("load")
  const [msg, setMsg] = useState("")
  const [busy, setBusy] = useState(false)
  const [pin, setPin] = useState("")

  useEffect(() => {
    if (isIos() && !isHomeApp()) return setSt("home")   // 아이폰 사파리 탭 = 푸시 안 됨 → 홈 화면 앱 안내 · 로그인 숫자
    if (!canPush()) return setSt("no")
    navigator.serviceWorker
      .register("/sw.js")
      .then(async (reg) => {
        if (Notification.permission === "denied") return setSt("denied")
        const sub = await reg.pushManager.getSubscription()
        setSt(sub ? "on" : "off")
        if (!sub) return
        try {
          const { key } = await call("")
          if (key && !sameKey(sub, key)) {
            await sub.unsubscribe()
            setSt("off")
            return setMsg("PC 쪽 알림 키가 바뀌어서 꺼졌어요. 다시 켜 주세요.")
          }
          await call("/sub", { sub: sub.toJSON(), phone: PHONE })   // 뇌에서 지워졌어도 다시 이어짐
        } catch {
          /* 뇌가 꺼짐 · 잠김 = 다음에 열 때 */
        }
      })
      .catch(() => setSt("no"))
  }, [])

  async function run(f: () => Promise<void>) {
    setBusy(true)
    setMsg("")
    try {
      await f()
    } catch (e) {
      setMsg(errText(e))
    } finally {
      setBusy(false)
    }
  }

  const enable = () =>
    run(async () => {
      const perm = await Notification.requestPermission() // 누른 그 자리에서 먼저 (아이폰은 이래야 물어봄)
      if (perm !== "granted") return setSt(perm === "denied" ? "denied" : "off")
      const reg = await navigator.serviceWorker.ready
      const { key } = await call("")
      if (!key) throw new Error("PC 판이 낮아 폰 알림이 없어요")
      const sub =
        (await reg.pushManager.getSubscription()) ||
        (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(key) }))
      await call("/sub", { sub: sub.toJSON(), phone: PHONE })
      setSt("on")
      setMsg("켰어요. 「시험 알림」 으로 확인해 보세요.")
    })

  const test = () =>
    run(async () => {
      const d = await call("/test", {})
      const sent = (d.sent || []) as { host: string; code: number }[]
      const ok = sent.filter((s) => s.code >= 200 && s.code < 300).length
      setMsg(ok ? "보냈어요 (" + ok + " 대). 몇 초 안에 알림이 와야 해요." : "푸시 서버가 안 받았어요: " + sent.map((s) => s.code).join(", "))
    })

  const getPin = () =>
    run(async () => {
      const d = await call("/pin", {})
      setPin(String(d.pin || ""))
    })

  const disable = () =>
    run(async () => {
      const sub = await (await navigator.serviceWorker.ready).pushManager.getSubscription()
      if (sub) {
        await call("/off", { endpoint: sub.endpoint })
        await sub.unsubscribe()
      }
      setSt("off")
      setMsg("껐어요.")
    })

  return (
    <Popover>
      <PopoverTrigger render={<Button variant="outline" className="h-11 gap-1.5 px-3 text-sm" />}>
        {st === "on" ? <BellRingIcon /> : <BellIcon />}
        알림
      </PopoverTrigger>
      <PopoverContent align="end" className="w-[min(20rem,calc(100vw-2rem))] p-3">
        <div className="flex flex-col gap-2">
          <PopoverTitle>폰 알림</PopoverTitle>
          <PopoverDescription className="text-xs">{TEXT[st]}</PopoverDescription>
          {msg && <p className="text-xs" role="status">{msg}</p>}
          {st === "no" && (
            <details className="text-[0.7rem] text-muted-foreground">
              <summary className="cursor-pointer">안 되는 까닭 보기</summary>
              {diag()}
            </details>
          )}
          {pin && (
            <div className="rounded-md bg-muted px-3 py-2 text-center">
              <p className="font-mono text-2xl font-semibold tracking-widest">{pin.slice(0, 4) + " " + pin.slice(4)}</p>
              <p className="text-xs text-muted-foreground">3 분 안에 홈 화면 Collo 앱 잠금 화면에 넣기 · 한 번만</p>
            </div>
          )}
          <div className="flex flex-wrap gap-2">
            {st === "home" && (
              <Button className="h-11" onClick={getPin} disabled={busy}>
                {busy && <Spinner />}
                {pin ? "숫자 새로 받기" : "앱 로그인 숫자 받기"}
              </Button>
            )}
            {st === "off" && (
              <Button className="h-11" onClick={enable} disabled={busy}>
                {busy && <Spinner />}알림 켜기
              </Button>
            )}
            {st === "on" && (
              <>
                <Button className="h-11" onClick={test} disabled={busy}>
                  {busy && <Spinner />}시험 알림
                </Button>
                <Button variant="outline" className="h-11" onClick={disable} disabled={busy}>
                  끄기
                </Button>
              </>
            )}
          </div>
        </div>
      </PopoverContent>
    </Popover>
  )
}
