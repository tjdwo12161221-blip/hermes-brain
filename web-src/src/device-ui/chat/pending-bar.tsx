import { useEffect, useState } from "react"
import { Button } from "@/components/ui/button"
import { device, type DevicePending } from "../bridge"

// 기기의 3 초 보내기 막대와 같은 것: 보내기 전에 취소할 수 있음 (기기의 전환 키와 같음)

export function PendingBar({ pending }: { pending: DevicePending }) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now()), 200)
    return () => window.clearInterval(t)
  }, [])
  const left = Math.max(0, Math.ceil((pending.until - now) / 1000))
  return (
    <div
      className="flex h-12 w-full min-w-0 items-center gap-3 rounded-xl bg-muted ps-3 pe-1 text-sm md:h-10"
      role="status"
      data-slot="pending-bar"
    >
      <span className="min-w-0 flex-1 truncate">
        <span className="text-muted-foreground">보내는 중 {left}초 · </span>
        {pending.label}
      </span>
      <Button variant="outline" className="h-10 min-w-11 px-4 md:h-8" onClick={() => device()?.cancel()}>
        취소
      </Button>
    </div>
  )
}
