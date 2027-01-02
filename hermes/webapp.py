"""PC 안 웹앱 (3 차): 이 PC 의 127.0.0.1 에서만 열리는 설정 화면. local.py (PC 안 문) 에 얹힙니다.

GET  /open?k=<웹 키>                        키가 맞으면 쿠키를 주고 / 로 303 (틀리면 403). hermes open 이 엶
GET  /  · /web/app.js · /web/app.css       화면 (hermes/web 안 정해진 파일만, 키 없이도 줌. web-src 에서 빌드)
GET  /device · /web/device.js · /web/device.css · /web/device-ui.js · /web/device-ui.css   가상 기기 화면 (파일이 없는 판이면 404)
GET  /api/web/state                        상태 한 번에 (device = 가상 기기 화면이 있나 · new_agent · AI 마다 kind · name · account)
GET  /api/web/sessions                     켜진 클로드 계정 모두의 PC 세션 최근 목록 (agent = 계정 key · name = 바꾼 이름 · color = 세션 색 키)
GET  /api/web/accounts                     찾은 클로드 로그인 폴더 {found: [{dir, label, email, plan, expires, added}], busy}
POST /api/web/pair {name, ssid, pw}        짝 키 + QR (SVG 글, 메모리에만)
POST /api/web/unpair {name} · pick {agent, id, on} · auto_sessions {on} · gemini {on, agree} · allow_all {on} · recheck
POST /api/web/account_add {dir, name}      찾은 폴더만 (아무 경로나 안 받음) → 다음 claudeN 어댑터를 뇌에 더함
     account_remove {key} (기본 계정 빼고) · account {key, name} · agent {key, on} · new_agent {key}
     login_start {key} (있는 계정 다시) | {name} (새 계정) → {login: {key, name, url}} · login_code {code} → {key, email, plan,
     same (같은 메일을 쓰는 다른 계정 이름)} · login_stop {} (1.6.14, signin.py. 상태의 login = 지금 기다리는 로그인)
     rename {agent, id, title} ("" = 원래 이름) · color {agent, id, color} (colors.KEYS 하나, 1.6.28) · phone {} → 폰용 QR {svg, expires_s, hint}
     key_new {} → 웹 키 새로 (web.key 바꿈 · 이 브라우저엔 새 쿠키 · 폰 QR 코드도 버림)
폰 QR: http://127.0.0.1:<웹 포트>/open?k=<코드> (폰이 SSH 포트 전달로 이 PC 에 닿을 때). 코드 = 새로 만든 60 초 · 한 번용
  (늘 쓰는 웹 키 아님), /open 이 웹 키처럼 받고 바로 버림. 코드는 QR 그림 안에만 (응답 글 · 로그에 안 남김).
가상 기기 (4 차): 기기 약속과 같은 주소 GET /api/state · /api/session · /api/settings ·
  POST /api/tell · /api/new · /api/stop · /api/answer · /api/settings → 기기 문과 같은 코드 (gate.api_get · api_post).
  기기 목록 · seen 엔 안 남김. 허락 답은 같은 PC 라도 받음 (웹 키가 있어야 하니) → 로그에 「가상 기기에서 허락」.
  1.3 앱 (devapps.py): /api/voice · /api/photo · /api/meet/* · /api/rec · /api/games* (이진 본문 = 경로마다 상한 ·
  Content-Type 검사, 오류는 늘 JSON) · /api/callhide + GET /api/state 에 recs · hidden_calls. 게임 에뮬 /emu/mgba.js · mgba.wasm (hermes/web/emu).
  가상 기기 화면 · 그 파일 · /emu/* 에만 COOP · COEP · CORP (에뮬 스레드). 실물 기기 문 (gate.py) 은 그대로.
웹앱 설정 (1.3): /api/web/state 에 stt {key: set|env|"", model} · games {dir, n},
  POST stt_key {key} ("" = 지움, 원문은 다시 안 줌) · stt_check {} (지금 키로 모델 읽기) · games_open {} (탐색기).
받은 말 연결 (1.6.0, links = {"tg": tg.Tg, "mail": mail.Mail}): /api/web/state 에 tg {step, who, error, keys} ·
  mail {on, addr, imap, smtp, error, presets} (비밀번호 · api_hash 원문은 없음).
  POST tg_start {api_id, api_hash, phone} → 코드 보냄 · tg_code {code} · tg_pw {pw} (2 단계) · tg_off {} (로그아웃 · 파일 지움)
       mail_set {preset?, imap?, imap_port?, smtp?, smtp_port?, addr, pw} (로그인 시험 뒤 저장) · mail_off {}
  → {ok, error, tg | mail}. 비밀은 로그 · 응답에 안 남김.
폰 앱 알림 (1.6.11): GET /api/web/notes?run=&after=&wait= = 웹 푸시와 같은 글을 앱이 가져가 직접 띄움 (길게 기다리는 읽기).
  403 에는 why (host = 주소가 다름 · login = 코드 · 숫자가 틀렸거나 지남) 가 붙음 (화면 · /open).
보안: Host 가 127.0.0.1:<포트> · localhost:<포트> 가 아니면 403 (DNS 리바인딩).
  /api/web/* · 가상 기기 /api/* 는 머리말 X-Hermes-Web: 1, POST 는 Origin 도 같은 주소만 (다른 사이트의 요청 위조).
  + 쿠키 hermes_web_<포트> = 웹 키 (자료 폴더 web.key → 이 윈도우 계정만 읽음). 1.3.1 부터 뇌를 다시 켜도 그대로,
    없거나 모양이 이상할 때만 새로 · 웹앱 key_new 로만 바뀜 (폰 링크가 재부팅 · 업데이트마다 안 바뀌게).
    없거나 틀리면 401 (머리말을 지어내는 이 PC 의 다른 프로그램 · 다른 계정을 막음). 키는 로그에 안 남김.
  CORS 머리말은 안 보냄. 본문 = JSON 64 KB 까지.
「다 허용」 = mem.allow_all (뇌 메모리에만, 설정 파일에 안 씀 → 뇌를 다시 켜면 꺼짐).
와이파이 비밀번호 · 짝 토큰은 QR 그림 안에만 (로그 · 파일 · 응답 글에 안 남김).
ctx = 조율자가 잇는 값들 (host · port · mdns · fingerprint · seen · fw · crash_count · update · doctor), 없으면 기본값.
"""
import hmac
import io
import json
import logging
import os
import re
import secrets
import threading
import time
import types
import urllib.parse
from pathlib import Path

from . import __version__, accounts, colors, consent, devapps, gate, mdns, pair, phone, signin, stt, titles
from .config import CLI, clean_text, data_dir, write_atomic

log = logging.getLogger("hermes.web")
WEB_DIR = Path(__file__).resolve().parent / "web"
FILES = {"/": ("index.html", "text/html; charset=utf-8"),
         "/web/app.js": ("app.js", "text/javascript; charset=utf-8"),
         "/web/app.css": ("app.css", "text/css; charset=utf-8"),
         "/device": ("device.html", "text/html; charset=utf-8"),
         "/web/device.js": ("device.js", "text/javascript; charset=utf-8"),
         "/web/meet-mic.js": ("meet-mic.js", "text/javascript; charset=utf-8"),   # 회의 녹음 소리 받기 (1.6.3)
         "/web/device.css": ("device.css", "text/css; charset=utf-8"),
         "/web/device-ui.js": ("device-ui.js", "text/javascript; charset=utf-8"),
         "/web/device-ui.css": ("device-ui.css", "text/css; charset=utf-8"),
         "/emu/mgba.js": ("emu/mgba.js", "text/javascript; charset=utf-8"),       # 게임 에뮬 (mGBA-wasm 2.6.0, NOTICE)
         "/emu/mgba.wasm": ("emu/mgba.wasm", "application/wasm"),
         # 폰 알림 (1.4.12): 홈 화면 앱 = 이름표 · 아이콘 + 푸시를 받는 서비스 워커 (범위 / 라서 맨 위 주소)
         "/sw.js": ("sw.js", "text/javascript; charset=utf-8"),
         "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
         # 앱 아이콘 (tools/build_icons.py): 40 이하 = 점 다섯 · 180 부터 = 글자 로고
         **{"/web/%s.png" % n: (n + ".png", "image/png") for n in ("icon-16", "icon-24", "icon-32", "icon-40", "icon-180", "icon-192",
                                                                  "icon-512", "icon-maskable-512", "badge-96")}}
CSP = "default-src 'self'; img-src 'self' data:; media-src 'self' blob:; style-src 'self'; script-src 'self'; frame-ancestors 'none'"
HEADERS = (("Cache-Control", "no-store"), ("X-Frame-Options", "DENY"), ("X-Content-Type-Options", "nosniff"),
           ("Content-Security-Policy", CSP), ("Referrer-Policy", "no-referrer"))
# 가상 기기 화면 (/device): 자기 주소 파일만 + 틀에 못 넣음 (허락 단추를 다른 사이트가 덮어 누르게 하지 못하게).
# 1.3: 갤러리 = blob: 그림 · 녹음 = blob: 소리, 게임 에뮬 = wasm + 스레드 워커 (blob: 포함)
DEV_CSP = ("default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; "
           "script-src 'self' 'wasm-unsafe-eval'; worker-src 'self' blob:; frame-ancestors 'none'")
# 에뮬 스레드 (SharedArrayBuffer) = crossOriginIsolated → 가상 기기 화면 · 그 파일 · /emu/* 에만 (웹앱 / 는 그대로)
ISOLATE = (("Cross-Origin-Opener-Policy", "same-origin"), ("Cross-Origin-Embedder-Policy", "require-corp"),
           ("Cross-Origin-Resource-Policy", "same-origin"))
DEV_HEADERS = tuple((k, DEV_CSP if k == "Content-Security-Policy" else v) for k, v in HEADERS) + ISOLATE
DEV_FILES = frozenset(("/device", "/web/device.js", "/web/meet-mic.js", "/web/device.css", "/web/device-ui.js", "/web/device-ui.css",
                       "/emu/mgba.js", "/emu/mgba.wasm"))
VDEV = "가상 기기"
PC_GET, PC_POST = "/api/pc/sessions", "/api/pc/pick"   # 가상 기기 옆 칸만: PC 세션 목록 · 기기에 보이기 (기기 문엔 없음)
PUSH_GET, PUSH_POST = "/api/push", ("/api/push/sub", "/api/push/off", "/api/push/test", "/api/push/pin")   # 가상 기기만: 폰 알림 (1.4.12)
NOTE_WAIT = 300                                # 폰 앱 알림 읽기가 한 번에 기다리는 시간 상한 (초, 1.6.11)
COOKIE_S = 400 * 86400                         # 로그인 쿠키 400 일 (1.4.25): 홈 화면 앱을 껐다 켜도 숫자 다시 안 물음
PIN_S, PIN_MAX, PIN_BAD_MAX = 180, 3, 5   # 홈 화면 앱 로그인 숫자 (8 자리): 3 분 · 한 번에 3 개 · 5 번 틀리면 다 버림
PUSH_LOGIN, LOGIN_GAP_S = "/api/push/login", 20   # 잠금 화면 「폰 알림으로 들어가기」 (1.4.27): 키 없이 · 20 초에 한 번
VDEV_PATHS = frozenset(gate.API_GET + gate.API_POST + (PC_GET, PC_POST, PUSH_GET) + PUSH_POST) | devapps.PATHS
LOOPBACK = ("127.0.0.1", "::1")
BODY_MAX = 64 * 1024
DRAIN_MAX = 1024 * 1024            # 이보다 작은 큰 본문은 읽어 버리고 400
QR_S = 60
NAME_N, SSID_B, PW_N = 40, 32, 64  # 기기 이름 글자 · 와이파이 이름 바이트 · 비밀번호 글자
HIST_N = 40
ACCT_N = 20                        # 계정 이름 글자
PHONE_MAX = 5                      # 아직 안 쓴 폰 코드 최대 수
PHONE_HINT = "SSH 로 이 PC 의 %d 포트를 폰에 이어 둔 때만 열려요 (60 초 · 한 번만)"
PHONE_HINT_TS = "테일스케일을 켠 내 폰 카메라로 찍기 (60 초 · 한 번만)"
LOCAL_ID = re.compile(r"^[A-Za-z0-9_\-.]{1,80}$")   # 어댑터 안 세션 id (앞붙임 없음)
MAIN_DIR = "기본"                   # 기본 계정 폴더 표시
LOCKED = "로그인이 필요해요 · PC = PowerShell 에 %s open · 폰 = PC 웹앱의 「폰에서 열기」 QR" % CLI
GATE_BAD = "gate.json 이 깨졌어요 → PowerShell 에서 %s devices" % CLI
# 주소를 브라우저로 바로 열었다가 막힌 때의 안내 화면 (1.6.12). 늘 같은 글 = 요청에서 온 값은 안 넣음
PAGE_HEADERS = tuple((k, "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'" if k == "Content-Security-Policy" else v)
                     for k, v in HEADERS)
PAGE = """<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light dark"><title>%s</title><style>body{margin:0;padding:24vh 24px 24px;font:17px/1.6 system-ui,sans-serif;text-align:center;word-break:keep-all}h1{font-size:22px;margin:0 0 12px}p{margin:0 auto 10px;max-width:24em}</style></head>
<body><h1>%s</h1>%s</body></html>"""
PAGES = {"login": ("이 QR 은 이미 썼거나 지났어요", ("QR 은 60 초 동안 한 번만 돼요.", "PC 웹앱에서 「폰에서 열기」 를 다시 누르고 새 QR 을 찍어 주세요.")),
         "host": ("이 주소로는 열 수 없어요", ("폰용 주소가 꺼졌거나 바뀌었어요.", "PC 웹앱에서 「폰에서 열기」 를 누르고 새 QR 을 찍어 주세요."))}
_RAISE = object()


def _no_const(name):
    raise ValueError("NaN · Infinity 안 받음")


def _thread(f):
    threading.Thread(target=f, name="hermes-web-doctor", daemon=True).start()


POSTS = ("pair", "unpair", "pick", "auto_sessions", "gemini", "allow_all", "recheck",
         "account_add", "account_remove", "account", "login_start", "login_code", "login_stop", "agent", "new_agent", "rename", "color", "phone",
         "stt_key", "stt_check", "games_open", "rec_watch", "recs_open", "net_open", "key_new", "hide",
         "tg_start", "tg_code", "tg_pw", "tg_off", "mail_set", "mail_off")
LOGIN_ERR = {"bad": "코드가 안 맞아요 · 로그인 화면을 다시 열어 새 코드를 받아 주세요",
             "slow": "클로드가 답이 없어요 · 처음부터 다시 해 주세요",
             "shape": "코드 모양이 아니에요 · 클로드 화면의 코드를 통째로 복사해 주세요",
             "busy": "지금 확인하는 중이에요", "gone": "로그인이 끝났거나 시간이 지났어요 · 처음부터 다시 해 주세요"}
HIDE_MAX = 500                     # 첫 화면 세션 목록에서 숨긴 것 (agent:id) 최대 수
KEY_RE = re.compile(r"^[A-Za-z0-9_-]{32,128}$")


def load_key(path):
    """웹 키: 자료 폴더 web.key 를 그대로 (모양이 맞으면), 없거나 이상하면 새로 만들어 씀."""
    path = Path(path)
    try:
        k = path.read_text(encoding="utf-8").strip()
        if KEY_RE.match(k):
            return k
    except OSError:
        pass
    k = secrets.token_urlsafe(32)
    write_atomic(path, k)
    return k


def _kind(key, a):
    """어댑터 종류 (클로드 계정은 모두 "claude"), 없으면 key."""
    return getattr(a, "kind", "") or key


def _norm(p):
    return os.path.normcase(os.path.normpath(str(p)))


def qr_svg(text) -> str:
    """QR → SVG 글 (파일 안 씀). 한글 와이파이 이름도 펌웨어가 UTF-8 로 읽게 인코딩을 못 박음."""
    import segno
    buf = io.BytesIO()
    segno.make(text, error="l", boost_error=False, encoding="utf-8").save(
        buf, kind="svg", border=4, xmldecl=False, omitsize=True, nl=False)
    return buf.getvalue().decode("utf-8")


class Web:
    def __init__(self, brain, cfg, gdir, ctx=None, spawn=None, key=None, mem=None, accounts=None, apps=None, push=None,
                 links=None):
        self.brain, self.cfg, self.gdir, self.ctx = brain, cfg, Path(gdir), ctx
        self.links = links or {}                       # 받은 말 연결 (1.6.0): tg · mail
        self.push = push                               # webpush.Push (없으면 폰 알림 없음)
        self.apps = apps or devapps.Apps(brain, cfg)   # 가상 기기 앱 (말하기 · 사진 · 녹음 · 게임)
        self.key = (key or "").encode("utf-8")        # 웹 키 (없으면 아무도 못 들어옴)
        self.mem = mem if mem is not None else types.SimpleNamespace(allow_all=False)   # cli 가 Permits 와 나눠 씀
        self.spawn = spawn or _thread                  # doctor 를 띄우는 법 (시험은 그 자리에서 부름)
        self.accts = accounts                          # accounts.Accounts (없으면 계정 더하기 · 찾기 없음)
        self.signin = signin.SignIn()                  # 앱에서 클로드 로그인 (1.6.14)
        self.clock = time.monotonic                    # 폰 코드 마감 (시험은 바꿔 끼움)
        self._lk = threading.Lock()
        self._alk = threading.Lock()                   # 계정 더하기 · 빼기 하나씩
        self._codes = {}                               # 폰 코드 → 마감 (메모리에만)
        self._pins, self._pin_bad = {}, 0              # 홈 화면 앱 로그인 숫자 → 마감 · 틀린 수 (메모리에만)
        self._login_at = -1e9                          # 마지막 「폰 알림으로 들어가기」
        self._doc, self._doc_busy = None, False        # (시각, 줄) · 지금 확인 중
        self._net = None                               # 네트워크가 개인인가 (확인할 때 같이 읽음 · 모르면 None)
        self.opener = getattr(os, "startfile", None)   # 윈도우 설정 열기 (시험은 바꿔 끼움)
        self._default = {
            "host": self._host, "port": lambda: int(cfg.get("gate_port")), "mdns": mdns.host_name,
            "fingerprint": lambda: gate.fingerprint(self.gdir), "seen": dict,
            "fw": lambda: {"v3": None, "v1": None}, "crash_count": lambda: 0,
            "update": lambda: {"current": __version__, "latest": None, "newer": False}, "doctor": list,
            "net": lambda: None,
        }

    def _host(self):
        h = self.cfg.get("gate_host") or "lan"
        return gate.lan_ip() if h in ("lan", "0.0.0.0") else h

    def _c(self, name, fallback=_RAISE):
        """ctx.<name>() (없으면 기본값). fallback 을 주면 오류 때 그 값 (화면이 통째로 안 죽게)."""
        f = getattr(self.ctx, name, None) or self._default[name]
        if fallback is _RAISE:
            return f()
        try:
            return f()
        except Exception:
            log.exception("웹앱 상태 읽기 실패 %s", name)
            return fallback

    # ---- 자료 ----

    def doctor(self, again=False):
        """doctor 줄 캐시 → {"lines", "at", "busy"}. 처음 · again 이면 뒤에서 다시 확인 (느릴 수 있어서)."""
        with self._lk:
            go = (again or self._doc is None) and not self._doc_busy
            if go:
                self._doc_busy = True
        if go:
            try:
                self.spawn(self._run_doctor)
            except Exception:
                log.exception("doctor 를 못 띄움")
                with self._lk:
                    self._doc_busy = False
        with self._lk:
            at, lines = self._doc or (None, None)
            return {"lines": lines, "at": at, "busy": self._doc_busy}

    def _run_doctor(self):
        lines = [[False, "확인 실패"]]
        try:
            lines = [[bool(ok), str(text)] for ok, text in self._c("doctor")]
            self._net = self._c("net", None)
        except Exception as e:
            log.exception("doctor 실패")
            lines = [[False, "확인 실패: %s" % str(e)[:80]]]
        finally:
            with self._lk:
                self._doc, self._doc_busy = (time.time(), lines), False

    def _agents(self):
        """(key, 어댑터) — 클로드 계정 먼저 (돌던 중 더한 계정도), 그 밖은 원래 순서."""
        return sorted(self.brain.agents.items(), key=lambda kv: _kind(*kv) != "claude")

    def _claudes(self):
        return [(k, a) for k, a in self._agents() if _kind(k, a) == "claude"]

    def _account(self, key, a):
        """클로드 계정 정보 (메일 · 요금제 · 끝나는 시각 = 계정 찾기 캐시, 토큰 값은 없음)."""
        d = a.claude_dir() if hasattr(a, "claude_dir") else None
        got = (self.accts.info(d) if self.accts and d else None) or {}
        out = bool(self.accts and d and self.accts.out(d))   # 파일은 남고 로그인만 풀림 (1.6.13)
        return {"email": got.get("email"), "plan": got.get("plan"), "expires": got.get("expires"),
                "auth": a.auth() if hasattr(a, "auth") and not out else "none",
                "dir": MAIN_DIR if key == "claude" or not d else Path(d).name}

    def new_accts(self):
        """옆 칸 「새 세션」 에서 고를 AI · 계정 = 켜져 있고 쓸 수 있는 것만. def = 기본 (설정의 새 세션 AI)."""
        d, out = self._new_agent(), []
        for key, a in self._agents():
            if not self.cfg.agent(key).get("on") or self.brain.status(key)[0] != "ready":
                continue
            kind = _kind(key, a)
            if key == kind:
                label = "메인" if kind == "claude" else (getattr(a, "label", "") or key)
            else:
                label = str(getattr(a, "name", "") or key)
            out.append({"key": key, "kind": kind, "label": label, "def": key == d})
        return out

    def _new_agent(self):
        k = self.cfg.get("new_agent") or "claude"
        return k if k in self.brain.agents else "claude"

    def state(self):
        if self.accts:
            self.accts.peek()                          # 뒤에서 찾음 (가끔 다시: 로그인이 풀렸나)
        agents = []
        for key, a in self._agents():
            on = bool(self.cfg.agent(key).get("on"))
            st, fix = self.brain.status(key) if on else ("off", "")
            kind = _kind(key, a)
            agents.append({"key": key, "kind": kind, "label": getattr(a, "label", "") or key,
                           "name": str(getattr(a, "name", "") or ""), "on": on, "status": st, "fix": fix,
                           "account": self._account(key, a) if kind == "claude" else None})
        seen = self._c("seen", {}) or {}
        try:
            devs, bad = pair.load(self.gdir), None            # 읽기만 (깨진 파일을 옮기지 않음)
        except ValueError:
            devs, bad = [], GATE_BAD
        devs = [{"name": d["name"], "added": int(d.get("added") or 0)} for d in devs]
        for d in devs:                                        # 같은 이름으로 다시 짝 = 짝 맞춘 뒤 연결만 인정
            t = seen.get(d["name"])
            d["seen"] = t if t and t > d["added"] else None
        g = self.cfg.agent("gemini")
        return {
            "version": __version__,
            "gate": {"host": self._c("host", ""), "port": self._c("port", 0), "mdns": self._c("mdns", "")},
            "agents": agents,
            "devices": devs,
            "devices_error": bad,
            "allow_all": bool(self.mem.allow_all),
            "auto_sessions": bool(self.cfg.get("auto_sessions")),   # 최근 세션 저절로 띄우기 (1.6.2)
            "gemini": {"on": bool(g.get("on")), "consent": bool(g.get("consent")), "warning": consent.WARNING},
            "fw": self._c("fw", {"v3": None, "v1": None}),
            "crash_count": self._c("crash_count", 0),
            "update": self._c("update", {"current": __version__, "latest": None, "newer": False}),
            "doctor": self.doctor(),
            "net": {"public": self._net is False},              # 공용 네트워크 = 실물 기기가 못 붙음 (1.6.8)
            "device": (WEB_DIR / "device.html").is_file(),      # 가상 기기 화면이 든 판인가 (단추 보이기)
            "new_agent": self._new_agent(),
            "stt": stt.state(self.cfg),                         # 받아쓰기 키 (어디서만, 원문 없음) · 모델
            "rec_watch": self.apps.phone.state(),               # 폰 녹음 저절로 받기 (1.6.7)
            "games": self.apps.games_state(),                   # 롬 폴더 · 롬 수
            "login": self.signin.state(),                       # 지금 기다리는 클로드 로그인 (1.6.14)
            "tg": self.links["tg"].state() if "tg" in self.links else None,       # 받은 말 연결 (1.6.0)
            "mail": self.links["mail"].state() if "mail" in self.links else None,
        }

    def sessions(self):
        """켜진 클로드 계정마다 PC 세션 최근 목록 (계정 순 · 계정 안은 새것 먼저). history 없는 어댑터는 뺌."""
        keep = ("id", "title", "cwd", "mtime", "picked", "state")
        t = getattr(self.brain, "titles", None)
        hid = set(self.cfg.get("hidden_sessions") or [])
        home = os.path.normcase(str(Path.home())).rstrip("\\/")
        out, shown = [], []
        for key, a in self._claudes():
            if not hasattr(a, "history") or not self.cfg.agent(key).get("on"):
                continue
            for r in a.history(limit=HIST_N):
                row = dict({"agent": key}, **{k: r.get(k) for k in keep})
                row["name"] = t.get("%s:%s" % (key, r.get("id"))) if t else ""
                row["hidden"] = "%s:%s" % (key, r.get("id")) in hid
                if os.path.normcase(str(row.get("cwd") or "")).rstrip("\\/") == home:
                    row["cwd"] = ""                    # 홈 폴더 = 모든 줄이 같은 이름 → 안 보임
                out.append(row)
                if r.get("picked"):
                    shown.append("%s:%s" % (key, r.get("id")))
        cs = getattr(self.brain, "colors", None)       # 세션 색 (1.6.28). 관제탑은 여기만 읽어서 여기서도 줌
        if cs:
            cs.give(shown)
        for row in out:
            row["color"] = cs.get("%s:%s" % (row["agent"], row["id"])) if cs else colors.KEYS[0]
        return out

    def accounts_list(self):
        """찾은 클로드 로그인 폴더 + added (이미 더한 어댑터 key 또는 None). 30 초 지나면 뒤에서 다시 찾음."""
        if not self.accts:
            return {"found": [], "busy": False}
        got = self.accts.found()
        mine = self._dirs()
        return {"found": [dict(x, added=mine.get(_norm(x["dir"]))) for x in got["found"]], "busy": got["busy"]}

    def _dirs(self):
        """폴더 (normcase) → 그 폴더를 쓰는 클로드 어댑터 key."""
        return {_norm(a.claude_dir()): k for k, a in self._claudes() if hasattr(a, "claude_dir") and a.claude_dir()}

    # ---- 바꾸기 ----

    def pair(self, d):
        name, ssid, pw = d.get("name"), d.get("ssid") or "", d.get("pw") or ""
        if not all(isinstance(x, str) for x in (name, ssid, pw)):
            raise ValueError("본문 모양")
        name, ssid = name.strip(), ssid.strip()
        if len(name) > NAME_N or len(ssid.encode("utf-8")) > SSID_B or len(pw) > PW_N:
            return 400, {"error": "이름 %d 자 · 와이파이 이름 %d 바이트 · 비밀번호 %d 자까지예요" % (NAME_N, SSID_B, PW_N)}
        ssid = ssid or pair.current_ssid()
        try:
            token = pair.add(self.gdir, name, wait_s=pair.QR_WAIT_S)
        except ValueError as e:
            return 409, {"error": str(e)}
        try:
            svg = qr_svg(pair.qr_text(self._c("mdns"), self._c("host"), self._c("port"), token,
                                      self._c("fingerprint"), ssid, pw))
        except Exception:
            pair.remove(self.gdir, name)               # 그림을 못 만들면 키도 버림 (찍을 수 없는 키가 남지 않게)
            raise
        log.info("짝 키를 만들었어요: %s", name)
        return 200, {"svg": svg, "expires_s": QR_S, "name": name, "ssid": ssid}

    def unpair(self, d):
        name = d.get("name")
        if not isinstance(name, str):
            raise ValueError("본문 모양")
        if not pair.remove(self.gdir, name):
            return 404, {"error": "그런 기기 없어요: %s" % name}
        log.info("기기를 끊었어요: %s", name)
        return 200, {"ok": True}

    def pick(self, d):
        sid, on, key = d.get("id"), d.get("on"), d.get("agent", "claude")   # agent 없음 = 옛 화면 (기본 계정)
        if not gate.ok_id(sid) or not isinstance(on, bool) or not isinstance(key, str):
            raise ValueError("본문 모양")
        a = self.brain.agents.get(key)
        if a is None or not hasattr(a, "pick"):
            return 404, {"error": "세션을 고를 수 없어요"}
        if not a.pick(sid, on):                        # 참 = 됨, 거짓 = 기록 없음 · 뇌가 연 세션 · 이미 가득 (id 이상 = ValueError)
            f = getattr(a, "pick_why", None)
            return 409, {"error": f(sid) if f else "이 세션은 고를 수 없어요"}
        return 200, {"ok": True}

    def auto_sessions(self, d):
        """하루 안에 쓴 세션을 고르지 않아도 기기에 (1.6.2) 켜기 · 끄기."""
        on = d.get("on")
        if not isinstance(on, bool):
            raise ValueError("본문 모양")
        self.cfg.set("auto_sessions", on)
        return 200, {"ok": True}

    def gemini(self, d):
        on, agree = d.get("on"), d.get("agree", False)
        if not isinstance(on, bool) or not isinstance(agree, bool):
            raise ValueError("본문 모양")
        if on and not agree:
            return 400, {"error": "경고를 읽고 동의해야 켜져요"}
        if on:
            self.cfg.set_agent("gemini", consent=True)   # consent.gemini_on 의 y 와 같은 효과
        else:
            consent.gemini_off(self.cfg)
        log.info("제미나이 동의: %s", "켬" if on else "끔")
        return 200, {"ok": True}

    def allow_all(self, d):
        on = d.get("on")
        if not isinstance(on, bool):
            raise ValueError("본문 모양")
        self.mem.allow_all = on
        log.info("다 허용: %s", "켬" if on else "끔")
        return 200, {"ok": True}

    def recheck(self, d):
        self.doctor(again=True)
        if self.accts:
            self.accts.found(again=True)
        return 200, {"ok": True}

    # ---- 계정 (1.2) ----

    def account_add(self, d):
        path, name = d.get("dir"), d.get("name", "")
        if not isinstance(path, str) or not isinstance(name, str):
            raise ValueError("본문 모양")
        name = " ".join(name.split())
        if len(name) > ACCT_N:
            return 400, {"error": "계정 이름은 %d 자까지예요" % ACCT_N}
        if not self.accts or not self.accts.make:
            return 404, {"error": "계정을 더할 수 없어요"}
        with self._alk:
            x = next((x for x in self.accts.found()["found"] if _norm(x["dir"]) == _norm(path)), None)
            if x is None:                              # 찾은 폴더만 (아무 경로나 안 받음)
                return 409, {"error": "찾은 계정 폴더가 아니에요 (다시 찾기 뒤에 골라 주세요)"}
            if _norm(x["dir"]) in self._dirs():
                return 409, {"error": "이미 더한 계정이에요"}
            return 200, {"ok": True, "key": self._acct_new(x["dir"], name or x["label"])}

    def _acct_new(self, d, name):
        """폴더 d 를 새 계정으로 (_alk 안에서만 부름) → key."""
        key = accounts.next_key(self.cfg, self.accts.used)
        self.cfg.set_agent(key, on=True, name=name, dir=str(d))
        try:
            a = self.accts.make(key)
        except Exception:
            self.cfg.del_agent(key)
            raise
        self.brain.add_agent(a)
        log.info("클로드 계정을 더했어요: %s (%s)", key, accounts.label(d))
        return key

    def login_start(self, d):
        key, name = d.get("key", ""), d.get("name", "")
        if not isinstance(key, str) or not isinstance(name, str):
            raise ValueError("본문 모양")
        name = " ".join(name.split())
        if len(name) > ACCT_N:
            return 400, {"error": "계정 이름은 %d 자까지예요" % ACCT_N}
        if key:
            a = self.brain.agents.get(key)
            if a is None or _kind(key, a) != "claude" or not self.accts:
                return 404, {"error": "그런 계정 없어요"}
            path, name = a.claude_dir(), self._acct_name(key, a)
            path.mkdir(parents=True, exist_ok=True)
        else:
            if not self.accts or not self.accts.make:
                return 404, {"error": "계정을 더할 수 없어요"}
            self.signin.stop()                         # 그만둔 새 계정 폴더를 먼저 치움 (번호가 안 밀리게)
            path = self.accts.new_dir()
            name = name or "계정 %d" % (len(self._claudes()) + 1)
        if not self.signin.start(path, accounts.login_env(path), key=key, name=name, made=not key):
            return 502, {"error": "클로드 로그인 주소를 못 받았어요 · PC 의 클로드 코드가 옛 판이면 claude update 뒤에 다시"}
        return 200, {"ok": True, "login": self.signin.state()}

    def login_code(self, d):
        code = d.get("code")
        if not isinstance(code, str):
            raise ValueError("본문 모양")
        how, who = self.signin.send(code)
        if how != "ok":
            return (409 if how in ("gone", "busy") else 400), {"error": LOGIN_ERR[how]}
        path, key = who["dir"], who["key"]
        got = accounts.check(path, self.accts.exe(), self.accts.run)
        self.accts.note(path, got)
        if not key:
            with self._alk:
                key = self._acct_new(path, who["name"])
        mail = (got.get("email") or "").lower()
        same = next((self._acct_name(k, a) for k, a in self._claudes() if mail and k != key
                     and ((self.accts.info(a.claude_dir()) or {}).get("email") or "").lower() == mail), None)
        return 200, {"ok": True, "key": key, "email": got.get("email"), "plan": got.get("plan"), "same": same}

    def login_stop(self, d):
        self.signin.stop()
        return 200, {"ok": True}

    def _acct_name(self, key, a):
        return str(getattr(a, "name", "") or "") or ("메인" if key == "claude" else key)

    def account_remove(self, d):
        key = d.get("key")
        if not isinstance(key, str):
            raise ValueError("본문 모양")
        if key == "claude":
            return 400, {"error": "기본 계정은 뺄 수 없어요 (끄기만)"}
        with self._alk:
            if not accounts.ACCT_RE.match(key) or key not in (self.cfg.get("agents") or {}):
                return 404, {"error": "그런 계정 없어요"}
            self.cfg.del_agent(key)
            if self.cfg.get("new_agent") == key:
                self.cfg.set("new_agent", "claude")
            self.brain.drop_agent(key)
        log.info("클로드 계정을 뺐어요: %s", key)
        return 200, {"ok": True}

    def account(self, d):
        key, name = d.get("key"), d.get("name")
        if not isinstance(key, str) or not isinstance(name, str):
            raise ValueError("본문 모양")
        name = " ".join(name.split())
        if len(name) > ACCT_N:
            return 400, {"error": "계정 이름은 %d 자까지예요" % ACCT_N}
        a = self.brain.agents.get(key)
        if a is None or _kind(key, a) != "claude":
            return 404, {"error": "그런 계정 없어요"}
        self.cfg.set_agent(key, name=name)
        a.name = name
        return 200, {"ok": True}

    def agent(self, d):
        key, on = d.get("key"), d.get("on")
        if not isinstance(key, str) or not isinstance(on, bool):
            raise ValueError("본문 모양")
        if key not in self.brain.agents:
            return 404, {"error": "그런 AI 없어요"}
        if key == "gemini" and on and not self.cfg.agent("gemini").get("consent"):   # 동의 규칙 그대로
            return 400, {"error": "경고를 읽고 동의해야 켜져요"}
        self.cfg.set_agent(key, on=on)
        log.info("AI %s: %s", key, "켬" if on else "끔")
        return 200, {"ok": True}

    def new_agent(self, d):
        key = d.get("key")
        if not isinstance(key, str):
            raise ValueError("본문 모양")
        if key not in self.brain.agents:
            return 404, {"error": "그런 AI 없어요"}
        self.cfg.set("new_agent", key)
        return 200, {"ok": True}

    def rename(self, d):
        key, sid, title = d.get("agent"), d.get("id"), d.get("title")
        if not all(isinstance(x, str) for x in (key, sid, title)) or not LOCAL_ID.match(sid) or ".." in sid:
            raise ValueError("본문 모양")
        title = " ".join(title.split())
        if len(title) > titles.TITLE_N:
            return 400, {"error": "이름은 %d 자까지예요" % titles.TITLE_N}
        t = getattr(self.brain, "titles", None)
        if t is None or key not in self.brain.agents:
            return 404, {"error": "이름을 바꿀 수 없어요"}
        t.set("%s:%s" % (key, sid), title)
        return 200, {"ok": True}

    def color(self, d):
        """세션 색 바꾸기 (1.6.28)."""
        key, sid, color = d.get("agent"), d.get("id"), d.get("color")
        if not all(isinstance(x, str) for x in (key, sid, color)) or not LOCAL_ID.match(sid) or ".." in sid or color not in colors.KEYS:
            raise ValueError("본문 모양")
        cs = getattr(self.brain, "colors", None)
        if cs is None or key not in self.brain.agents:
            return 404, {"error": "색을 바꿀 수 없어요"}
        cs.set("%s:%s" % (key, sid), color)
        return 200, {"ok": True}

    def hide(self, d):
        """첫 화면 세션 목록에서 숨기기 · 다시 보이기 (기록 · 직접 켠 것은 그대로, 저절로 뜬 것은 기기에서도 빠짐)."""
        key, sid, on = d.get("agent"), d.get("id"), d.get("on")
        if not isinstance(key, str) or not isinstance(sid, str) or not isinstance(on, bool) or not LOCAL_ID.match(sid) or ".." in sid:
            raise ValueError("본문 모양")
        if key not in self.brain.agents:
            return 404, {"error": "그런 AI 없어요"}
        k = "%s:%s" % (key, sid)
        cur = [x for x in (self.cfg.get("hidden_sessions") or []) if isinstance(x, str) and x != k]
        if on:
            cur.append(k)
        self.cfg.set("hidden_sessions", cur[-HIDE_MAX:])
        return 200, {"ok": True}

    def push_sub(self, d):
        """폰 알림 켜기: 브라우저 구독 저장."""
        if not self.push:
            return 409, {"ok": False, "error": "이 판은 폰 알림이 없어요"}
        ph = d.get("phone")                             # 폰 브라우저인지 (1.6.15, 옛 화면은 안 보냄)
        err = self.push.add(d.get("sub"), ph if isinstance(ph, bool) else None)
        return (400, {"ok": False, "error": err}) if err else (200, {"ok": True, "n": len(self.push.subs())})

    def push_off(self, d):
        end = d.get("endpoint")
        n = self.push.remove(end) if self.push and isinstance(end, str) else 0
        return 200, {"ok": True, "removed": n}

    def push_pin(self, d):
        """홈 화면 앱 로그인 숫자 하나 (로그인된 화면만 부름). 앱 잠금 화면에 넣으면 /open 이 쿠키를 줌."""
        now = self.clock()
        with self._lk:
            self._pins = {p: t for p, t in self._pins.items() if t > now}
            while len(self._pins) >= PIN_MAX:
                self._pins.pop(next(iter(self._pins)))
            pin = "%08d" % secrets.randbelow(10 ** 8)
            self._pins[pin] = now + PIN_S
            self._pin_bad = 0
        log.info("앱 로그인 숫자를 만들었어요")
        return 200, {"ok": True, "pin": pin, "expires_s": PIN_S}

    def push_login(self):
        """잠금 화면 「폰 알림으로 들어가기」 (1.4.27): 알림을 켠 폰에만 로그인 숫자 + 그 숫자로 들어가는 주소가 든 알림.
        키 없이 부르지만 숫자는 알림을 켠 폰 (= 한 번 들어왔던 홈 화면 앱) 에만 감 → 남이 눌러도 내 폰만 울림."""
        subs = self.push.subs() if self.push else []
        if not subs:
            return 409, {"ok": False, "error": "알림을 켠 폰이 없어요 · PC 웹앱의 「폰에서 열기」 QR 로 들어와 주세요 (아이폰 홈 화면 앱 = 사파리에서 알림 → 「앱 로그인 숫자 받기」)"}
        now = self.clock()
        with self._lk:
            if now - self._login_at < LOGIN_GAP_S:
                return 429, {"ok": False, "error": "방금 보냈어요 · 폰 알림을 확인해 주세요"}
            self._login_at = now
        pin = self.push_pin({})[1]["pin"]
        obj = {"t": "Collo 로그인", "b": "누르면 바로 들어가요 · 숫자 %s (3 분)" % pin, "sid": "login",
               "u": "/open?k=%s&to=device" % pin}
        threading.Thread(target=lambda: [self.push.send(s, obj) for s in subs], name="hermes-login", daemon=True).start()
        log.info("폰 알림으로 로그인 숫자를 보냈어요")
        return 200, {"ok": True, "n": len(subs)}

    def pin_ok(self, k):
        """8 자리 숫자가 살아 있으면 참 (한 번 쓰면 버림). 틀린 숫자가 PIN_BAD_MAX 번이면 살아 있는 숫자도 다 버림."""
        if not re.fullmatch(r"[0-9]{8}", k or ""):
            return False
        with self._lk:
            t = self._pins.pop(k, None)
            if t is not None and t > self.clock():
                return True
            self._pin_bad += 1
            if self._pin_bad >= PIN_BAD_MAX:
                self._pins.clear()
            return False

    def push_test(self, d):
        """켠 폰 모두에 시험 알림 → 푸시 서버 답 코드 (201 = 받음, 0 = 못 붙음)."""
        if not self.push or not (self.push.subs() or self.push._waiting):
            return 409, {"ok": False, "error": "알림을 켠 폰이 없어요"}
        return 200, {"ok": True, "sent": self.push.test()}

    def pc_sessions(self):
        """가상 기기 옆 칸 「세션 더하기」: 아직 기기에 안 보이는 PC 세션 (숨긴 것 빼고) 최근 순."""
        keep = ("agent", "id", "title", "name", "cwd", "mtime", "state")
        rows = [r for r in self.sessions() if not r.get("picked") and not r.get("hidden")]
        rows.sort(key=lambda r: -(r.get("mtime") or 0))
        kind = lambda k: getattr(self.brain.agents.get(k), "kind", "") or "claude"
        return {"sessions": [dict({k: r.get(k) for k in keep}, kind=kind(r.get("agent"))) for r in rows]}

    # ---- 받아쓰기 · 게임 (1.3) ----

    def stt_key(self, d):
        """제미나이 키 저장 ("" = 지움). 원문은 다시 안 돌려주고 로그에도 안 남김."""
        k = d.get("key")
        if not isinstance(k, str):
            raise ValueError("본문 모양")
        try:
            stt.save_key(k.strip())
        except ValueError:
            return 400, {"ok": False, "error": "키 모양이 이상해요 (영문 · 숫자 · - _ 20~200 자)"}
        log.info("받아쓰기 키를 %s", "지웠어요" if not k.strip() else "바꿨어요")
        return 200, {"ok": True, "stt": stt.state(self.cfg)}

    def stt_check(self, d):
        """지금 키로 모델 하나 읽기 (네트워크)."""
        try:
            stt.check(self.cfg)
        except stt.SttError as e:
            return e.code, {"ok": False, "error": str(e)}
        return 200, {"ok": True, "error": None}

    def rec_watch(self, d):
        """폰 녹음 저절로 받기 {on, dir} (1.6.7)."""
        return self.apps.phone.set(d)

    def recs_open(self, d):
        return self.apps.recs_open()

    def net_open(self, d):
        """이 PC 의 윈도우 네트워크 설정을 엶 (공용 → 개인은 사람이 바꿈, 1.6.8)."""
        if self.opener is None:
            return 409, {"ok": False, "error": "윈도우 설정을 열 수 없어요 (윈도우만)"}
        self.opener("ms-settings:network")
        return 200, {"ok": True}

    def games_open(self, d):
        return self.apps.games_open()

    # ---- 받은 말 연결 (1.6.0) ----

    def _link(self, name, f, *a):
        ln = self.links.get(name)
        if ln is None:
            return 404, {"ok": False, "error": "이 판엔 없어요"}
        err = getattr(ln, f)(*a)
        log.info("%s 연결 %s%s", "텔레" if name == "tg" else "메일", f, " 실패" if err else "")   # 값 · 오류 글은 안 남김
        return (400 if err else 200), {"ok": not err, "error": err or None, name: ln.state()}

    def _strs(self, d, *keys):
        if not all(isinstance(d.get(k, ""), (str, int)) and not isinstance(d.get(k, ""), bool) for k in keys):
            raise ValueError("본문 모양")
        return [str(d.get(k, "")) for k in keys]

    def tg_start(self, d):
        return self._link("tg", "start", *self._strs(d, "api_id", "api_hash", "phone"))

    def tg_code(self, d):
        return self._link("tg", "code", *self._strs(d, "code"))

    def tg_pw(self, d):
        if not isinstance(d.get("pw"), str):
            raise ValueError("본문 모양")
        return self._link("tg", "password", d["pw"])

    def tg_off(self, d):
        ln = self.links.get("tg")
        if ln is None:
            return 404, {"ok": False, "error": "이 판엔 없어요"}
        ln.logout()
        return 200, {"ok": True, "error": None, "tg": ln.state()}

    def mail_set(self, d):
        self._strs(d, "preset", "imap", "imap_port", "smtp", "smtp_port", "addr", "pw")
        return self._link("mail", "connect", d)

    def mail_off(self, d):
        ln = self.links.get("mail")
        if ln is None:
            return 404, {"ok": False, "error": "이 판엔 없어요"}
        ln.disconnect()
        return 200, {"ok": True, "error": None, "mail": ln.state()}

    def key_new(self, h, port):
        """웹 키 새로: 파일을 먼저 바꾸고 (실패하면 옛 키 그대로) 메모리 키 · 이 브라우저 쿠키를 바꿈.
        다른 브라우저 · 폰은 401 → hermes open (--url) 로 다시. 폰 QR 한 번용 코드 · 폰 알림 구독도 버림
        (1.6.15: 남겨 두면 잃어버린 폰이 「폰 알림으로 들어가기」 로 다시 들어옴). 키는 로그에 안 남김."""
        if self.push:
            self.push.clear()                          # 먼저: 못 지우면 여기서 멈춤 = 키도 그대로 (반만 끊긴 채로 안 둠)
        k = secrets.token_urlsafe(32)
        write_atomic(data_dir() / "web.key", k)
        with self._lk:
            self.key = k.encode("utf-8")
            self._codes, self._pins = {}, {}              # 폰 QR 코드 · 앱 로그인 숫자도 버림
        log.info("웹 키를 새로 만들었어요")
        cookie = "hermes_web_%d=%s; HttpOnly; SameSite=Strict; Path=/; Max-Age=%d" % (port, k, COOKIE_S)
        return self.send(h, 200, json.dumps({"ok": True}).encode("utf-8"), "application/json; charset=utf-8",
                         (("Set-Cookie", cookie),))

    def phone(self, d, port):
        """폰용 QR: 60 초 · 한 번용 새 코드가 든 /open 주소 (SSH 포트 전달로 127.0.0.1:<포트> 가 이 PC 에 닿는 폰)."""
        code = secrets.token_urlsafe(24)
        now = self.clock()
        with self._lk:
            self._codes = {c: t for c, t in self._codes.items() if t > now}
            while len(self._codes) >= PHONE_MAX:
                self._codes.pop(next(iter(self._codes)))
            self._codes[code] = now + QR_S
        try:
            ph = self.phone_hosts()
            svg = qr_svg(("https://%s/open?k=%s" % (ph[0], code)) if ph else "http://127.0.0.1:%d/open?k=%s" % (port, code))
        except Exception:
            with self._lk:
                self._codes.pop(code, None)            # 그림을 못 만들면 코드도 버림
            raise
        log.info("폰 QR 을 만들었어요")
        return 200, {"svg": svg, "expires_s": QR_S, "hint": PHONE_HINT_TS if ph else PHONE_HINT % port, "setup": not ph}   # setup = 폰용 주소가 아직 없음 → 화면이 먼저 하는 법을 보여 줌 (1.6.12)

    def code_ok(self, k):
        """폰 코드가 맞고 60 초 안이면 참. 맞으면 (늦었어도) 바로 버림 = 한 번만."""
        kb = k.encode("utf-8", "replace")
        with self._lk:
            hit = next((c for c in self._codes if hmac.compare_digest(c.encode("utf-8"), kb)), None)
            if hit is None:
                return False
            return self._codes.pop(hit) > self.clock()

    # ---- http ----

    def mine(self, path):
        """웹앱이 받을 경로인가 (나머지는 PC 안 문이 그대로)."""
        p = urllib.parse.urlsplit(path).path
        return (p in FILES or p in VDEV_PATHS or p in ("/open", PUSH_LOGIN) or p.startswith("/web/")
                or p.startswith("/api/web/"))

    def key_ok(self, v):
        return bool(self.key) and hmac.compare_digest(v.encode("utf-8", "replace"), self.key)

    def cookie_ok(self, h, port):
        """쿠키 hermes_web_<포트> 가 웹 키와 같은가."""
        name = "hermes_web_%d" % port
        for part in "; ".join(h.headers.get_all("Cookie") or []).split(";"):
            k, sep, v = part.strip().partition("=")
            if sep and k == name and self.key_ok(v):
                return True
        return False

    def handle(self, h, method):
        """local.Handler 가 넘긴 요청 하나에 답함."""
        h.hermes_took = False                          # 이 요청 본문을 아직 안 읽음 (연결 하나에 요청 여럿)
        try:
            self._handle(h, method)
        except ValueError:                             # json.JSONDecodeError 도 ValueError
            self.out(h, 400, {"error": "요청 모양이 이상해요"})
        except OSError:
            raise                                      # 끊긴 연결 = handle_error
        except Exception:
            log.exception("웹앱 오류")
            self.out(h, 500, {"error": "PC 오류"})

    def _handle(self, h, method):
        port = h.server.server_address[1]
        here = ("127.0.0.1:%d" % port, "localhost:%d" % port) + self.phone_hosts()
        if h.client_address[0] not in LOOPBACK or (h.headers.get("Host") or "").strip().lower() not in here:
            return self.refuse(h, method, "host", "이 PC 에서 http://127.0.0.1:%d 로만 열려요" % port)
        url = urllib.parse.urlsplit(h.path)
        path = url.path
        if path == "/open":                            # 키 → 쿠키, 주소창 · 기록에 키가 안 남게 / 로 넘김
            if method != "GET":
                return self.out(h, 404, {})
            q = urllib.parse.parse_qs(url.query)
            k = q.get("k", [""])[0]
            to = "/device" if q.get("to", [""])[0] == "device" else "/"
            if not (self.key_ok(k) or self.code_ok(k) or self.pin_ok(k)):   # 웹 키 · 폰 QR 한 번용 코드 · 앱 로그인 숫자
                if to == "/device":                    # 홈 화면 앱 잠금 화면에서 넣은 숫자 → 잠금 화면으로 (틀림 표시)
                    return self.send(h, 303, b"", "text/plain; charset=utf-8", (("Location", "/device?pin=bad"),))
                return self.refuse(h, method, "login", LOCKED)
            cookie = "hermes_web_%d=%s; HttpOnly; SameSite=Strict; Path=/; Max-Age=%d" % (port, self.key.decode(), COOKIE_S)
            return self.send(h, 303, b"", "text/plain; charset=utf-8", (("Location", to), ("Set-Cookie", cookie)))
        if path == PUSH_LOGIN:                         # 잠금 화면 (웹 키 없음): 머리말 + 같은 주소 POST 만
            if method != "POST" or h.headers.get("X-Hermes-Web") != "1" or not self.same_origin(h, here):
                return self.out(h, 403, {})
            return self.out(h, *self.push_login())
        dev = path in VDEV_PATHS                       # 가상 기기 = 기기 약속과 같은 주소
        if not dev and not path.startswith("/api/web/"):
            if method != "GET" or path not in FILES:
                return self.out(h, 404, {})
            name, ctype = FILES[path]
            try:
                data = (WEB_DIR / name).read_bytes()
            except FileNotFoundError:                  # 가상 기기 화면이 아직 없는 판
                return self.out(h, 404, {})
            return self.send(h, 200, data, ctype, base=DEV_HEADERS if path in DEV_FILES else HEADERS)
        sound = method == "GET" and path == devapps.SOUND   # <audio> 는 머리말을 못 붙임 → 쿠키 (SameSite=Strict) 만 봄
        if not sound and h.headers.get("X-Hermes-Web") != "1":
            return self.out(h, 403, {})
        if not self.cookie_ok(h, port):
            return self.out(h, 401, {"error": LOCKED})
        if sound:
            code, data, kind, head = self.apps.sound(devapps.query(url.query), h.headers.get("Range"))
            return self.send(h, code, data, kind, head, base=DEV_HEADERS)   # 다른 주소의 화면이 못 끼워 쓰게 (CORP)
        if path in devapps.PATHS:
            return self.vapp(h, method, path, url.query, here)
        if dev:
            return self.vdev(h, method, path, url.query, here)
        what = path[len("/api/web/"):]
        if method == "GET":
            if what == "state":
                return self.out(h, 200, self.state())
            if what == "sessions":
                return self.out(h, 200, {"sessions": self.sessions()})
            if what == "accounts":
                return self.out(h, 200, self.accounts_list())
            if what == "notes" and self.push:
                return self.notes(h, url.query)
            return self.out(h, 404, {})
        if what not in POSTS:
            return self.out(h, 404, {})                # 본문은 안 씀 (작으면 send 가 읽어 버림) · 연결을 닫음
        if not self.same_origin(h, here):
            return self.out(h, 403, {})
        d = self.body(h)
        if what == "key_new":
            return self.key_new(h, port)
        code, obj = self.phone(d, port) if what == "phone" else getattr(self, what)(d)
        self.out(h, code, obj)

    def same_origin(self, h, here):
        ph = self.phone_hosts()
        return (h.headers.get("Origin") or "") in ["https://" + x if x in ph else "http://" + x for x in here]

    def phone_hosts(self):
        """폰용 주소 (hermes phone 이 설정에 적은 테일스케일 이름:포트, 1.6.9). 테일스케일이 이 PC 안에서 넘겨 줌."""
        ph = str(self.cfg.get("phone_host") or "").strip().lower()
        return (ph,) if re.fullmatch(r"[a-z0-9.-]+%s:\d{1,5}" % re.escape(phone.TAILNET), ph) else ()

    def vdev(self, h, method, path, query, here):
        """가상 기기 요청 하나: 기기 문과 같은 코드 · 같은 응답 (오류 모양도 gate 그대로). seen 엔 안 남김."""
        if path in (PC_GET, PC_POST):                  # 옆 칸 「세션 더하기」 (웹 키 쿠키 있는 화면만 옴)
            return self.vpc(h, method, path, here)
        if path == PUSH_GET or path in PUSH_POST:      # 머리 줄 「알림」 (웹 키 쿠키 있는 화면만 옴)
            return self.vpush(h, method, path, here)
        if method == "POST":
            if path not in gate.API_POST:
                return self.out(h, 404, {})            # 본문은 안 씀 (작으면 send 가 읽어 버림) · 연결을 닫음
            if not self.same_origin(h, here):
                return self.out(h, 403, {})
        try:
            if method == "GET":
                code, obj = gate.api_get(self.brain, path, gate.parse_query(query))
                if isinstance(obj, bytes):             # 보기 쪽 그림 (JPEG)
                    return self.send(h, code, obj, "image/jpeg")
                if path == "/api/state" and code == 200:   # 녹음 카드 (기기 문도 1.6.6 부터) · 새 세션 계정 (가상 기기만)
                    f = getattr(self.brain, "full", None) or {}
                    obj = dict(self.apps.with_recs(obj), accts=self.new_accts(),
                               full={r["id"]: f[r["id"]] for r in obj.get("sessions") or [] if r.get("id") in f})
            else:
                d = self.body(h, dev=True)
                where = "panel" if d.get("from") == "panel" else "device"   # 옆 칸 = 위험 명령 허락 안 됨 (1.5.0)
                code, obj = gate.api_post(self.brain, path, d, where)
                if path == "/api/answer":              # 기기 문은 같은 PC 답을 막음 → 웹 키가 있는 여기만 받고 남김
                    b = d.get("behavior")
                    log.info("%s에서 허락 답 %s → %d", VDEV, b if b in ("allow", "deny") else ("객관식" if d.get("answers") else "?"), code)
        except ValueError:                             # json.JSONDecodeError 도 ValueError
            code, obj = gate.BAD
        except OSError:
            raise                                      # 끊긴 연결 = handle_error
        except Exception:
            log.exception("가상 기기 오류")
            code, obj = gate.OOPS
        self.out(h, code, obj)

    def vpc(self, h, method, path, here):
        if (method, path) not in (("GET", PC_GET), ("POST", PC_POST)):
            return self.out(h, 404, {})
        if method == "POST" and not self.same_origin(h, here):
            return self.out(h, 403, {})
        try:
            code, obj = (200, self.pc_sessions()) if method == "GET" else self.pick(self.body(h, dev=True))
        except ValueError:
            code, obj = gate.BAD
        self.out(h, code, obj)

    def notes(self, h, query):
        """폰 앱 (1.6.11): GET /api/web/notes?run=&after=&wait= → {ok, run, next, items: [{n, at, t, b, sid, u}]}.
        알림이 없으면 wait 초 (NOTE_WAIT 까지) 기다렸다 빈 답. 첫 부름은 run 없이."""
        q = {k: v[0] for k, v in urllib.parse.parse_qs(query, keep_blank_values=True).items()}
        run, after, wait = q.get("run", ""), q.get("after", "0"), q.get("wait", "0")
        if len(run) > 64 or not all(re.fullmatch(r"[0-9]{1,12}", x) for x in (after, wait)):
            return self.out(h, 400, {"ok": False, "error": "요청 모양이 이상해요"})
        d = self.push.notes(run, int(after), min(int(wait), NOTE_WAIT))
        if not self.cookie_ok(h, h.server.server_address[1]):       # 기다리는 사이 웹 키가 바뀜 (잃어버린 폰 끊기)
            return self.out(h, 401, {"error": LOCKED})
        self.out(h, 200, dict(d, ok=True))

    def vpush(self, h, method, path, here):
        if (method == "GET") != (path == PUSH_GET) or method not in ("GET", "POST"):
            return self.out(h, 404, {})
        if method == "GET":
            return self.out(h, 200, {"key": self.push.public(), "n": len(self.push.subs())} if self.push else {"key": None, "n": 0})
        if not self.same_origin(h, here):
            return self.out(h, 403, {})
        try:
            d = self.body(h, dev=True)
        except ValueError:
            code, obj = gate.BAD
        else:
            code, obj = getattr(self, "push_" + path.rsplit("/", 1)[1])(d)
        self.out(h, code, obj)

    def vapp(self, h, method, path, query, here):
        """가상 기기 앱 (devapps) 요청 하나. 오류도 늘 JSON, 롬 · 세이브 GET 만 바이트."""
        if path not in (devapps.GET_PATHS | devapps.WEB_GET if method == "GET" else devapps.POST_PATHS if method == "POST" else ()):
            return self.out(h, 404, {})                # 본문은 안 씀 (작으면 send 가 읽어 버림) · 연결을 닫음
        if method == "POST" and not self.same_origin(h, here):
            return self.out(h, 403, {})
        try:
            code, obj = self.apps.route(method, path, query, lambda ctype, limit, empty=False: self.raw(h, ctype, limit, empty),
                                        lambda: self.body(h, dev=True))
        except devapps.BodyError as e:
            code, obj = e.code, {"ok": False, "error": str(e)}
        except ValueError:                             # json.JSONDecodeError 도 ValueError
            code, obj = gate.BAD
        except OSError:
            raise                                      # 끊긴 연결 = handle_error
        except Exception:
            log.exception("가상 기기 앱 오류")
            code, obj = gate.OOPS
        if isinstance(obj, bytes):
            return self.send(h, code, obj, "application/octet-stream")
        self.out(h, code, obj)

    def raw(self, h, ctype, limit, empty=False):
        """이진 본문 (PCM · JPEG · 세이브): Content-Type 이 ctype, 크기 0 < n ≤ limit (empty = 0 도 됨).
        아니면 BodyError (조금 넘치면 읽어 버리고, 아주 크면 안 읽고 닫음)."""
        n = int(h.headers.get("Content-Length") or 0)
        got = (h.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if h.headers.get("Transfer-Encoding") or n < 0:
            raise devapps.BodyError(411, "본문 크기를 알 수 없어요")
        if got != ctype:
            raise devapps.BodyError(415, "본문 종류가 달라요 (%s)" % ctype)      # 작은 본문은 send 가 읽어 버림
        if n > limit or (n == 0 and not empty):
            if limit < n <= limit + DRAIN_MAX:
                self.take(h, n)
            raise devapps.BodyError(413, "너무 크거나 비었어요 (%d 바이트까지)" % limit)
        data = self.take(h, n)
        if len(data) != n:
            raise ValueError("본문이 덜 옴")
        return data

    def take(self, h, n):
        """본문 n 바이트 읽기 (읽었다고 표시 → send 가 다시 안 읽음)."""
        h.hermes_took = True
        return h.rfile.read(n) if n > 0 else b""

    def drain(self, h):
        """안 읽은 채 답하는 본문: 1 MB 이하면 읽어 버림 (윈도우는 안 읽은 채 닫으면 RST 로 답이 사라짐).
        → 못 읽고 남았으면 참 (연결을 닫아야 다음 요청이 안 섞임)."""
        if getattr(h, "hermes_took", True):
            return False
        h.hermes_took = True
        try:
            n = int(h.headers.get("Content-Length") or 0)
        except ValueError:
            return True
        if h.headers.get("Transfer-Encoding") or not 0 <= n <= DRAIN_MAX:
            return True
        if n:
            h.rfile.read(n)
        return False

    def body(self, h, dev=False):
        """JSON 본문 → dict. dev = 가상 기기 (기기 문과 같은 검사: gate.load_body)."""
        if not (h.headers.get("Content-Type") or "").lower().startswith("application/json"):
            raise ValueError("JSON 만")
        n = int(h.headers.get("Content-Length") or 0)
        if n < 0:
            raise ValueError("본문 크기")
        if n > BODY_MAX:
            if n <= DRAIN_MAX:
                self.take(h, n)
            raise ValueError("본문 크기")
        raw = self.take(h, n)
        if dev:
            return gate.load_body(raw)
        d = json.loads(raw or b"{}", parse_constant=_no_const)
        if not isinstance(d, dict):
            raise ValueError("본문 모양")
        return clean_text(d)

    def send(self, h, code, body, ctype, extra=(), base=HEADERS):
        left = self.drain(h)
        h.send_response(code)
        h.send_header("Content-Type", ctype)
        h.send_header("Content-Length", str(len(body)))
        for k, v in base + tuple(extra):
            h.send_header(k, v)
        if code >= 400 or left:
            h.send_header("Connection", "close")
            h.close_connection = True
        h.end_headers()
        h.wfile.write(body)

    def refuse(self, h, method, why, error):
        """403: 브라우저가 연 것이면 안내 화면, 그 밖 (폰 앱 · 화면 속 요청) 은 JSON. why = 폰 앱이 까닭을 가름 (1.6.11)."""
        if method == "GET" and "text/html" in (h.headers.get("Accept") or ""):
            head, lines = PAGES[why]
            page = PAGE % (head, head, "".join("<p>%s</p>" % x for x in lines))
            return self.send(h, 403, page.encode("utf-8"), "text/html; charset=utf-8", base=PAGE_HEADERS)
        self.out(h, 403, {"error": error, "why": why})

    def out(self, h, code, obj):
        self.send(h, code, json.dumps(obj, ensure_ascii=False).encode("utf-8", "replace"),
                  "application/json; charset=utf-8")
