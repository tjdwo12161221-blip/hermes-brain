# 만드는 사람 안내

쓰는 법은 [README.md](README.md), 설치는 [INSTALL.md](INSTALL.md). 이 문서는 코드를 읽거나 고칠 사람용입니다.
판마다 바뀐 점 = 저장소 Releases 의 릴리스 노트 (판 하나 = 태그 하나).

## 한눈에

```
기기 (같은 와이파이) ── https :47620 ── 기기 문 gate.py ──┐
                                                         ├─ 뇌 sessions.py ── 어댑터 agents/ ── claude -p · agy -p (사용자 구독)
PC 브라우저 ── http 127.0.0.1:47621 ── PC 안 문 local.py ─┘        │
             (웹앱 webapp.py · 가상 기기 /device)                    └─ PC 클로드 기록 읽기 claude_history.py (PC 에서 연 세션)
클로드 「해도 돼?」 ── permit_mcp.py (MCP, stdio) ── local.py ── permit.py ── 기기에 띄우고 답을 기다림
```

- 뇌는 판단만, 기기는 그리기 · 입력 전달만. 기기 문은 기기 펌웨어가 원래 쓰던 주소 · JSON 그대로 답합니다 (펌웨어를 안 고치고 붙음).
- AI 하나 = 어댑터 파일 하나 (`agents/base.py` 의 계약 5 가지). 뇌는 어댑터 안을 모릅니다.
- 자료 폴더 = `%USERPROFILE%\hermes-brain` (`HERMES_DATA` 로 바꿈). 설정 = 그 안 `config.json`.

## 코드 지도

| 파일 | 하는 일 |
|---|---|
| `cli.py` | `hermes` 명령 (setup · doctor · open · run · pair · update …) |
| `config.py` | 설정 파일 하나 + 자료 폴더 |
| `sessions.py` | 뇌: 어댑터들의 세션을 한 목록으로. 기기 문 · 웹앱은 이 클래스만 부름 |
| `agents/base.py` | AI 어댑터 계약 |
| `agents/claude_code.py` | 클로드 코드: 뇌가 연 세션 + 웹앱에서 고른 PC 세션 |
| `agents/claude_history.py` | PC 클로드 대화 기록 읽기 (읽기만): 차례 · 질문 대기 · 앱이 보낸 파일 |
| `agents/gemini_agy.py` | 제미나이 (agy) |
| `agents/runner.py` | 화면 없는 AI 도구를 차례마다 한 번씩 부르는 공통 일꾼 |
| `agents/pc_hook.py` | PC 클로드 앱에 열린 세션에 기기 말 넣기 (세션 갈라짐 막기) |
| `outbox.py` | 보낸 말 대기열 · 수신 확인 (queued · sent · got) · cid 두 번 막기 (1.5.0, 메모리) |
| `msgs.py` | 받은 말 (1.6.0): 텔레 · 메일에서 온 말 최근 200 개 · 고른 세션에 넘기기 · 답장 준비 (drafts) · 기기에서 보내기 |
| `tg.py` · `mail.py` | 받은 말 연결: 텔레 사용자 계정 (telethon) · 메일 (imaplib · smtplib). 비밀 = 자료 폴더 `tg.json` · `tg.session` · `mail.json` |
| `agents/echo.py` | 시험용 AI (구독 안 씀) |
| `gate.py` | 기기 문: https (자체 인증서) + 기기 토큰 |
| `pair.py` | 기기 짝: 기기별 토큰 · QR · USB 굽기 파일 |
| `local.py` · `webapp.py` | PC 안 문 · 웹앱 (127.0.0.1 에서만) |
| `permit.py` · `permit_mcp.py` | 클로드 허락을 기기에 묻기 · 1.6.0 도구 `reply_draft` (받은 말 답장을 맡김, 보내기는 기기에서) |
| `appask.py` · `appask.ps1` | PC 클로드 데스크톱 앱의 객관식을 기기에서 답하기 (UI Automation, 윈도우만) |
| `viewer.py` | 답 속 PDF · HTML · 그림 → 쪽 JPEG. AI 글에 나온 드라이브 경로만, 서버 공유 (드라이브 글자로 이어 둔 것 · 링크로 가는 것도) 는 `config.json` 의 `view_servers` (서버 이름 목록, 기본 빈 것) 에 적은 서버만. HTML 은 인터넷 · 다른 폴더에 못 닿게 인쇄 |
| `devapps.py` · `stt.py` | 가상 기기 앱 (말하기 · 사진 · 녹음 · 게임 세이브) · 받아쓰기 (제미나이 API) = 말하기 (`/api/voice`) · 녹음 중 실시간 자막만. 녹음이 끝난 뒤 받아쓰기 · 요약은 1.6.0 에서 뺌 (소리 파일 경로를 세션에 넘기면 세션이 함) |
| `devfw.py` | 기기 펌웨어 새 판 나눠 주기 · 고장 기록 받기 |
| `webpush.py` | 폰 알림 (웹 푸시): 멈췄을 때 (한도 · 로그인 · 오류) 와 폰 녹음이 끊겼을 때만. 폰 앱이 `GET /api/web/notes` 로 받아 가는 동안 폰 크롬 (`/api/push/sub` 의 `phone: true`) 은 쉼, 15 초 안에 안 받아 가면 크롬으로 (1.6.15) |
| `update.py` | `hermes update`: 깃허브 태그로 바꾸기 + 펌웨어 받기 |
| `setup.py` · `winsetup.py` · `winjob.py` · `mdns.py` | doctor · 윈도우 설정 (방화벽 · 자동 시작) · 자식 프로세스 같이 끄기 · 사내망 알림 |
| `accounts.py` · `titles.py` · `colors.py` · `consent.py` · `plugins.py` | 클로드 계정 여럿 · 세션 이름 · 세션 색 · 제미나이 동의 · 덧붙이기 |

## 기기 문 계약 (`gate.py`)

머리말 `X-Hermes-Token` = 짝 맞출 때 받은 기기 토큰. 그 밖 주소 = 404.

| 주소 | 하는 일 |
|---|---|
| `GET /api/settings` · `POST /api/settings` | 기기 설정 읽기 · 쓰기 |
| `GET /api/state` | 세션 목록 · 상태 (질문 · 일하는 중 · 다 됨). 1.5.0: 줄마다 `ch` (1~4 진동 채널, 고정 세션 = 설정 `pins` 순서 · 나머지 = id 해시) · 보낸 말이 있으면 `outbox` [{mid, text 40 자, at, st: queued · sent · got}] 최근 5 개 (got 은 2 분 뒤 빠짐). 허락 물음 req 에 위험 명령이면 `danger: true` · `why` (위험 이유) · `about` (원래 설명) |
| `GET /api/session?id=&n=` | 세션 하나의 최근 차례 (n ≤ 30) |
| `POST /api/tell` `{sid, text, cid?}` | 세션에 말 보내기 → `{ok, how, mid, error}`. how = `app` (PC 앱 세션에 바로) · `sent` · `queued` (일하는 중 → 대기열). `cid` (보이는 ASCII 40 자) = 10 분 안 같은 cid 는 다시 안 넣고 첫 결과 + `dup: true` (성공만 기억) |
| `POST /api/cut` `{sid, text, cid?}` | 끼어들기 (1.5.0): 뇌가 돌리는 차례를 멈추고 이 말을 대기열 맨 앞에 (남은 대기열 그대로). 일 안 하는 세션 = 그냥 보냄. PC 앱에서 일하는 중 = 409 |
| `POST /api/outbox/cancel` `{sid, mid}` | 대기열 말 빼기 (1.5.0). 이미 들어감 = 409 「이미 들어갔어요」 · 모르는 mid = 404 |
| `POST /api/new` `{text}` | 새 세션 |
| `POST /api/stop` `{id}` | 멈추기 |
| `POST /api/answer` | 허락 · 객관식 답 (같은 PC 에서 온 답은 403). 파일 고치는 허락 물음엔 `what` = 바뀔 내용 줄. 1.5.0: `{id, again: true}` = 되묻기 말을 보내고 물음 닫음 (다음 후보엔 400). 위험 명령 허락 (`danger`) 은 기기 문 · 가상 기기 화면만, 「다 허용」 · 「항상」 안 먹음 · 가상 기기 옆 칸 (본문 `from: "panel"`) 에서 allow = 403 (거절은 됨) |
| `POST /api/bell` `{id, on}` | 끝나면 알림 켜기 · 끄기. 켠 세션 줄엔 `bell`, 끝나면 `/api/state` 의 `rang` {at, id, title, text} |
| `GET /api/phrases` · `POST /api/phrases` `{add}` · `{del}` | 자주 쓰는 말 (1.4.25) `{ok, items: [{t, mine}], busy}`. 내 말 먼저 · 추천 = 최근 세션에서 두 번 넘게 보낸 짧은 말. 추천을 빼면 숨김 |
| `POST /api/pc/key` `{key: next \| prev}` | 발표 리모컨 (1.4.25): PC 맨 앞 창에 PageDown · PageUp 하나. `{ok, app (앞 창 이름 40 자), error}` · 잠김 = 409 |
| `POST /api/push/login` (웹 키 없이 · `X-Hermes-Web: 1` + 같은 주소만) | 홈 화면 앱 잠금 화면 「폰 알림으로 들어가기」 (1.4.27): 알림을 켠 폰에만 로그인 숫자 + `u` = `/open?k=<숫자>&to=device` 알림, 누르면 sw.js 가 그 주소로 → 바로 들어감. 20 초에 한 번 (429) · 켠 폰 없음 = 409 |
| `POST /api/voice` · `/api/photo` · `/api/meet/start` · `chunk` · `stop` · `GET /api/meet/live?id=&n=` | 말하기 · 사진 · 회의 녹음 · 실시간 자막 (`devapps.py`) |
| `GET /api/rec` · `POST /api/rec` · `GET /api/games*` | 녹음 카드 · 게임 롬 · 세이브 |
| `GET /api/view?sid=&path=` · `GET /api/view/page` | 답 속 파일 열기 · 쪽 JPEG |
| `GET /api/msgs?src=tg\|mail&n=` | 받은 말 (1.6.0) 최근 순 `[{id, src, chat, from, subject?, text (4000 자), at, new, files [{name, size}]}]`. `/api/state` 엔 `msgs {on, new {tg, mail}, v}` · `drafts [{id, src, to_label, subject?, text, sid, at}]` (붙인 연결만 `on`) |
| `POST /api/msgs/seen` `{ids}` | 새 표시 끄기 |
| `POST /api/msgs/hand` `{ids, sid, text?, cid?}` | 받은 말 (20 개까지) 을 세션에 넘김 = `/api/tell` 과 같은 길 (how · cid). 첨부는 이때 자료 폴더 `inbox_files\` 에 받아 경로를 넣음. 글이 길면 전문은 파일로 |
| `POST /api/drafts/send` `{id, cid?}` · `/api/drafts/drop` `{id}` | 클로드가 `reply_draft` 로 맡긴 답장 보내기 · 버리기. 텔레 = 그 방에 원 글 답장, 메일 = Re: · In-Reply-To. 보내기는 기기 문 · 가상 기기 화면만 (같은 PC · 옆 칸 `from: "panel"` = 403) |
| `POST /api/rec/file?key=&off=&size=&name=&at=&dur=` | 1.6.5 폰 녹음 파일 받기 (본문 = 조각 4 MB 까지, 파일 1 GB 까지). `key` = 파일마다 같은 16 진수, 빈 조각 = 어디까지 왔나 묻기. 답 `have` = 받은 바이트 → 거기부터 다음 조각, 다 오면 `id` = 녹음 카드 (종류 「폰 녹음」, 소리는 안 바꿈). 올리다 만 것은 7 일 둠 |
| (명령) `hermes phone [off]` | 1.6.9 `phone.py`: `tailscale serve --bg --https=<웹 포트>` 로 폰용 주소 → 설정 `phone_host`. 웹앱 `phone_hosts()` 가 그 Host · `https://` Origin 만 더 받고, 폰 QR 도 그 주소로 |
| `POST /api/web/net_open` | 1.6.8 이 PC 의 윈도우 네트워크 설정을 엶. 상태 `net.public` = 공용 네트워크 (확인할 때 같이 읽음). 기기 문 주소 따라가기 = `gate.watch_lan` → `Server.rebind` |
| `POST /api/web/rec_watch` `{on, dir}` · `/api/web/recs_open` | 1.6.7 폰 녹음 저절로 받기 (`recwatch.py`): 폴더를 20 초마다 보고 새 소리 파일의 사본 → 카드. 켤 때 있던 파일은 안 가져옴. 상태 = `/api/web/state` 의 `rec_watch` · 저장 폴더를 탐색기로 |
| `GET /api/recs` · `GET /api/rec/sound?id=` | 1.6.6 웹앱만 (기기 문엔 없음). 녹음 전부 (`size` 0 = 소리 파일 없음) · 소리 (Range 조각 2 MB 까지, `<audio>` 라 머리말 없이 쿠키만 봄). 이름 = `POST /api/rec {id, act: "name", title}` |
| `GET /api/state` 의 `recs` | 1.6.6 부터 기기 문도 줌 (전엔 가상 기기만) |
| `POST /api/meet/chunk?id=&seq=&t=` | 녹음 조각 (16 kHz · 16 bit · 모노). `t` = 녹음 시작부터 이 조각까지 초 (안 넣어도 됨, 1.6.3): 소리 길이보다 3 초 넘게 앞서면 카드 `miss` `[{at, s}]` 에 빠진 곳으로 적음. 이미 들어간 `seq` = 200 으로 무시, 마무리된 녹음에 새 조각이 오면 다시 열어 이어 붙임, 409 = 뇌에 없는 녹음 (새로 시작해서 이어 감). 끊어 보기 시험 = `tools/check_web_meet.py` |
| `POST /api/recs/hand` `{ids, sid, text?, cid?}` | 녹음 (회의 녹음 카드 id) 을 세션에 「[녹음 · 시각 · 길이] wav 경로」 로 넘김 (1.6.0). 받아쓰기는 그 세션이 |
| `POST /api/callhide` `{name, on}` | 통화 상대 숨기기 · 다시 보이기 (1.6.26). `name` = 통화 카드의 `who`. `{ok, how, error}`, 64 명을 넘으면 409. `/api/state` 의 `hidden_calls` = 숨긴 이름들. 숨긴 사람 통화는 `recs` 에서만 빠지고 카드 · 소리 · `/api/recs` 는 그대로 |
| `POST /api/gal/hand` `{ids, sid, text?, cid?}` | 사진 여러 장 → 「[사진 N 장]」 + 경로들. id = `POST /api/photo` (sid 없이 = 저장만) 가 돌려준 `id` |
| `GET /dev/fw/info?chip=` · `GET /dev/fw/bin?chip=&sha=&off=&n=` | 펌웨어 새 판 알림 · 조각 |
| `POST /dev/crash?kind=&id=&chip=` | 고장 기록 올리기 |

웹앱의 가상 기기도 같은 처리 (`api_get` · `api_post`) 를 부릅니다.

받은 말 연결 (텔레 · 메일) 은 PC 웹앱 설정에서만 (`/api/web/tg_start` · `tg_code` · `tg_pw` · `tg_off` · `mail_set` · `mail_off`).
`reply_draft` 는 뇌가 연 클로드 세션에 붙는 MCP 에 있습니다. PC 앱 세션에서 쓰려면 그 세션에 `python -m hermes.permit_mcp` 를 MCP 로 붙이면 자료 폴더 `local.key` · `config.json` 으로 뇌를 찾습니다 (세션 = 그 말을 넘긴 세션).

## 소스에서 돌리기 (윈도우)

```powershell
uv venv
uv pip install -e ".[test]"
.venv\Scripts\python -m pytest -q
```

직접 켜 볼 때는 자료 폴더를 따로 두세요 (깐 뇌와 섞이지 않게). 깐 뇌가 켜져 있으면 그 폴더 `config.json` 에 `gate_port` · `web_port` 를 다른 값으로.

```powershell
$env:HERMES_DATA = "$env:TEMP\hermes-dev"
.venv\Scripts\python -m hermes doctor
.venv\Scripts\python -m hermes run
```

시험은 깃허브에 묻지 않습니다 (`tests/conftest.py`). 웹 화면 누르기 검사 = `tools/check_web*.py` (윈도우 파이썬 + Playwright, 창 없이).

## 화면

- 웹앱 · 가상 기기 바깥 = `web-src/` (React + shadcn) → `npm run build` → `hermes/web/` 에 빌드 결과만 커밋 ([web-src/README.md](web-src/README.md)).
- 가상 기기 화면 안쪽 = `hermes/web/device.html` · `device.js` · `device.css`. `tools/build_device.py` 가 디자인 시안 (이 저장소 밖) 에서 만들고 1.4.13 까지는 둘을 같이 고쳤지만, 1.4.16 부터는 이 파일들만 바로 고칩니다. 지금 다시 빌드하면 그 뒤 고친 것이 사라집니다 (`device.js` 첫 줄 「손으로 고치지 말 것」 은 그 전 글). 검사 = `tests/test_build_device.py` 의 `committed_*` 시험.

## 판 올리기

1. `pyproject.toml` · `hermes/__init__.py` 판 올리기 → `pytest -q`
2. 화면을 바꿨으면 `npm run build`
3. `python tools/release.py 주인/이름 vX.Y.Z --fw <펌웨어 bin 폴더> --out <폴더>` = 올릴 파일 (INSTALL.md 채운 사본 · firmware.json · `hermes_v3.bin` · `hermes_v1.bin`) 만 만들고 개인 정보 흔적을 검사. 코드에 못 적는 낱말은 환경 변수 `HERMES_PRIVATE` 에 `;` 로 (그 PC 에서만)
4. `python tools/install_sim.py` = 이 PC 에서 흉내 설치
5. 커밋 · 푸시 → `gh release create vX.Y.Z <out 폴더의 파일들> --notes-file <릴리스 노트>`
6. 사용자 PC 는 `hermes update` 로 받음

## 공개 저장소라서

- 실명 · 토큰 · 키 · 개인 경로 · 사내 주소 · 와이파이 이름 · PC 주소를 커밋하지 않습니다. 커밋 작성자 = `Hermes team`.
- 사용자 PC 엔 node 가 없습니다. 의존성 판은 시험한 그대로 고정 (`pyproject.toml`).
