# hermes-brain

Hermes 손 기기의 뇌. 사용자 PC 에서 그 PC 의 AI 도구 (클로드 코드 · 제미나이 agy) 를 사용자 본인 구독으로 화면 없이 돌리고, 기기는 같은 와이파이로 붙습니다.

## 설치 · 업데이트

설치: 자기 AI (클로드 코드 등) 에 「공개 저장소의 `releases/latest/download/INSTALL.md` 대로 Hermes 뇌 설치해 줘」 한 줄. AI 는 [INSTALL.md](INSTALL.md) 의 PowerShell 명령만 실행하고, 사람 손은 「허용」 몇 번 + UAC 창 한 번 (`hermes setup` 의 방화벽). 파이썬은 uv 실행 파일 하나가 따로 깔아서 (스토어 파이썬 안 씀) 이미 있는 파이썬과 안 섞입니다.

프로그램 = `%USERPROFILE%\hermes-brain\bin\hermes.exe` (PATH 에는 안 넣음 → `& "$env:USERPROFILE\hermes-brain\bin\hermes.exe" doctor` 처럼 부름).

업데이트: `hermes update` = 깃허브 최신 태그로 바꾸고 기기 펌웨어 새 판도 받음 (태그 단위로만, 웹 · 기기 · 뇌 안의 AI 세션에서는 못 함 → PC 터미널에서). 뇌가 켜져 있으면 끄고, 바꾼 뒤 로그온 자동 시작이 있으면 다시 켬. 1 분쯤 뒤 `hermes doctor`, 기록 = 자료 폴더 `update.log`.

만드는 사람: `python tools/release.py 주인/이름 vX.Y.Z --fw 펌웨어폴더` = 올릴 파일 (INSTALL.md 채운 사본 · firmware.json · bin) 만 만듦 (개인 정보 흔적 · 판 · `hermes/update.py` 의 `REPO` 확인). 올리기 전 `python tools/install_sim.py` = 이 PC 에서 흉내 설치 (임시 폴더 · 내려받기 없음).

## 기기 없이 써 보기 (가상 기기)

`hermes open` → 웹앱 맨 위 가상 기기 카드의 「이 PC 에서 열기」 = 같은 브라우저 새 탭에 Hermes 기기 화면이 뜹니다. 실물 기기처럼 이 PC 의 뇌가 켜 둔 AI (클로드 · 제미나이) 를 돌립니다.

- 세션마다 옆으로 넘기는 칸 하나 (맨 앞 = 새 세션). 좌우 = 옆 칸, 위 키 「화면」 = 화면 끄기 · 켜기, 아래 키 「전환」 = 설정.
- 말하기는 오른쪽 글 칸에 씁니다 (L 키로 바로 가기, Enter 보내기 · Shift+Enter 줄 바꿈). 옆 칸 탭 = 기기 칸과 같이 움직임.
- 허락이 필요하면 그 칸에 「해도 돼?」 가 뜹니다. 휠 위아래로 허용 · 항상 허용 · 거부를 고르고 가운데 (아래 「허락」 과 같음).
- 키보드 대신 기기 그림 속 단추를 눌러도 됩니다 (폰 터치 포함).
- 같은 PC 안이라 QR · 방화벽이 필요 없습니다. 내 폰에서 쓰려면 SSH 포트 전달 + `hermes open --url`.

## 명령

| 명령 | 하는 일 |
|---|---|
| `hermes setup` | 처음 한 번: 열쇠 · 방화벽 규칙 (UAC 창 한 번) · 로그온 자동 시작 · 확인 |
| `hermes doctor [--hello]` | 확인만 (`--hello` = 켜진 AI 에 「안녕」 한 번) |
| `hermes open` | 웹앱 열기 (127.0.0.1, 이 PC 에서만): AI · 클로드 계정 켜고 끄기 · 기기 짝 · 기기에 보일 PC 세션 고르기 · 이름 바꾸기 · 다 허용 · 확인 |
| `hermes open --url` | 웹앱 키가 든 주소만 찍기. SSH 포트 전달로 내 폰에서 열 때 씀 (남에게 보이지 않게, 뇌를 다시 켜면 바뀜) |
| `hermes pair 이름` | 기기 짝 맞추기: QR 을 60 초 띄움 (파일로 안 남김), 10 분 안에 첫 연결이 없으면 키 무효. `--usb` = 굽기 파일 |
| `hermes unpair 이름` · `hermes devices` | 기기 끊기 · 목록 |
| `hermes run` | 뇌 켜기 |
| `hermes gemini on\|off` | 제미나이 「묻지 않고 실행」 동의 |
| `hermes update` · `hermes fw-fetch` | 새 판으로 바꾸기 · 기기 펌웨어 새 판만 받기 |

자료 폴더 = `%USERPROFILE%\hermes-brain` (`HERMES_DATA` 로 바꿈).

클로드 계정 여럿: 계정마다 로그인 폴더가 따로면 (`CLAUDE_CONFIG_DIR=<폴더> claude` 로 로그인한 `~/.claude-이름`) 웹앱 「클로드 계정 더하기」 가 찾아서 보여 줍니다. 더한 계정은 그 폴더 로그인 · 구독으로 돌고, 기기 세션 칸에 계정 이름이 작게 붙습니다. 기기 「새 세션」 이 쓸 계정은 웹앱에서 고릅니다.

화면 고치기 (만드는 사람): 웹앱 · 가상 기기 바깥은 `web-src/` (React + shadcn) 에서 `npm run build` → `hermes/web/` 에 빌드 결과만 커밋 (사용자 PC 엔 node 없음). 확인 = `py tools/check_web.py --out 폴더` (CSP 위반 · 오류 0 건).

허락: 기기에서 연 클로드 세션이 허락이 필요하면 기기에 「해도 돼?」 가 뜹니다 (5 분 안에 답이 없으면 거절). 무엇을 물을지는 PC 의 클로드 설정 (권한 모드 · 허용 목록) 을 그대로 따릅니다. 웹앱의 「다 허용」 을 켜면 묻지 않고 허용합니다 (뇌 메모리에만, 뇌를 다시 켜면 꺼짐 · 기기 상태에 `allow_all` 로 보임).

웹앱 잠금: 웹앱은 `hermes open` 이 넘기는 키 (뇌를 켤 때마다 바뀜, 자료 폴더 `web.key`) 가 있는 브라우저만 씁니다.

고른 PC 세션: 웹앱에서 고른 PC 의 클로드 세션은 기기에서 이어 말할 수 있습니다 (같은 세션에 `--resume`). PC 창에서 쓰는 중이면 막습니다. PC 의 클로드 앱에 그 세션이 열려 있으면 기기에서 더한 차례가 앱 화면에는 바로 안 보일 수 있습니다.

기기 펌웨어 · 고장 기록: 기기가 `/dev/fw` 로 새 판을 받고 `/dev/crash` 로 고장 기록을 올립니다. 펌웨어는 자료 폴더 `fw`, 고장 기록은 `crash` (최대 100 묶음).

알려진 한계: 기기 문은 켤 때의 사내망 주소 하나에 묶입니다. PC 주소가 바뀌면 뇌를 다시 켜야 합니다.
