"""PC 안 문: 이 PC 의 허락 도구 (permit_mcp) ↔ 뇌. 3 차 웹앱도 이 문에 얹힙니다.

127.0.0.1 에만 열고, 켤 때마다 바뀌는 키 (머리말 X-Hermes-Local) 를 봅니다.
POST /permit {"id", "tool_name", "input", "cut"?} → permits.ask 결과 (기기 답이 올 때까지 막힘)
  cut = permit_mcp 가 표시 칸을 잘라 보냄 (참 · 거짓)
POST /draft {"sid", "src", "msg_id", "text"} (1.6.0) → msgs.draft → {"ok", "text"} · 오류 = 400 {"ok": false, "error"}
  (msgs 가 없으면 404). 답장 글은 로그에 안 남김.
키 틀림 · 이 PC 밖 = 403, 본문 이상 = 400, 그 밖 경로 = 404. 접속 기록은 남기지 않습니다.
웹앱 (3 차, web = webapp.Web): GET / · /open · /web/<파일> · /api/web/* 는 이 키 대신
  웹앱이 자기 검사 (Host · Origin · 웹 키 쿠키) 후 답함. 4 차 가상 기기 (/device · 기기 약속 /api/state 등) 도 웹앱이.
"""
import hmac
import http.server
import json
import logging
import socketserver
import threading

from .config import clean_text
from .gate import ok_id

log = logging.getLogger("hermes.local")
BODY_MAX = 256 * 1024
DRAIN_MAX = 1024 * 1024            # 이보다 작은 큰 본문은 읽어 버리고 400 (보내는 쪽이 끊김 오류를 안 보게)
LOOPBACK = ("127.0.0.1", "::1")


def _no_const(name):
    raise ValueError("NaN · Infinity 안 받음")


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False             # 답을 기다리는 요청 (최대 5 분) 이 끌 때 막지 않게
    allow_reuse_address = False

    def __init__(self, addr, permits, key, web=None, msgs=None):
        super().__init__(addr, Handler)
        self.permits, self.key, self.web, self.msgs = permits, key.encode("utf-8"), web, msgs

    def server_bind(self):
        # HTTPServer.server_bind 의 getfqdn 은 윈도우에서 몇 초씩 걸릴 수 있어 건너뜀
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def handle_error(self, request, client_address):
        pass                                         # 끊긴 연결 (클로드가 꺼짐 등) 은 조용히


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "hermes"
    sys_version = ""
    timeout = 10

    def log_message(self, fmt, *args):
        pass

    def out(self, code, obj):
        body = json.dumps(obj).encode("ascii")       # ASCII = 입력 속 짝 없는 대리 문자도 그대로 실어 보냄
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if code >= 400:
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()
        self.wfile.write(body)

    def authed(self):
        key = (self.headers.get("X-Hermes-Local") or "").encode("utf-8", "replace")
        if self.client_address[0] not in LOOPBACK or not hmac.compare_digest(key, self.server.key):
            self.out(403, {})
            return False
        return True

    def raw_body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n < 0 or n > BODY_MAX:
            if 0 < n <= DRAIN_MAX:
                self.rfile.read(n)
            raise ValueError("본문 크기")
        d = json.loads(self.rfile.read(n), parse_constant=_no_const)
        if not isinstance(d, dict):
            raise ValueError("본문 모양")
        return d

    def body(self):
        d = self.raw_body()
        if not ok_id(d.get("id")):
            raise ValueError("본문 모양")
        if not isinstance(d.get("tool_name"), str) or not isinstance(d.get("input"), dict):
            raise ValueError("본문 모양")
        if not isinstance(d.get("cut", False), bool):
            raise ValueError("본문 모양")
        return d

    def run(self, f):
        try:
            if self.authed():
                f()
        except ValueError:                           # json.JSONDecodeError 도 ValueError
            self.out(400, {})
        except OSError:
            raise                                    # 끊긴 연결 = handle_error
        except Exception:
            log.exception("PC 안 문 오류")
            self.out(500, {})

    def to_web(self):
        """웹앱 경로면 웹앱이 답함 → 참."""
        w = self.server.web
        if w is None or not w.mine(self.path):
            return False
        w.handle(self, self.command)
        return True

    def do_GET(self):
        if not self.to_web():
            self.run(lambda: self.out(404, {}))

    def do_POST(self):
        if not self.to_web():
            self.run(self._post)

    def _post(self):
        if self.path == "/draft" and self.server.msgs is not None:
            return self.draft()
        if self.path != "/permit":
            return self.out(404, {})                 # 본문은 안 읽고 연결을 닫음
        d = self.body()
        self.out(200, self.server.permits.ask(d["id"], d["tool_name"], d["input"], cut=d.get("cut", False)))


    def draft(self):
        d = clean_text(self.raw_body())
        sid = d.get("sid") or ""
        if not all(isinstance(d.get(k), str) for k in ("src", "msg_id", "text")) or not isinstance(sid, str) \
                or (sid and not ok_id(sid)):
            raise ValueError("본문 모양")
        err, text = self.server.msgs.draft(d["src"], d["msg_id"], d["text"], sid)
        self.out(400, {"ok": False, "error": err}) if err else self.out(200, {"ok": True, "text": text})


def serve(permits, host, port, key, web=None, msgs=None):
    """PC 안 문을 뒤에서 켬 → Server (끌 때 shutdown() · server_close()). web = webapp.Web (없으면 웹앱 없음)."""
    s = Server((host, port), permits, key, web, msgs)
    threading.Thread(target=s.serve_forever, name="hermes-local", daemon=True).start()
    return s
