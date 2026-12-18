"""PC 안 웹앱 (3 차): 이 PC 의 127.0.0.1 에서만 열리는 설정 화면. local.py (PC 안 문) 에 얹힙니다.

GET  /open?k=<웹 키>                        키가 맞으면 쿠키를 주고 / 로 303 (틀리면 403). hermes open 이 엶
GET  /  · /web/app.js · /web/app.css       화면 (hermes/web 안 정해진 파일만, 키 없이도 줌. web-src 에서 빌드)
GET  /device · /web/device.js · /web/device.css · /web/device-ui.js · /web/device-ui.css   가상 기기 화면 (파일이 없는 판이면 404)
GET  /api/web/state                        상태 한 번에 (device = 가상 기기 화면이 있나)
GET  /api/web/sessions                     PC 클로드 세션 최근 목록 (기기에 보일 것 고르기)
POST /api/web/pair {name, ssid, pw}        짝 키 + QR (SVG 글, 메모리에만)
POST /api/web/unpair {name} · pick {id, on} · gemini {on, agree} · allow_all {on} · recheck
가상 기기 (4 차): 기기 약속과 같은 주소 GET /api/state · /api/session · /api/settings ·
  POST /api/tell · /api/new · /api/stop · /api/answer · /api/settings → 기기 문과 같은 코드 (gate.api_get · api_post).
  기기 목록 · seen 엔 안 남김. 허락 답은 같은 PC 라도 받음 (웹 키가 있어야 하니) → 로그에 「가상 기기에서 허락」.
보안: Host 가 127.0.0.1:<포트> · localhost:<포트> 가 아니면 403 (DNS 리바인딩).
  /api/web/* · 가상 기기 /api/* 는 머리말 X-Hermes-Web: 1, POST 는 Origin 도 같은 주소만 (다른 사이트의 요청 위조).
  + 쿠키 hermes_web_<포트> = 웹 키 (뇌가 켤 때 만들어 자료 폴더 web.key 에 씀 → 이 윈도우 계정만 읽음).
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
import threading
import time
import types
import urllib.parse
from pathlib import Path

from . import __version__, consent, gate, mdns, pair
from .config import clean_text

log = logging.getLogger("hermes.web")
WEB_DIR = Path(__file__).resolve().parent / "web"
FILES = {"/": ("index.html", "text/html; charset=utf-8"),
         "/web/app.js": ("app.js", "text/javascript; charset=utf-8"),
         "/web/app.css": ("app.css", "text/css; charset=utf-8"),
         "/device": ("device.html", "text/html; charset=utf-8"),
         "/web/device.js": ("device.js", "text/javascript; charset=utf-8"),
         "/web/device.css": ("device.css", "text/css; charset=utf-8"),
         "/web/device-ui.js": ("device-ui.js", "text/javascript; charset=utf-8"),
         "/web/device-ui.css": ("device-ui.css", "text/css; charset=utf-8")}
CSP = "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; frame-ancestors 'none'"
HEADERS = (("Cache-Control", "no-store"), ("X-Frame-Options", "DENY"), ("X-Content-Type-Options", "nosniff"),
           ("Content-Security-Policy", CSP), ("Referrer-Policy", "no-referrer"))
# 가상 기기 화면 (/device): 자기 주소 파일만 + 틀에 못 넣음 (허락 단추를 다른 사이트가 덮어 누르게 하지 못하게)
DEV_CSP = "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'"
DEV_HEADERS = tuple((k, DEV_CSP if k == "Content-Security-Policy" else v) for k, v in HEADERS)
VDEV = "가상 기기"
VDEV_PATHS = frozenset(gate.API_GET + gate.API_POST)
LOOPBACK = ("127.0.0.1", "::1")
BODY_MAX = 64 * 1024
DRAIN_MAX = 1024 * 1024            # 이보다 작은 큰 본문은 읽어 버리고 400
QR_S = 60
NAME_N, SSID_B, PW_N = 40, 32, 64  # 기기 이름 글자 · 와이파이 이름 바이트 · 비밀번호 글자
HIST_N = 40
LOCKED = "터미널에서 hermes open 으로 여세요"
GATE_BAD = "gate.json 이 깨졌어요 → 터미널에서 hermes devices"
_RAISE = object()


def _no_const(name):
    raise ValueError("NaN · Infinity 안 받음")


def _thread(f):
    threading.Thread(target=f, name="hermes-web-doctor", daemon=True).start()


def qr_svg(text) -> str:
    """QR → SVG 글 (파일 안 씀). 한글 와이파이 이름도 펌웨어가 UTF-8 로 읽게 인코딩을 못 박음."""
    import segno
    buf = io.BytesIO()
    segno.make(text, error="l", boost_error=False, encoding="utf-8").save(
        buf, kind="svg", border=4, xmldecl=False, omitsize=True, nl=False)
    return buf.getvalue().decode("utf-8")


class Web:
    def __init__(self, brain, cfg, gdir, ctx=None, spawn=None, key=None, mem=None):
        self.brain, self.cfg, self.gdir, self.ctx = brain, cfg, Path(gdir), ctx
        self.key = (key or "").encode("utf-8")        # 웹 키 (없으면 아무도 못 들어옴)
        self.mem = mem if mem is not None else types.SimpleNamespace(allow_all=False)   # cli 가 Permits 와 나눠 씀
        self.spawn = spawn or _thread                  # doctor 를 띄우는 법 (시험은 그 자리에서 부름)
        self._lk = threading.Lock()
        self._doc, self._doc_busy = None, False        # (시각, 줄) · 지금 확인 중
        self._default = {
            "host": self._host, "port": lambda: int(cfg.get("gate_port")), "mdns": mdns.host_name,
            "fingerprint": lambda: gate.fingerprint(self.gdir), "seen": dict,
            "fw": lambda: {"v3": None, "v1": None}, "crash_count": lambda: 0,
            "update": lambda: {"current": __version__, "latest": None, "newer": False}, "doctor": list,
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
        except Exception as e:
            log.exception("doctor 실패")
            lines = [[False, "확인 실패: %s" % str(e)[:80]]]
        finally:
            with self._lk:
                self._doc, self._doc_busy = (time.time(), lines), False

    def state(self):
        agents = []
        for key, a in self.brain.agents.items():
            on = bool(self.cfg.agent(key).get("on"))
            st, fix = self.brain.status(key) if on else ("off", "")
            agents.append({"key": key, "label": getattr(a, "label", "") or key, "on": on, "status": st, "fix": fix})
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
            "gemini": {"on": bool(g.get("on")), "consent": bool(g.get("consent")), "warning": consent.WARNING},
            "fw": self._c("fw", {"v3": None, "v1": None}),
            "crash_count": self._c("crash_count", 0),
            "update": self._c("update", {"current": __version__, "latest": None, "newer": False}),
            "doctor": self.doctor(),
            "device": (WEB_DIR / "device.html").is_file(),      # 가상 기기 화면이 든 판인가 (단추 보이기)
        }

    def _claude(self):
        return self.brain.agents.get("claude")

    def sessions(self):
        """PC 클로드 세션 최근 목록 (어댑터에 history 가 없으면 [])."""
        a = self._claude()
        if a is None or not hasattr(a, "history"):
            return []
        keep = ("id", "title", "cwd", "mtime", "picked", "state")
        return [{k: r.get(k) for k in keep} for r in a.history(limit=HIST_N)]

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
        return 200, {"svg": svg, "expires_s": QR_S, "name": name}

    def unpair(self, d):
        name = d.get("name")
        if not isinstance(name, str):
            raise ValueError("본문 모양")
        if not pair.remove(self.gdir, name):
            return 404, {"error": "그런 기기 없어요: %s" % name}
        log.info("기기를 끊었어요: %s", name)
        return 200, {"ok": True}

    def pick(self, d):
        sid, on = d.get("id"), d.get("on")
        if not gate.ok_id(sid) or not isinstance(on, bool):
            raise ValueError("본문 모양")
        a = self._claude()
        if a is None or not hasattr(a, "pick"):
            return 404, {"error": "세션을 고를 수 없어요"}
        if not a.pick(sid, on):                        # 참 = 됨, 거짓 = 기록 없음 · 뇌가 연 세션 · 이미 가득 (id 이상 = ValueError)
            return 409, {"error": "이 세션은 고를 수 없어요 (기록 없음 · 뇌가 연 세션 · 이미 20 개)"}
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
        return 200, {"ok": True}

    # ---- http ----

    def mine(self, path):
        """웹앱이 받을 경로인가 (나머지는 PC 안 문이 그대로)."""
        p = urllib.parse.urlsplit(path).path
        return (p in FILES or p in VDEV_PATHS or p == "/open" or p.startswith("/web/")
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
        try:
            self._handle(h, method)
        except ValueError:                             # json.JSONDecodeError 도 ValueError
            self.out(h, 400, {"error": "요청 모양이 이상해요"})
        except OSError:
            raise                                      # 끊긴 연결 = handle_error
        except Exception:
            log.exception("웹앱 오류")
            self.out(h, 500, {"error": "뇌 오류"})

    def _handle(self, h, method):
        port = h.server.server_address[1]
        here = ("127.0.0.1:%d" % port, "localhost:%d" % port)
        if h.client_address[0] not in LOOPBACK or (h.headers.get("Host") or "").strip().lower() not in here:
            return self.out(h, 403, {"error": "이 PC 에서 http://127.0.0.1:%d 로만 열려요" % port})
        url = urllib.parse.urlsplit(h.path)
        path = url.path
        if path == "/open":                            # 키 → 쿠키, 주소창 · 기록에 키가 안 남게 / 로 넘김
            if method != "GET":
                return self.out(h, 404, {})
            k = urllib.parse.parse_qs(url.query).get("k", [""])[0]
            if not self.key_ok(k):
                return self.out(h, 403, {"error": LOCKED})
            cookie = "hermes_web_%d=%s; HttpOnly; SameSite=Strict; Path=/" % (port, self.key.decode())
            return self.send(h, 303, b"", "text/plain; charset=utf-8", (("Location", "/"), ("Set-Cookie", cookie)))
        dev = path in VDEV_PATHS                       # 가상 기기 = 기기 약속과 같은 주소
        if not dev and not path.startswith("/api/web/"):
            if method != "GET" or path not in FILES:
                return self.out(h, 404, {})
            name, ctype = FILES[path]
            try:
                data = (WEB_DIR / name).read_bytes()
            except FileNotFoundError:                  # 가상 기기 화면이 아직 없는 판
                return self.out(h, 404, {})
            return self.send(h, 200, data, ctype, base=DEV_HEADERS if path == "/device" else HEADERS)
        if h.headers.get("X-Hermes-Web") != "1":
            return self.out(h, 403, {})
        if not self.cookie_ok(h, port):
            return self.out(h, 401, {"error": LOCKED})
        if dev:
            return self.vdev(h, method, path, url.query, here)
        what = path[len("/api/web/"):]
        if method == "GET":
            if what == "state":
                return self.out(h, 200, self.state())
            if what == "sessions":
                return self.out(h, 200, {"sessions": self.sessions()})
            return self.out(h, 404, {})
        if what not in ("pair", "unpair", "pick", "gemini", "allow_all", "recheck"):
            return self.out(h, 404, {})                # 본문은 안 읽고 연결을 닫음
        if not self.same_origin(h, here):
            return self.out(h, 403, {})
        code, obj = getattr(self, what)(self.body(h))
        self.out(h, code, obj)

    def same_origin(self, h, here):
        return (h.headers.get("Origin") or "") in ["http://" + x for x in here]

    def vdev(self, h, method, path, query, here):
        """가상 기기 요청 하나: 기기 문과 같은 코드 · 같은 응답 (오류 모양도 gate 그대로). seen 엔 안 남김."""
        if method == "POST":
            if path not in gate.API_POST:
                return self.out(h, 404, {})            # 본문은 안 읽고 연결을 닫음
            if not self.same_origin(h, here):
                return self.out(h, 403, {})
        try:
            if method == "GET":
                code, obj = gate.api_get(self.brain, path, gate.parse_query(query))
            else:
                d = self.body(h, dev=True)
                code, obj = gate.api_post(self.brain, path, d)
                if path == "/api/answer":              # 기기 문은 같은 PC 답을 막음 → 웹 키가 있는 여기만 받고 남김
                    b = d.get("behavior")
                    log.info("%s에서 허락 답 %s → %d", VDEV, b if b in ("allow", "deny") else "?", code)
        except ValueError:                             # json.JSONDecodeError 도 ValueError
            code, obj = gate.BAD
        except OSError:
            raise                                      # 끊긴 연결 = handle_error
        except Exception:
            log.exception("가상 기기 오류")
            code, obj = gate.OOPS
        self.out(h, code, obj)

    def body(self, h, dev=False):
        """JSON 본문 → dict. dev = 가상 기기 (기기 문과 같은 검사: gate.load_body)."""
        if not (h.headers.get("Content-Type") or "").lower().startswith("application/json"):
            raise ValueError("JSON 만")
        n = int(h.headers.get("Content-Length") or 0)
        if n < 0:
            raise ValueError("본문 크기")
        if n > BODY_MAX:
            if n <= DRAIN_MAX:
                h.rfile.read(n)
            raise ValueError("본문 크기")
        raw = h.rfile.read(n)
        if dev:
            return gate.load_body(raw)
        d = json.loads(raw or b"{}", parse_constant=_no_const)
        if not isinstance(d, dict):
            raise ValueError("본문 모양")
        return clean_text(d)

    def send(self, h, code, body, ctype, extra=(), base=HEADERS):
        h.send_response(code)
        h.send_header("Content-Type", ctype)
        h.send_header("Content-Length", str(len(body)))
        for k, v in base + tuple(extra):
            h.send_header(k, v)
        if code >= 400:
            h.send_header("Connection", "close")
            h.close_connection = True
        h.end_headers()
        h.wfile.write(body)

    def out(self, h, code, obj):
        self.send(h, code, json.dumps(obj, ensure_ascii=False).encode("utf-8", "replace"),
                  "application/json; charset=utf-8")
