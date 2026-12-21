"""메일 연결 (1.6.0): IMAP 받은편지함의 새 메일을 뇌 msgs 에 넣고, 답장은 SMTP 로. 표준 imaplib · smtplib · email 만.

연결은 PC 웹앱에서만: IMAP 서버 · SMTP 서버 · 주소 · 앱 비밀번호 (흔한 곳 미리 채움 PRESETS).
비밀 = 자료 폴더 mail.json (web.key 처럼 이 윈도우 계정 폴더 안). 비밀번호는 기기 · 로그 · 응답 · 오류 글에 안 나감.
받기 = 1 분마다 받은편지함 (읽기 전용 열기) 에서 지난번보다 큰 UID. 처음 붙을 때는 그때까지 것은 건너뜀 (새 것만).
답장 = 원 보낸 사람에게 Re: 제목 · In-Reply-To · References. 첨부 = 넘길 때만 받음 (inbox_files).
시험은 imap · smtp (서버 만들기) 를 바꿔 끼움 (진짜 메일 접속 없음).
"""
import email
import email.header
import email.policy
import email.utils
import html
import imaplib
import json
import logging
import re
import smtplib
import ssl
import threading
import time
from email.message import EmailMessage
from pathlib import Path

from . import config
from .config import write_atomic
from .msgs import safe_name

log = logging.getLogger("hermes.mail")
POLL_S = 60
ROUND_N = 20                       # 한 번에 받는 새 메일 수
TIMEOUT_S = 30
FETCH_MAX = 25 * 1024 * 1024
HOST_RE = re.compile(r"^[A-Za-z0-9.\-]{1,200}$")
ADDR_RE = re.compile(r"^[^@\s]{1,100}@[A-Za-z0-9.\-]{1,200}$")
PRESETS = {
    "daum": {"label": "다음", "imap": "imap.daum.net", "imap_port": 993, "smtp": "smtp.daum.net", "smtp_port": 465},
    "naver": {"label": "네이버", "imap": "imap.naver.com", "imap_port": 993, "smtp": "smtp.naver.com", "smtp_port": 465},
    "gmail": {"label": "지메일", "imap": "imap.gmail.com", "imap_port": 993, "smtp": "smtp.gmail.com", "smtp_port": 465},
    "outlook": {"label": "아웃룩", "imap": "outlook.office365.com", "imap_port": 993, "smtp": "smtp.office365.com", "smtp_port": 587},
}


def _imap(host, port):
    return imaplib.IMAP4_SSL(host, port, ssl_context=ssl.create_default_context(), timeout=TIMEOUT_S)


def _smtp(host, port):
    if port == 465:
        return smtplib.SMTP_SSL(host, port, context=ssl.create_default_context(), timeout=TIMEOUT_S)
    s = smtplib.SMTP(host, port, timeout=TIMEOUT_S)
    s.starttls(context=ssl.create_default_context())
    return s


def _dec(v):
    try:
        return str(email.header.make_header(email.header.decode_header(v or "")))
    except Exception:
        return str(v or "")


def _body(msg):
    """본문 글 (text/plain 먼저, 없으면 html 을 글로) · 첨부 [(이름, 크기, 파트)]."""
    plain, rich, files = [], [], []
    for part in msg.walk() if msg.is_multipart() else [msg]:
        if part.is_multipart():
            continue
        name = part.get_filename()
        disp = (part.get_content_disposition() or "").lower()
        if name or disp == "attachment":
            raw = part.get_payload(decode=True) or b""
            files.append((_dec(name) or "첨부", len(raw), part))
            continue
        ct = part.get_content_type()
        if ct not in ("text/plain", "text/html"):
            continue
        try:
            txt = part.get_content()
        except Exception:
            raw = part.get_payload(decode=True) or b""
            txt = raw.decode(part.get_content_charset() or "utf-8", "replace")
        (plain if ct == "text/plain" else rich).append(str(txt))
    if plain:
        text = "\n".join(plain)
    else:
        t = re.sub(r"(?is)<(script|style).*?</\1>", " ", "\n".join(rich))
        t = re.sub(r"(?i)<br\s*/?>|</p>|</div>", "\n", t)
        text = html.unescape(re.sub(r"<[^>]+>", " ", t))
    text = re.sub(r"[ \t]+\n", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip(), files


class Mail:
    def __init__(self, msgs, data=None, imap=None, smtp=None, clock=time.time):
        self.msgs = msgs
        self.data = data or config.data_dir
        self.imap, self.smtp = imap or _imap, smtp or _smtp
        self.clock = clock
        self._lk = threading.Lock()                     # IMAP 하나씩
        self._stop = threading.Event()
        self._thread = None
        self.err = ""

    # ---- 설정 파일 ----

    def _p(self, name):
        return Path(self.data()) / name

    def _cfg(self):
        try:
            d = json.loads(self._p("mail.json").read_text(encoding="utf-8"))
            return d if isinstance(d, dict) and d.get("addr") and d.get("pw") else None
        except (OSError, ValueError):
            return None

    def _mark(self):
        try:
            d = json.loads(self._p("mail_state.json").read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def on(self):
        return self._cfg() is not None

    def state(self):
        """웹앱 화면용 (비밀번호 없음)."""
        c = self._cfg() or {}
        return {"on": bool(c), "addr": c.get("addr", ""), "imap": c.get("imap", ""), "smtp": c.get("smtp", ""),
                "error": self.err, "presets": {k: dict(v) for k, v in PRESETS.items()}}

    # ---- 연결 (웹앱) ----

    def connect(self, d):
        """웹앱 「연결」: 모양 검사 → IMAP · SMTP 로그인 시험 → 저장 · 받기 시작. → 오류 글 또는 None."""
        c = dict(PRESETS.get(str(d.get("preset") or ""), {}))
        for k in ("imap", "smtp"):
            if d.get(k):
                c[k] = str(d[k]).strip()
        for k in ("imap_port", "smtp_port"):
            if d.get(k) not in (None, ""):
                try:
                    c[k] = int(d[k])
                except (TypeError, ValueError):
                    return "포트는 숫자예요"
        c.setdefault("imap_port", 993)
        c.setdefault("smtp_port", 465)
        c.pop("label", None)
        addr, pw = str(d.get("addr") or "").strip(), d.get("pw")
        if not HOST_RE.match(c.get("imap") or "") or not HOST_RE.match(c.get("smtp") or ""):
            return "서버 이름이 이상해요"
        if not all(0 < c[k] < 65536 for k in ("imap_port", "smtp_port")):
            return "포트가 이상해요"
        if not ADDR_RE.match(addr):
            return "메일 주소 모양이 아니에요"
        if not isinstance(pw, str) or not 0 < len(pw.strip()) <= 256:
            return "앱 비밀번호를 넣어 주세요"
        c.update(addr=addr, pw=pw.strip())
        err = self._try(c)
        if err:
            return err
        self.stop()
        write_atomic(self._p("mail.json"), json.dumps(c, ensure_ascii=False))
        self._p("mail_state.json").unlink(missing_ok=True)   # 새 계정 = 지금까지 것은 건너뜀
        self.err = ""
        log.info("메일 연결됨")
        self.boot()
        return None

    def _try(self, c):
        try:
            m = self.imap(c["imap"], c["imap_port"])
            try:
                m.login(c["addr"], c["pw"])
            finally:
                _bye(m)
        except imaplib.IMAP4.error:
            return "받는 서버 (IMAP) 로그인이 안 됐어요 · 주소 · 앱 비밀번호 · IMAP 켜기를 확인"
        except (OSError, ssl.SSLError):
            return "받는 서버 (IMAP) 에 못 닿았어요"
        try:
            s = self.smtp(c["smtp"], c["smtp_port"])
            try:
                s.login(c["addr"], c["pw"])
            finally:
                _quit(s)
        except smtplib.SMTPAuthenticationError:
            return "보내는 서버 (SMTP) 로그인이 안 됐어요 · 앱 비밀번호를 확인"
        except (smtplib.SMTPException, OSError, ssl.SSLError):
            return "보내는 서버 (SMTP) 에 못 닿았어요"
        return None

    def disconnect(self):
        self.stop()
        for n in ("mail.json", "mail_state.json"):
            self._p(n).unlink(missing_ok=True)
        self.err = ""
        log.info("메일 끊음")

    # ---- 받기 ----

    def boot(self):
        if not self.on() or (self._thread and self._thread.is_alive()):
            return
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, args=(self._stop,), name="hermes-mail", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _loop(self, stop):
        while not stop.is_set():
            try:
                self.poll()
            except Exception as e:
                self.err = "메일 받기 실패 (%s)" % type(e).__name__
                log.warning("메일 받기 실패 (%s)", type(e).__name__)
            stop.wait(POLL_S)

    def _open(self, c):
        m = self.imap(c["imap"], c["imap_port"])
        m.login(c["addr"], c["pw"])
        typ, _ = m.select("INBOX", readonly=True)
        if typ != "OK":
            _bye(m)
            raise OSError("INBOX")
        return m

    def poll(self):
        """새 메일을 받아 msgs 에 넣음 → 넣은 수."""
        c = self._cfg()
        if not c:
            return 0
        with self._lk:
            m = self._open(c)
            try:
                uv = _uidvalidity(m)
                mark = self._mark()
                typ, got = m.uid("search", None, "ALL")
                uids = [int(x) for x in (got[0] or b"").split()] if typ == "OK" else []
                if mark.get("uv") != uv:                  # 처음 · 받은편지함이 바뀜 = 지금까지 것은 건너뜀
                    write_atomic(self._p("mail_state.json"), json.dumps({"uv": uv, "last": max(uids or [0])}))
                    self.err = ""
                    return 0
                last = int(mark.get("last") or 0)
                new = [u for u in uids if u > last][:ROUND_N]
                n = 0
                for u in new:
                    typ, data = m.uid("fetch", str(u), "(RFC822)")
                    raw = next((x[1] for x in data or () if isinstance(x, tuple)), None) if typ == "OK" else None
                    if raw and self.msgs.add(self.item(raw, uv, u)):
                        n += 1
                    last = u
                if new:
                    write_atomic(self._p("mail_state.json"), json.dumps({"uv": uv, "last": last}))
                self.err = ""
                return n
            finally:
                _bye(m)

    def item(self, raw, uv, uid):
        msg = email.message_from_bytes(raw, policy=email.policy.default)
        text, files = _body(msg)
        name, addr = email.utils.parseaddr(_dec(msg.get("From")))
        try:
            at = email.utils.parsedate_to_datetime(msg.get("Date")).timestamp()
        except (TypeError, ValueError):
            at = self.clock()
        return {"id": "mail.%d.%d" % (uv, uid), "src": "mail", "chat": "", "from": name or addr, "subject": _dec(msg.get("Subject")),
                "text": text, "at": at, "files": [{"name": f[0], "size": f[1]} for f in files],
                "ref": {"uid": uid, "uv": uv, "addr": addr, "mid": str(msg.get("Message-ID") or ""),
                        "refs": str(msg.get("References") or "")}}

    # ---- 답장 · 첨부 ----

    def reply(self, ref, draft, item):
        c = self._cfg()
        if not c:
            return "메일 연결이 꺼져 있어요"
        if not ADDR_RE.match(ref.get("addr") or ""):
            return "받는 사람 주소를 모르겠어요"
        e = EmailMessage()
        e["From"] = c["addr"]
        e["To"] = ref["addr"]
        e["Subject"] = draft.get("subject") or "Re:"
        if ref.get("mid"):
            e["In-Reply-To"] = ref["mid"]
            e["References"] = (ref.get("refs", "") + " " + ref["mid"]).strip()
        e["Date"] = email.utils.formatdate(localtime=True)
        e["Message-ID"] = email.utils.make_msgid()
        e.set_content(draft["text"])
        try:
            s = self.smtp(c["smtp"], c["smtp_port"])
            try:
                s.login(c["addr"], c["pw"])
                s.send_message(e)
            finally:
                _quit(s)
        except smtplib.SMTPAuthenticationError:
            return "보내는 서버 로그인이 안 됐어요"
        except (smtplib.SMTPException, OSError, ssl.SSLError) as x:
            return "메일 보내기 실패 (%s)" % type(x).__name__
        return None

    def fetch(self, ref, item, folder):
        c = self._cfg()
        if not c:
            return []
        with self._lk:
            m = self._open(c)
            try:
                if _uidvalidity(m) != ref.get("uv"):
                    return []
                typ, data = m.uid("fetch", str(int(ref["uid"])), "(RFC822)")
                raw = next((x[1] for x in data or () if isinstance(x, tuple)), None) if typ == "OK" else None
            finally:
                _bye(m)
        if not raw:
            return []
        _, files = _body(email.message_from_bytes(raw, policy=email.policy.default))
        out = []
        Path(folder).mkdir(parents=True, exist_ok=True)
        for name, size, part in files:
            if size > FETCH_MAX:
                continue
            p = Path(folder) / safe_name(name)
            k = 1
            while p.exists():
                p = Path(folder) / ("%d_%s" % (k, safe_name(name)))
                k += 1
            p.write_bytes(part.get_payload(decode=True) or b"")
            out.append(p)
        return out


def _uidvalidity(m):
    _, d = m.response("UIDVALIDITY")            # select 뒤 서버가 준 값 (꺼내면 사라짐 → select 마다 한 번)
    try:
        return int(d[0]) if d and d[0] else 0
    except (TypeError, ValueError):
        return 0


def _bye(m):
    try:
        m.logout()
    except Exception:
        pass


def _quit(s):
    try:
        s.quit()
    except Exception:
        pass
