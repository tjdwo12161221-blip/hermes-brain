"""기기 문: 기기 ↔ 뇌. https (자체 인증서) + 기기 토큰 (머리말 X-Hermes-Token).
지금 기기 펌웨어가 관제탑에 쓰는 주소 · JSON 모양 그대로 답합니다 (펌웨어 안 고침).

1 차 주소: GET /api/settings · /api/state · /api/session
           POST /api/answer · /api/tell · /api/new · /api/stop · /api/settings · /api/bell (1.4.23 끝나면 알림)
           GET · POST /api/phrases (1.4.25 자주 쓰는 말) · POST /api/pc/key (1.4.25 발표 리모컨 다음 · 이전)
1.5.0: POST /api/tell · /api/cut {sid, text, cid?} → {ok, how, mid, error[, dup]} · POST /api/outbox/cancel {sid, mid}
1.4 주소: GET /api/view · /api/view/page (답 속 PDF · HTML · 그림 → 쪽 JPEG, viewer.py).
3 차 주소: GET /dev/fw/info · /dev/fw/bin (펌웨어 새 판) · POST /dev/crash (고장 기록) — 관제탑 기기 입구와 같은 계약 (devfw.py).
1.4.23: 기기 앱 길 = 가상 기기와 같은 devapps (brain.devapps) — /api/voice · /api/photo · /api/meet/* (자막 live 포함) ·
       /api/rec · /api/games* (이진 본문 = 경로마다 상한 · 종류 검사). 그 밖 = 404.
1.6.0 받은 말: GET /api/msgs?src=&n= · POST /api/msgs/seen {ids} · /api/msgs/hand {ids, sid, text?, cid?} ·
       /api/drafts/send {id, cid?} (같은 PC · 가상 기기 옆 칸 = 403) · /api/drafts/drop {id}. 뇌에 msgs 가 없으면 404.
4 차: 1 차 주소 처리 (parse_query · load_body · api_get · api_post) 는 웹앱 가상 기기 (webapp.py) 도 같이 부름.
토큰은 기기마다 하나, gate.json 에 해시만 (pair.py). 원문은 QR 이나 device_nvs.csv (USB 굽기용) 에만.
gate.json 이 바뀌면 다시 읽어서 짝 추가 · 끊기가 재시작 없이 듣습니다.
QR 짝 (until 있음) 은 마감 전 첫 연결 때 pair.confirm 으로 확정, 마감 뒤엔 틀린 토큰과 같게 403.
접속 기록 · 말 내용은 남기지 않습니다 (틀린 토큰 · 같은 PC 허락 답만 주소와 함께).
사내망 주소에 묶여 있으면 같은 PC 에서 온 허락 답 (POST /api/answer) 은 403 (같은 PC 의 AI 가 스스로 허용 못 하게).
"""
import base64
import datetime
import hashlib
import hmac
import http.server
import ipaddress
import json
import logging
import math
import re
import socket
import socketserver
import ssl
import threading
import time
import urllib.parse
from pathlib import Path

from . import config, devfw, outbox, pair, viewer
from .config import clean_text, write_atomic

log = logging.getLogger("hermes.gate")
ID_RE = re.compile(r"^[A-Za-z0-9_\-:.]{1,200}$")
FAIL_MAX, FAIL_S = 10, 60          # 같은 주소가 1 분에 10 번 틀리면 1 분 막음
BODY_MAX = 64 * 1024
DRAIN_MAX = 1024 * 1024            # 이보다 작은 큰 본문은 읽어 버리고 400 (보내는 쪽이 끊김 오류를 안 보게)
BUSY_MAX = 16                      # 동시에 처리하는 요청 수
CONN_MAX = 32                      # 동시에 잡고 있는 연결 수 (넘치면 그 연결만 바로 닫음)
IP_CONN_MAX = 8                    # 주소 하나가 동시에 잡는 연결 수 (인증 전에 한 주소가 다 채우지 못하게)
API_GET = ("/api/settings", "/api/state", "/api/session", "/api/view", "/api/view/page", "/api/phrases", "/api/msgs")                         # 기기 약속 (웹앱 가상 기기도 같은 주소)
API_POST = ("/api/answer", "/api/tell", "/api/new", "/api/stop", "/api/settings", "/api/bell", "/api/phrases", "/api/pc/key",
            "/api/cut", "/api/outbox/cancel", "/api/msgs/seen", "/api/msgs/hand", "/api/drafts/send", "/api/drafts/drop")
NOT_HERE = "답장은 기기에서만 보내요"
BAD = 400, {"ok": False, "error": "요청 모양이 이상해요"}
OOPS = 500, {"ok": False, "error": "PC 오류"}


def ok_id(s):
    return isinstance(s, str) and bool(ID_RE.match(s)) and ".." not in s


def _no_const(name):
    raise ValueError("NaN · Infinity 안 받음")          # 기기의 cJSON 이 못 읽음


def _finite(s):
    f = float(s)
    if not math.isfinite(f):                         # 1e999 같은 넘침 = inf
        raise ValueError("숫자 넘침")
    return f


# ── 기기 약속 (/api/*) 처리: 기기 문 (Handler) · 웹앱 가상 기기 (webapp.Web) 가 같이 부름 ──

def parse_query(qs):
    """쿼리 글 → {이름: 값} (값이 하나 · 200 자 이하만, path 는 1000 자). 칸이 8 개 넘으면 ValueError."""
    q = urllib.parse.parse_qs(qs, keep_blank_values=True, max_num_fields=8)
    return {k: v[0] for k, v in q.items() if len(v) == 1 and len(v[0]) <= (1000 if k == "path" else 200)}


def load_body(raw):
    """본문 (JSON 바이트) → dict. 모양이 이상하면 ValueError."""
    d = json.loads(raw or b"{}", parse_constant=_no_const, parse_float=_finite)
    if not isinstance(d, dict):
        raise ValueError("본문 모양")
    d = clean_text(d)                                # 짝 없는 대리 문자 → U+FFFD (저장 · 응답이 안 깨지게)
    for k in ("id", "sid"):
        if k in d and not ok_id(d[k]):
            raise ValueError("id 모양")
    return d


def api_get(brain, path, q):
    """GET 하나 → (코드, JSON 값). q = parse_query 결과. 이상한 요청 = ValueError."""
    if path == "/api/settings":
        return 200, brain.settings()
    if path == "/api/state":
        return 200, brain.state()
    if path == "/api/session":
        sid = q.get("id", "")
        if not ok_id(sid):
            raise ValueError("id 모양")
        n = max(1, min(int(q.get("n") or 1), 30))
        d = brain.session(sid, n)
        return (200, d) if d else (404, {})
    v = getattr(brain, "viewer", None)
    if path == "/api/view" and v:
        sid = q.get("sid", "")
        if not ok_id(sid):
            raise ValueError("sid 모양")
        return v.open(sid, q.get("path", ""), q.get("fit") == "phone")
    if path == "/api/view/page" and v:
        return v.page(*viewer.query_page(q))          # 200 = JPEG bytes
    ph = getattr(brain, "phrases", None)
    if path == "/api/phrases" and ph:                  # 자주 쓰는 말 (1.4.25)
        return 200, ph.get()
    mg = getattr(brain, "msgs", None)
    if path == "/api/msgs" and mg:                     # 받은 말 (1.6.0)
        return 200, mg.listing(q.get("src", ""), int(q.get("n") or 30))
    return 404, {}


def _cid(d):
    cid = d.get("cid")
    if cid is not None and not outbox.ok_cid(cid):
        raise ValueError("cid 모양")
    return cid


def msgs_post(mg, path, d, where):
    """받은 말 · 답장 (1.6.0) → (코드, JSON 값)."""
    if path == "/api/msgs/seen":
        return 200, mg.seen(d.get("ids"))
    if path == "/api/msgs/hand":
        if not ok_id(d.get("sid")):
            raise ValueError("sid 모양")
        return mg.hand(d.get("ids"), d["sid"], str(d.get("text") or ""), cid=_cid(d))
    if not ok_id(d.get("id")):
        raise ValueError("id 모양")
    if path == "/api/drafts/drop":
        return mg.drop_draft(d["id"])
    if where != "device":                              # 가상 기기 옆 칸 = 보내기 안 됨 (위험 허락과 같은 규칙)
        return 403, {"ok": False, "error": NOT_HERE}
    return mg.send_draft(d["id"], cid=_cid(d))


def api_post(brain, path, d, where="device"):
    """POST 하나 → (코드, JSON 값). d = load_body 결과. 같은 PC 허락 답 막기는 부르는 쪽이.
    where = 허락 답이 온 곳 (기기 문 · 가상 기기 화면 = "device", 가상 기기 옆 칸 = "panel")."""
    if path in ("/api/tell", "/api/cut"):
        cid = _cid(d)
        if not hasattr(brain, "send"):                  # 옛 뇌 모양 (시험 · 덧붙이기)
            how, err = brain.tell(d.get("sid") or "", str(d.get("text") or ""))
            return (409 if err else 200), {"ok": not err, "how": how, "error": err}
        return brain.send(d.get("sid") or "", str(d.get("text") or ""), cid=cid, cut=path == "/api/cut")
    if path == "/api/outbox/cancel":
        mid = d.get("mid")
        if not outbox.ok_cid(mid) or not ok_id(d.get("sid")):
            raise ValueError("mid 모양")
        return brain.outbox_cancel(d["sid"], mid)
    if path == "/api/new":
        k = d.get("agent")                             # 옆 칸에서 고른 AI · 계정 (기기는 안 보냄 = 기본)
        err = brain.new(str(d.get("text") or ""), k if isinstance(k, str) and k else None)
        return (409 if err else 200), {"ok": not err, "error": err}
    if path == "/api/stop":
        err = brain.stop(d.get("id") or "")
        return (400 if err else 200), {"ok": not err, "error": err}
    if path == "/api/answer":
        return brain.answer(d, where) if where != "device" else brain.answer(d)
    if path == "/api/settings":
        err = brain.set_settings(d)
        return (400 if err else 200), {"ok": not err, "error": err}
    if path == "/api/bell":                            # 끝나면 알림 (1.4.23)
        sid = d.get("id") or ""
        if not ok_id(sid):
            raise ValueError("id 모양")
        err = brain.set_bell(sid, bool(d.get("on")))
        return (400 if err else 200), {"ok": not err, "error": err}
    ph = getattr(brain, "phrases", None)
    if path == "/api/phrases" and ph:                  # 자주 쓰는 말 더하기 · 빼기 (1.4.25)
        err = ph.edit(d)
        return (400, {"ok": False, "error": err}) if err else (200, ph.get())
    mg = getattr(brain, "msgs", None)
    if path.startswith(("/api/msgs/", "/api/drafts/")) and mg:
        return msgs_post(mg, path, d, where)
    key = getattr(brain, "pc_key", None)
    if path == "/api/pc/key" and key:                  # 발표 리모컨 (1.4.25): 다음 · 이전 쪽만
        err, app = key(str(d.get("key") or ""))
        return (409 if err else 200), {"ok": not err, "app": app, "error": err}
    return 404, {}


def local_ips():
    """이 PC 의 IPv4 주소 전부 (랜카드 · 와이파이 · VPN). 못 읽으면 빈 집합."""
    try:
        import ifaddr                                  # zeroconf 와 같이 깔림 · 랜카드마다 읽음
        return {x.ip for a in ifaddr.get_adapters() for x in a.ips if isinstance(x.ip, str)}
    except Exception:
        try:
            return {x[4][0] for x in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
        except OSError:
            return set()


def _loopback(ip):
    try:
        return ipaddress.ip_address(ip).is_loopback
    except ValueError:
        return False


def lan_ip():
    """이 PC 의 사내망 주소 (패킷은 안 보냄). 못 찾으면 127.0.0.1"""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def ensure_keys(gdir):
    """key.pem · cert.pem 이 없을 때만 새로 만듦 (토큰은 안 만듦)."""
    gdir = Path(gdir)
    if (gdir / "key.pem").exists() and (gdir / "cert.pem").exists():
        return
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    gdir.mkdir(parents=True, exist_ok=True)
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "hermes-gate")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=3650))
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .sign(key, hashes.SHA256()))
    write_atomic(gdir / "key.pem", key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                     serialization.NoEncryption()).decode())
    write_atomic(gdir / "cert.pem", cert.public_bytes(serialization.Encoding.PEM).decode())


def fingerprint(gdir) -> str:
    """인증서 (DER) 의 SHA-256, base64url 패딩 없이 43 자 (QR 의 f=)."""
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization

    cert = x509.load_pem_x509_certificate((Path(gdir) / "cert.pem").read_bytes())
    der = cert.public_bytes(serialization.Encoding.DER)
    return base64.urlsafe_b64encode(hashlib.sha256(der).digest()).rstrip(b"=").decode()


def init(gdir, url_host, port):
    """1 차 호환: 열쇠 (없을 때만) + 기기 「기기」 의 새 토큰 + device_nvs.csv → 토큰 원문 (화면에 찍지 말 것).
    다시 부르면 「기기」 토큰만 새로 (옛 토큰은 끊김, 기기를 다시 구워야 함)."""
    ensure_keys(gdir)
    pair.remove(gdir, pair.OLD_NAME)
    token = pair.add(gdir, pair.OLD_NAME)
    pair.nvs_csv(gdir, token, url_host, port)
    return token


def bind_host(host):
    """"lan" → 이 PC 의 사내망 주소. 못 찾으면 경고 남기고 127.0.0.1."""
    if host != "lan":
        return host
    ip = lan_ip()
    if ip == "127.0.0.1":
        log.warning("사내망 주소를 못 찾아 기기 문을 127.0.0.1 로만 엽니다 (기기가 못 붙어요)")
    return ip


def _sig(p):
    """파일이 바뀌었나 볼 표 (바꿔치기 = 새 파일 번호, 손 편집 = 시각 · 크기). 없으면 None."""
    try:
        st = p.stat()
        return st.st_mtime_ns, st.st_size, st.st_ino
    except OSError:
        return None


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, addr, brain, gdir, fw_dir=None, crash_dir=None):
        super().__init__(addr, Handler)
        gdir = Path(gdir)
        self.brain = brain
        self.gdir = gdir
        self.dirs = {"fw": fw_dir, "crash": crash_dir}   # 안 넘기면 자료 폴더 아래 (쓸 때 정함)
        self.seen = {}                               # 기기 이름 → 마지막으로 토큰이 맞은 시각 (메모리만)
        self.clock = time.time                       # 시험은 바꿔 끼움 (짝 마감 · 틀린 토큰 · seen)
        self.dev_lk = threading.Lock()
        self.dev_sig, self.devs = (), []
        self.devices()
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(str(gdir / "cert.pem"), str(gdir / "key.pem"))
        self.tls = ctx                               # 주소가 바뀌면 새 듣는 소켓도 같은 인증서로 (rebind)
        self.move_lk = threading.Lock()
        # 악수는 요청 스레드에서 (느린 상대가 받기 줄을 막지 않게) → Handler.setup
        self.socket = ctx.wrap_socket(self.socket, server_side=True, do_handshake_on_connect=False)
        self.fails = {}
        self.lk = threading.Lock()
        self.busy = threading.BoundedSemaphore(BUSY_MAX)
        self.conns = threading.BoundedSemaphore(CONN_MAX)
        self.ip_conns, self.held = {}, {}           # 주소별 연결 수 · 연결 → 주소

    def server_bind(self):
        # HTTPServer.server_bind 의 getfqdn 은 윈도우에서 몇 초씩 걸릴 수 있어 건너뜀
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def start(self):
        threading.Thread(target=self.serve_forever, name="hermes-gate", daemon=True).start()

    def rebind(self, ip):
        """듣는 주소만 ip 로 옮김 (1.6.8: PC 주소가 바뀌어도 뇌를 다시 안 켜게). 포트 · 인증서 · 짝 · 이어진 연결은 그대로.
        새 주소를 먼저 잡고 나서 옛것을 닫음 → 못 잡으면 OSError, 옛 주소 그대로."""
        with self.move_lk:
            port = self.server_address[1]
            if ip == self.server_address[0]:
                return
            raw = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                raw.bind((ip, port))
                raw.listen(self.request_queue_size)
                new = self.tls.wrap_socket(raw, server_side=True, do_handshake_on_connect=False)
            except Exception:
                raw.close()
                raise
            self.shutdown()                          # 받기만 멈춤 (요청 스레드는 제 연결로 계속)
            old, self.socket = self.socket, new
            self.server_address = new.getsockname()
            self.server_name, self.server_port = self.server_address[:2]
            try:
                old.close()
            except OSError:
                pass
            self.start()

    def handle_error(self, request, client_address):
        pass                                         # 끊긴 연결 · 틀린 악수는 조용히

    def process_request(self, request, client_address):
        ip = client_address[0]
        with self.lk:
            n = self.ip_conns.get(ip, 0)
            full = n >= IP_CONN_MAX or not self.conns.acquire(blocking=False)
            if not full:
                self.ip_conns[ip] = n + 1
                self.held[request] = ip
        if full:
            self.close_request(request)              # 꽉 참 (전체 · 그 주소) → 이 연결만 바로 닫고 계속 받음
            return
        super().process_request(request, client_address)

    def shutdown_request(self, request):
        try:
            super().shutdown_request(request)
        finally:
            with self.lk:                            # process_request 에서 잡은 자리
                ip = self.held.pop(request, None)
                if ip is not None:
                    n = self.ip_conns.pop(ip, 1) - 1
                    if n > 0:
                        self.ip_conns[ip] = n
            if ip is not None:
                self.conns.release()

    def devices(self):
        """짝 맞춘 기기들 [(이름, 토큰 해시, 첫 연결 마감 또는 None)]. gate.json 이 바뀌었으면 다시 읽음.
        없음 = 아무도 못 들어옴. 깨짐 = 아무도 못 들어옴 (경고). 잠깐 못 읽음 (바꿔치기 중) = 지금 것 그대로."""
        p = self.gdir / "gate.json"
        with self.dev_lk:
            sig = _sig(p)
            if sig != self.dev_sig:
                try:
                    self.devs = [(d["name"], d["sha256"], d.get("until")) for d in pair.load(self.gdir)]
                except ValueError:
                    log.warning("gate.json 이 깨져서 모든 기기를 막아요")
                    self.devs = []
                except OSError:
                    return self.devs                 # 다음에 다시 읽음
                self.dev_sig = sig
            return self.devs

    def seen_copy(self):
        """기기 이름 → 마지막 연결 시각 (time.time()) 사본. 웹앱 「마지막 연결 N분 전」 용."""
        with self.lk:
            return dict(self.seen)

    def data(self, name):
        """펌웨어 (fw) · 고장 기록 (crash) 폴더."""
        d = self.dirs[name]
        return Path(d) if d else config.data_dir() / name


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "hermes"
    sys_version = ""
    timeout = 10

    def setup(self):
        self.request.settimeout(self.timeout)
        self.request.do_handshake()                  # 평문 http · 틀린 악수 = 여기서 끊김 (handle_error 가 조용히)
        super().setup()

    def log_message(self, fmt, *args):
        pass

    def out(self, code, obj, ct="application/json; charset=utf-8"):
        """obj = JSON 으로 쓸 값, 또는 bytes (그대로)."""
        if isinstance(obj, bytes):
            body = obj
        else:
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8", "replace")   # 못 쓰는 글자 하나로 매번 실패하지 않게
        self.send_response(code)
        self.send_header("Content-Type", ct)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if code >= 400:
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()
        self.wfile.write(body)

    def authed(self):
        S, ip, now = self.server, self.client_address[0], self.server.clock()
        with S.lk:
            for k in [k for k, v in S.fails.items() if now - v[-1] > FAIL_S]:
                del S.fails[k]
            locked = len([t for t in S.fails.get(ip, ()) if now - t < FAIL_S]) >= FAIL_MAX
        if locked:
            self.out(429, {})
            return False
        tok = (self.headers.get("X-Hermes-Token") or "").encode("utf-8", "replace")
        h = hashlib.sha256(tok).hexdigest()
        name = until = None
        for n, sha, u in S.devices():                # 하나라도 맞으면 통과 (중간에 멈추지 않음)
            if hmac.compare_digest(h, sha):
                name, until = n, u
        if name is not None and not pair.expired(until, now):
            if until is not None:                    # QR 짝의 첫 연결 = 확정 (확정 못 써도 이번은 받고 다음에 다시)
                try:
                    pair.confirm(S.gdir, name, h)
                except OSError:
                    log.warning("짝 확정을 못 썼어요 (다음 연결 때 다시) %s", ip)
            self.dev = name
            with S.lk:
                S.seen[name] = now
            return True
        with S.lk:
            S.fails.setdefault(ip, []).append(now)
            del S.fails[ip][:-FAIL_MAX]
        log.warning("짝 키 마감 지남 %s" if name is not None else "토큰 틀림 %s", ip)   # 답은 틀린 토큰과 같음
        self.out(403, {})
        return False

    def from_self(self):
        """사내망 주소에 묶여 있는데 보낸 쪽이 이 PC (서버 자신의 주소 · 127.x · 이 PC 의 다른 주소) 면 참.
        루프백에 묶여 있으면 늘 거짓."""
        host, ip = self.server.server_address[0], self.client_address[0]
        return not _loopback(host) and (ip == host or _loopback(ip) or ip in local_ips())

    def query(self):
        u = urllib.parse.urlsplit(self.path)
        return u.path, parse_query(u.query)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n < 0:
            raise ValueError("본문 크기")
        if n > BODY_MAX:
            if n <= DRAIN_MAX:
                self.rfile.read(n)
            raise ValueError("본문 크기")
        return load_body(self.rfile.read(n))

    def run(self, f):
        S = self.server
        if not S.busy.acquire(blocking=False):
            return self.out(503, {})
        try:
            if self.authed():
                f()
        except ValueError:                           # json.JSONDecodeError 도 ValueError
            self.out(*BAD)
        except Exception:
            log.exception("기기 문 오류")
            self.out(*OOPS)
        finally:
            S.busy.release()

    def do_GET(self):
        self.run(self._get)

    def do_POST(self):
        self.run(self._post)

    def _get(self):
        path, q = self.query()
        if self.vapp("GET", path):
            return
        if path in devfw.FW:
            return self.fw(path, devfw.query(urllib.parse.urlsplit(self.path).query, devfw.FW[path]))
        if path == "/api/view":
            q.setdefault("fit", "phone")              # 실물 기기 화면은 늘 좁음 → HTML 은 폰 폭 종이로 (펌웨어 안 고쳐도 됨)
        code, obj = api_get(self.server.brain, path, q)
        apps = getattr(self.server.brain, "devapps", None)
        if path == "/api/state" and code == 200 and apps:   # 녹음 카드 (1.6.6): 펌웨어는 전부터 읽음 · 가상 기기와 같은 목록
            obj = apps.with_recs(obj)
        self.out(code, obj, "image/jpeg") if isinstance(obj, bytes) else self.out(code, obj)

    def _post(self):
        path, _ = self.query()
        if path == "/dev/crash":
            return self.crash()
        if self.vapp("POST", path):
            return
        if path not in API_POST:
            return self.out(404, {})                 # 본문은 안 읽고 연결을 닫음
        if path == "/api/answer" and self.from_self():
            log.warning("같은 PC 에서 온 허락 답을 막았어요 %s", self.client_address[0])
            return self.out(403, {"ok": False, "error": "허락은 기기에서만 할 수 있어요"})
        if path == "/api/drafts/send" and self.from_self():   # 같은 PC 의 AI 가 스스로 보내지 못하게
            log.warning("같은 PC 에서 온 답장 보내기를 막았어요 %s", self.client_address[0])
            return self.out(403, {"ok": False, "error": NOT_HERE})
        self.out(*api_post(self.server.brain, path, self.body()))

    def vapp(self, method, path):
        """기기 앱 길이면 처리하고 참 (말하기 · 사진 · 회의 녹음 · 녹음 카드 · 게임 = 웹앱 가상 기기와 같은 devapps)."""
        from . import devapps                         # 늦게 읽기 (devapps 가 gate 를 읽어서)
        apps = getattr(self.server.brain, "devapps", None)
        if not apps or path not in (devapps.GET_PATHS if method == "GET" else devapps.POST_PATHS):
            return False
        try:
            code, obj = apps.route(method, path, urllib.parse.urlsplit(self.path).query, self.raw, self.body)
        except devapps.BodyError as e:
            code, obj = e.code, {"ok": False, "error": str(e)}
        self.out(code, obj, "application/octet-stream") if isinstance(obj, bytes) else self.out(code, obj)
        return True

    def raw(self, ctype, limit, empty=False):
        """이진 본문: Content-Type 이 ctype, 0 < n ≤ limit (empty = 0 도 됨). 아니면 BodyError (조금 넘치면 읽어 버림)."""
        from .devapps import BodyError
        n = int(self.headers.get("Content-Length") or 0)
        got = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if self.headers.get("Transfer-Encoding") or n < 0:
            raise BodyError(411, "본문 크기를 알 수 없어요")
        if got != ctype or n > limit or (n == 0 and not empty):
            if 0 < n <= limit + DRAIN_MAX:
                self.rfile.read(n)
            raise BodyError(415 if got != ctype else 413, "본문 종류 · 크기가 달라요 (%s, %d 바이트까지)" % (ctype, limit))
        data = self.rfile.read(n) if n else b""
        if len(data) != n:
            raise ValueError("본문이 덜 옴")
        return data

    def fw(self, path, q):
        """info = 지금 올려 둔 판 · bin = 그 판의 조각 (sha 가 지금 판이 아니면 409 → 기기가 처음부터).
        답 코드 · 빈 몸통은 관제탑 기기 입구 그대로 (기기는 조각 크기보다 큰 오류 답이면 코드를 못 읽음)."""
        if q.get("chip") not in devfw.CHIPS:
            raise ValueError("chip")
        c = devfw.fw_load(self.server.data("fw"), q["chip"])
        if not c:
            return self.out(404, b"")
        _, data, info = c
        if path == "/dev/fw/info":
            log.info("펌웨어 판 알림 %s %s %s", self.dev, q["chip"], info["ver"])
            return self.out(200, json.dumps(info).encode())
        if set(q) != {"chip", "sha", "off", "n"}:
            raise ValueError("쿼리")
        off, n = int(q["off"]), int(q["n"])
        if q["sha"] != info["sha256"]:
            return self.out(409, b"")
        if not (0 <= off < len(data) and 1 <= n <= devfw.FW_PIECE):
            raise ValueError("범위")
        self.out(200, data[off:off + n], "application/octet-stream")   # 조각은 로그 안 남김

    def crash(self):
        """고장 기록 한 칸: 몸통 = 날 바이트 (칸마다 상한, Transfer-Encoding 안 받음). 쿼리가 틀리면 몸통은 안 읽고 400."""
        n = int(self.headers.get("Content-Length") or "0")
        q = devfw.query(urllib.parse.urlsplit(self.path).query, devfw.CRASH_Q)
        if (q.get("kind") not in devfw.CRASH or not devfw.CRASH_ID.fullmatch(q.get("id") or "")
                or q.get("chip") not in devfw.CHIPS):
            raise ValueError("쿼리")
        if not 0 <= n <= devfw.CRASH[q["kind"]] or self.headers.get("Transfer-Encoding"):
            return self.out(413, b"")
        body = self.rfile.read(n) if n else b""
        if len(body) != n:
            raise ValueError("몸통이 덜 옴")
        if devfw.crash_save(self.server.data("crash"), q["kind"], q["id"], q["chip"], body, self.dev) == "full":
            return self.out(507, b"")
        log.info("고장 기록 받음 %s %s %s %d", q["id"], q["chip"], q["kind"], len(body))
        self.out(200, b'{"ok": true}')


def serve(brain, gdir, host, port, fw_dir=None, crash_dir=None):
    """기기 문을 뒤에서 켬 → Server (끌 때 shutdown() · server_close()). host "lan" = 사내망 주소.
    fw_dir · crash_dir = 펌웨어 새 판 · 고장 기록 폴더 (안 넘기면 자료 폴더의 fw · crash)."""
    s = Server((bind_host(host), port), brain, gdir, fw_dir, crash_dir)
    s.start()
    return s


LAN_EVERY_S = 15


def lan_step(srv, seen, ip, moved=None):
    """사내망 주소를 한 번 봄 → 다음에 넘길 seen. 같은 새 주소가 두 번 이어 보이면 기기 문을 그리로 옮기고 moved(ip).
    주소가 없을 때 (127.0.0.1 = 와이파이 끊김) 는 그대로 두고 기다림."""
    if not ip or ip == "127.0.0.1" or ip == srv.server_address[0]:
        return None
    if ip != seen:
        return ip
    try:
        srv.rebind(ip)
    except OSError as e:
        log.warning("기기 문을 새 주소로 못 옮김 (다시 해 봄): %s", e)
        return ip
    log.info("PC 주소가 바뀌어 기기 문을 옮김")
    if moved:
        try:
            moved(ip)
        except Exception:
            log.exception("주소 바뀐 뒤 알리기 실패")
    return None


def watch_lan(srv, stop_ev, moved=None, every=LAN_EVERY_S, ip=lan_ip):
    """뒤에서 사내망 주소를 지켜봄 (host "lan" 일 때만 cli 가 켬)."""
    def loop():
        seen = None
        while not stop_ev.wait(every):
            try:
                seen = lan_step(srv, seen, ip(), moved)
            except Exception:
                log.exception("사내망 주소 확인 실패")
    threading.Thread(target=loop, name="hermes-gate-lan", daemon=True).start()
