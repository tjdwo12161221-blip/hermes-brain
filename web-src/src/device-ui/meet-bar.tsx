import { Mic, MicOff } from "lucide-react"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { device, useDevice } from "./bridge"

/** 회의 녹음 띠 (1.6.3): 폰에서 기기 그림이 화면 밖이어도 녹음 중 · 멈춤 · 끊긴 녹음이 늘 맨 위에 보이게. */
export function MeetBar() {
  const { meet } = useDevice()
  if (!meet) return null
  const cut = meet.state === "cut"
  const bad = meet.state === "bad"
  return (
    <>
      <div className="h-16" aria-hidden />
      <div className="fixed inset-x-0 top-0 z-40 mx-auto max-w-[1080px] px-3 pt-[max(0.5rem,env(safe-area-inset-top))]" data-meet={meet.state}>
        <Alert variant={cut || bad ? "destructive" : "default"} className="flex items-center gap-3 shadow-lg">
          {cut || bad ? <MicOff aria-hidden /> : <Mic className="text-destructive" aria-hidden />}
          <div className="min-w-0 flex-1">
            <AlertTitle className="tabular-nums">{cut ? "녹음이 끊겼어요" : bad ? "녹음 멈춤" : `녹음 중 ${meet.clock}`}</AlertTitle>
            <AlertDescription className="line-clamp-2">{meet.say}</AlertDescription>
          </div>
          {cut ? (
            <>
              <Button size="sm" variant="outline" onClick={() => device()?.meet("end")}>끝내기</Button>
              <Button size="sm" onClick={() => device()?.meet("go")}>이어서 녹음</Button>
            </>
          ) : (
            <Button size="sm" variant="outline" onClick={() => device()?.meet("show")}>녹음 화면</Button>
          )}
        </Alert>
      </div>
    </>
  )
}
