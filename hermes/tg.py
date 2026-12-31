"""텔레그램 연결 (1.6.0): 사용자 계정 (MTProto, telethon) 으로 받은 말을 뇌 msgs 에 넣고, 답장 · 첨부를 처리.

연결은 PC 웹앱에서만: api_id · api_hash (my.telegram.org) → 전화번호 → 코드 (→ 2 단계 비밀번호).
비밀 = 자료 폴더 tg.json (api_id · api_hash) · tg.session (telethon 로그인 파일). 기기 · 로그 · 응답 · 오류 글에 안 나감.
받기 = 새 메시지 이벤트 (내가 보낸 것 · 채널 글은 뺌). 답장 = 그 방에 원 메시지에 답장 (reply_to).
telethon 은 asyncio → 뒤 스레드 하나에 고리를 돌리고 다른 스레드는 run() 으로 부탁함.
시험은 make (클라이언트 만들기) · errors 를 바꿔 끼움 (진짜 텔레 접속 없음).
"""
import asyncio
import json
import logging
import re
import threading
import time
from pathlib import Path

from . import config
from .config import write_atomic
from .msgs import safe_name

log = logging.getLogger("hermes.tg")
logging.getLogger("telethon").setLevel(logging.WARNING)   # 접속 잡글은 brain.log 에 안 남김
WAIT_S = 30
FETCH_MAX = 50 * 1024 * 1024
API_ID_RE = re.compile(r"^[0-9]{3,12}$")
API_HASH_RE = re.compile(r"^[0-9a-fA-F]{32}$")
PHONE_RE = re.compile(r"^\+?[0-9 \-]{6,20}$")
CODE_RE = re.compile(r"^[0-9]{3,8}$")
NO_LIB = "텔레 부품 (telethon) 이 없어요 · 새 판으로 업데이트하면 다시 깔려요"


def _make(session, api_id, api_hash, loop):
    from telethon import TelegramClient
    return TelegramClient(session, api_id, api_hash, loop=loop)


def _errors():
    """telethon 오류 이름 → 보일 글 (원문 · 번호 · 키는 안 보임)."""
    return {"SessionPasswordNeededError": None,          # 2 단계 비밀번호 단계로
            "PhoneCodeInvalidError": "코드가 틀렸어요", "PhoneCodeExpiredError": "코드가 지났어요 · 처음부터 다시",
            "PasswordHashInvalidError": "비밀번호가 틀렸어요", "PhoneNumberInvalidError": "전화번호가 이상해요",
            "ApiIdInvalidError": "api_id · api_hash 가 틀렸어요", "FloodWaitError": "텔레가 잠시 막았어요 · 나중에 다시",
            "PhoneNumberBannedError": "이 번호는 막혀 있어요"}


class Tg:
    def __init__(self, msgs, data=None, make=None):
        self.msgs = msgs
        self.data = data or config.data_dir
        self.make = make or _make
        self._lk = threading.Lock()
        self.loop = None
        self.client = None
        self.step = "off"                                # off · code · password · on · error
        self.err = ""
        self.who = ""                                    # 붙은 계정 이름 (웹앱에만)
        self._phone, self._hash = "", ""

    # ---- 파일 ----

    def _p(self, name):
        return Path(self.data()) / name

    def _keys(self):
        try:
            d = json.loads(self._p("tg.json").read_text(encoding="utf-8"))
            if API_ID_RE.match(str(d.get("api_id"))) and API_HASH_RE.match(str(d.get("api_hash"))):
                return int(d["api_id"]), str(d["api_hash"])
        except (OSError, ValueError, AttributeError):
            pass
        return None

    def _session(self):
        return str(self._p("tg"))                        # telethon 이 .session 을 붙임

    # ---- 고리 ----

    def _ensure_loop(self):
        with self._lk:
            if self.loop is None:
                self.loop = asyncio.new_event_loop()
                threading.Thread(target=self.loop.run_forever, name="hermes-tg", daemon=True).start()
            return self.loop

    def run(self, coro, timeout=WAIT_S):
        return asyncio.run_coroutine_threadsafe(coro, self._ensure_loop()).result(timeout)

    def _why(self, e):
        name = type(e).__name__
        msg = _errors().get(name)
        if msg:
            return msg
        if isinstance(e, (OSError, asyncio.TimeoutError, TimeoutError)):
            return "텔레에 못 닿았어요"
        return "텔레 오류 (%s)" % name

    # ---- 상태 ----

    def on(self):
        return self.step == "on"

    def state(self):
        """웹앱 화면용 (비밀 없음)."""
        return {"step": self.step, "who": self.who, "error": self.err, "keys": self._keys() is not None}

    def boot(self):
        """뇌가 켤 때: 로그인 파일이 있으면 다시 붙음 (뒤에서)."""
        if self._keys() and self._p("tg.session").exists():
            threading.Thread(target=self._resume, name="hermes-tg-boot", daemon=True).start()

    def _resume(self):
        try:
            self.run(self._connect(), 60)
            if self.run(self.client.is_user_authorized()):
                self.run(self._ready())
            else:
                self.step, self.err = "off", "로그인이 풀렸어요 · 웹앱에서 다시 연결"
        except Exception as e:
            self.step, self.err = "error", self._why(e)
            log.warning("텔레 다시 붙기 실패 (%s)", type(e).__name__)

    async def _connect(self):
        if self.client is None:
            api_id, api_hash = self._keys()
            self.client = self.make(self._session(), api_id, api_hash, asyncio.get_running_loop())
        if not self.client.is_connected():
            await self.client.connect()

    async def _ready(self):
        me = await self.client.get_me()
        self.who = " ".join(x for x in (getattr(me, "first_name", "") or "", getattr(me, "last_name", "") or "") if x)[:40]
        self._listen()
        self.step, self.err = "on", ""
        log.info("텔레 연결됨")

    # ---- 로그인 (웹앱) ----

    def start(self, api_id, api_hash, phone):
        """1 단계: 키 저장 · 코드 보내기 → 오류 글 또는 None (다음 = code)."""
        api_id, api_hash, phone = str(api_id or "").strip(), str(api_hash or "").strip(), str(phone or "").strip()
        if not API_ID_RE.match(api_id) or not API_HASH_RE.match(api_hash):
            return "api_id (숫자) · api_hash (32 자) 모양이 아니에요"
        if not PHONE_RE.match(phone):
            return "전화번호 모양이 아니에요 (+82 10 …)"
        try:
            import telethon  # noqa: F401
        except ImportError:
            if self.make is _make:
                return NO_LIB
        self.stop()
        write_atomic(self._p("tg.json"), json.dumps({"api_id": int(api_id), "api_hash": api_hash}))
        self._phone = phone.replace(" ", "").replace("-", "")
        try:
            self.run(self._connect())
            sent = self.run(self.client.send_code_request(self._phone))
            self._hash = getattr(sent, "phone_code_hash", "") or ""
        except Exception as e:
            self.step, self.err = "error", self._why(e)
            return self.err
        self.step, self.err = "code", ""
        return None

    def code(self, code):
        code = str(code or "").strip().replace(" ", "")
        if self.step != "code" or self.client is None:
            return "먼저 전화번호부터"
        if not CODE_RE.match(code):
            return "코드 모양이 아니에요 (숫자)"
        try:
            self.run(self.client.sign_in(phone=self._phone, code=code, phone_code_hash=self._hash))
        except Exception as e:
            if type(e).__name__ == "SessionPasswordNeededError":
                self.step, self.err = "password", ""
                return None
            self.err = self._why(e)
            return self.err
        return self._done()

    def password(self, pw):
        if self.step != "password" or self.client is None:
            return "비밀번호 단계가 아니에요"
        if not isinstance(pw, str) or not 0 < len(pw) <= 256:
            return "비밀번호를 넣어 주세요"
        try:
            self.run(self.client.sign_in(password=pw))
        except Exception as e:
            self.err = self._why(e)
            return self.err
        return self._done()

    def _done(self):
        try:
            self.run(self._ready())
        except Exception as e:
            self.step, self.err = "error", self._why(e)
            return self.err
        self._phone, self._hash = "", ""
        return None

    def stop(self):
        """연결만 끊음 (로그인 파일은 그대로)."""
        c, self.client = self.client, None
        if c is not None:
            try:
                self.run(c.disconnect(), 10)
            except Exception:
                pass
        self.step, self.who = "off", ""

    def logout(self):
        """끊기 단추: 텔레에서 로그아웃 + 키 · 로그인 파일 지움."""
        c = self.client
        if c is not None:
            try:
                self.run(c.log_out(), 15)
            except Exception:
                log.warning("텔레 로그아웃 실패 (파일만 지움)")
        self.stop()
        for n in ("tg.session", "tg.session-journal", "tg.json"):
            self._p(n).unlink(missing_ok=True)
        self.err = ""
        log.info("텔레 끊음")

    # ---- 받기 ----

    def _listen(self):
        from telethon import events
        self.client.add_event_handler(self._on_new, events.NewMessage(incoming=True))

    async def _on_new(self, ev):
        try:
            item = await self.item(ev)
            if item:
                self.msgs.add(item)
        except Exception as e:
            log.warning("텔레 받은 말 처리 실패 (%s)", type(e).__name__)

    async def item(self, ev):
        """새 메시지 이벤트 → 받은 말 (내 것 · 채널 글 = None)."""
        if getattr(ev, "out", False) or (getattr(ev, "is_channel", False) and not getattr(ev, "is_group", False)):
            return None
        msg = ev.message
        chat = await ev.get_chat()
        sender = await ev.get_sender()
        title = getattr(chat, "title", None) or _person(chat)
        f = getattr(msg, "file", None)
        files = [{"name": getattr(f, "name", None) or "첨부" + (getattr(f, "ext", "") or ""), "size": getattr(f, "size", 0) or 0}] \
            if f is not None and getattr(msg, "media", None) is not None else []
        at = getattr(msg, "date", None)
        return {"id": "tg.%d.%d" % (int(ev.chat_id), int(msg.id)), "src": "tg", "chat": title, "from": _person(sender),
                "text": getattr(msg, "message", "") or "", "at": at.timestamp() if at else time.time(), "files": files,
                "ref": {"chat": int(ev.chat_id), "msg": int(msg.id)}}

    # ---- 답장 · 첨부 ----

    def reply(self, ref, draft, item):
        if not self.on():
            return "텔레 연결이 꺼져 있어요"
        self.run(self.client.send_message(int(ref["chat"]), draft["text"], reply_to=int(ref["msg"])))
        return None

    def fetch(self, ref, item, folder):
        if not self.on():
            return []

        async def go():
            m = await self.client.get_messages(int(ref["chat"]), ids=int(ref["msg"]))
            if m is None or getattr(m, "media", None) is None:
                return []
            f = getattr(m, "file", None)
            if f is not None and (getattr(f, "size", 0) or 0) > FETCH_MAX:
                return []
            Path(folder).mkdir(parents=True, exist_ok=True)
            name = safe_name(item["files"][0]["name"] if item.get("files") else "file")
            p = await self.client.download_media(m, file=str(Path(folder) / name))
            return [p] if p else []
        return self.run(go(), 120)


def _person(x):
    if x is None:
        return ""
    n = " ".join(v for v in (getattr(x, "first_name", "") or "", getattr(x, "last_name", "") or "") if v)
    return n or getattr(x, "title", "") or getattr(x, "username", "") or ""
