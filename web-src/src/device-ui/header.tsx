import { ChevronLeft } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"
import { device, useDevice, type Conn } from "./bridge"
import { CHAT } from "./mode"
import { MeetBar } from "./meet-bar"
import { PushButton } from "./push-button"

const CONN: Record<Conn, [string, string]> = {
  wait: ["PC 에 붙는 중", "bg-amber-500"],
  on: ["PC 연결됨", "bg-emerald-500"],
  off: ["PC 와 끊김", "bg-destructive"],
}

/** 맨 위 줄: 제어 앱으로 · 폰 알림. 기기만 있는 화면 (1.6.4) 이라 이름 · 연결 표시는 대화 칸이 있을 때만 (기기 상태줄에 뇌 점이 있음). */
export function DeviceHeader() {
  const { conn, meet } = useDevice()
  const [text, dot] = CONN[conn]
  // 녹음 중에 나가면 마이크가 끊김 → 안 나가고 녹음 화면을 보여 줌
  const leave = (e: React.MouseEvent) => {
    if (!meet || meet.state === "cut") return
    e.preventDefault()
    device()?.meet("stay")
  }
  return (
    <>
      <MeetBar />
      <div className="flex items-center gap-2 pt-4 pb-2">
        <Button variant="ghost" size="lg" className="-ml-2 h-11 gap-1 px-2 text-base" nativeButton={false} render={<a href="/" onClick={leave} />}>
          <ChevronLeft className="size-5" aria-hidden />
          제어 앱
        </Button>
        <div className="ml-auto" />
        <PushButton />
        {CHAT ? (
          <Badge
            variant={conn === "off" ? "destructive" : "outline"}
            className="h-7 gap-1.5 px-2.5 text-[0.8rem]"
            role="status"
            aria-live="polite"
            data-conn={conn}
          >
            <span className={cn("size-2 rounded-full", dot)} aria-hidden />
            {text}
          </Badge>
        ) : null}
      </div>
    </>
  )
}
