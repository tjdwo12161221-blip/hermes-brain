import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Kbd, KbdGroup } from "@/components/ui/kbd"

// 기기 키 안내 (기기의 조작 안내와 같은 뜻, 짧게). 폰은 키보드 칸을 숨김.
const KEYS: [string, string, string[]][] = [
  ["화면 (위 키)", "화면 끄기 · 켜기", ["Esc"]],
  ["뒤로 (아래 키)", "뒤로 · 보내기 취소 · 연 파일 닫기", ["Backspace"]],
  ["아래 키 길게", "세션 칸 ↔ 앱 칸 (녹음 · 게임 · 카메라 · 갤러리 · 설정)", ["Tab"]],
  ["좌우", "칸 넘기기", ["←", "→"]],
  ["위아래 · 가운데", "위아래 = 고르기 (맨 위에서 더 올리면 이전 대화) · 가운데 = 펼치기 · 열기", ["↑", "↓", "Enter"]],
  ["가운데 길게", "고른 답 보내기 · 일하는 세션 멈추기 · 사진 보내기 · 회의 녹음 끝내기 (1.5초)", ["H"]],
  ["L1", "누른 채 말하기 · 짧게 = 글 입력칸", ["L"]],
  ["파일 볼 때", "좌우 = 쪽 넘기기 · 가운데 = 2 배 (왼쪽 위부터) · 화면 머리 ‹ 눌러도 닫힘", ["←", "→", "Enter"]],
]

export function KeyGuide() {
  return (
    <Card size="sm" data-slot="key-guide">
      <CardHeader>
        <CardTitle className="text-sm text-muted-foreground">기기 키</CardTitle>
      </CardHeader>
      <CardContent>
        <dl className="grid grid-cols-[auto_1fr_auto] items-center gap-x-3 gap-y-2 text-sm max-sm:grid-cols-[auto_1fr]">
          {KEYS.map(([k, what, kbd]) => (
            <div key={k} className="contents">
              <dt className="font-medium whitespace-nowrap">{k}</dt>
              <dd className="text-muted-foreground">{what}</dd>
              <dd className="justify-self-end max-sm:hidden">
                <KbdGroup>
                  {kbd.map((x) => (
                    <Kbd key={x}>{x}</Kbd>
                  ))}
                </KbdGroup>
              </dd>
            </div>
          ))}
        </dl>
      </CardContent>
    </Card>
  )
}
