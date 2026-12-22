import { Badge } from "@/components/ui/badge"
import { cn } from "@/lib/utils"
import { useDevice, type Conn } from "./bridge"
import { MeetBar } from "./meet-bar"
import { PushButton } from "./push-button"

const CONN: Record<Conn, [string, string]> = {
  wait: ["뇌에 붙는 중", "bg-amber-500"],
  on: ["뇌 연결됨", "bg-emerald-500"],
  off: ["뇌 끊김", "bg-destructive"],
}

export function DeviceHeader() {
  const { conn } = useDevice()
  const [text, dot] = CONN[conn]
  return (
    <>
    <MeetBar />
    <div className="flex items-center gap-3 pt-6 pb-3 max-md:pt-4 max-md:pb-2">
      <h1 className="flex min-w-0 items-baseline gap-2">
        <span className="text-2xl font-extrabold tracking-tight">Hermes</span>
        <span className="text-sm text-muted-foreground">가상 기기</span>
      </h1>
      <div className="ml-auto" />
      <PushButton />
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
    </div>
    </>
  )
}
