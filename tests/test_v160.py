"""1.6.0 뇌 쪽: 받은 말 (텔레 · 메일 가짜) · 넘기기 · 답장 준비 (MCP reply_draft) · 기기에서 보내기 · 비밀이 안 새는지.
진짜 텔레 · 메일 · 제미나이 접속 없음 (클라이언트 · 서버를 가짜로 바꿔 끼움)."""
import email
import email.policy
import imaplib
import json
import logging
import smtplib
import types
from email.message import EmailMessage

import pytest

from hermes import gate, local, mail, msgs, permit_mcp, sessions, tg, webapp
from hermes.config import Config
from hermes.permit import Permits
from tests import test_gate
from tests.test_vdev import WEB_KEY, web_caller

API_HASH = "0123456789abcdef0123456789abcdef"
PHONE = "+82 10 1234 5678"
PW = "app-pw-secret-1234"
TG_PW = "tg-2fa-secret"


class Link:
    """가짜 연결 (msgs 시험용)."""

    def __init__(self, on=True, err=None):
        self.is_on, self.err, self.sent, self.fetched = on, err, [], []

    def on(self):
        return self.is_on

    def reply(self, ref, draft, item):
        self.sent.append((ref, draft["text"], draft.get("subject")))
        return self.err

    def fetch(self, ref, item, folder):
        folder.mkdir(parents=True, exist_ok=True)
        p = folder / item["files"][0]["name"]
        p.write_bytes(b"x")
        self.fetched.append(ref)
        return [p]


class SendBrain:
    def __init__(self):
        self.calls = []

    def send(self, sid, text, files=(), cid=None, cut=False):
        self.calls.append((sid, text, cid))
        if sid == "echo:9":
            return 409, {"ok": False, "how": "error", "mid": None, "error": "없는 세션이에요"}
        return 200, {"ok": True, "how": "sent", "mid": "m1", "error": None}


def tg_item(n=1, chat=-100, text="안녕하세요", files=()):
    return {"id": "tg.%d.%d" % (chat, n), "src": "tg", "chat": "현장 방", "from": "김 대리", "text": text, "at": 1766300000.0,
            "files": list(files), "ref": {"chat": chat, "msg": n}}


def mail_item(uid=7, text="견적 보냅니다"):
    return {"id": "mail.5.%d" % uid, "src": "mail", "chat": "", "from": "박 과장", "subject": "견적서", "text": text,
            "at": 1766300000.0, "files": [], "ref": {"uid": uid, "uv": 5, "addr": "park@example.com", "mid": "<a@x>", "refs": ""}}


@pytest.fixture
def box(tmp_path):
    brain = SendBrain()
    m = msgs.Msgs(brain, data=lambda: tmp_path)
    m.links = {"tg": Link(), "mail": Link()}
    return types.SimpleNamespace(m=m, brain=brain, dir=tmp_path)


# ---- msgs ----

def test_add_list_seen_state_and_reload(box, caplog):
    m = box.m
    with caplog.at_level(logging.DEBUG):
        assert m.add(tg_item(1)) and not m.add(tg_item(1))                        # 같은 말 두 번 = 하나
    assert "안녕하세요" not in caplog.text and "김 대리" not in caplog.text
    assert m.add(tg_item(2, text="x" * 5000)) and m.add(mail_item())
    assert not m.add(dict(tg_item(3), id="mail.1.1")) and not m.add(dict(tg_item(3), id="../x"))
    got = m.listing("tg", 30)
    assert [g["id"] for g in got] == ["tg.-100.2", "tg.-100.1"] and len(got[0]["text"]) == 4000
    assert set(got[0]) == {"id", "src", "chat", "from", "text", "at", "new", "files"}           # ref · sid 는 안 나감
    assert set(m.listing("mail")[0]) == {"id", "src", "chat", "from", "subject", "text", "at", "new", "files"}
    st, drafts = m.state()
    assert st["on"] == ["tg", "mail"] and st["new"] == {"tg": 2, "mail": 1} and drafts == []
    v = st["v"]
    m.seen(["tg.-100.1"])
    assert m.state()[0]["new"] == {"tg": 1, "mail": 1} and m.state()[0]["v"] != v
    m.links["mail"].is_on = False
    assert m.state()[0] == dict(m.state()[0], on=["tg"], new={"tg": 1})                    # 꺼진 쪽은 안 보임
    again = msgs.Msgs(box.brain, data=lambda: box.dir)                                    # 파일에서 다시 읽음
    assert [g["id"] for g in again.listing("tg")] == ["tg.-100.2", "tg.-100.1"]
    with pytest.raises(ValueError):
        m.listing("kakao")
    for bad in ([], ["x"], "tg.1.1", ["tg.1.1"] * 21):
        with pytest.raises(ValueError):
            m.seen(bad)


def test_hand_text_files_and_cid(box):
    m = box.m
    m.add(tg_item(1, files=[{"name": "도면.pdf", "size": 10}]))
    m.add(mail_item())
    code, res = m.hand(["tg.-100.1", "mail.5.7"], "echo:1", " 이거 봐 줘 ", cid="c1")
    assert code == 200 and res["how"] == "sent"
    sid, text, cid = box.brain.calls[0]
    assert sid == "echo:1" and cid == "c1"
    f = (box.dir / "inbox_files" / "tg_-100_1" / "도면.pdf").resolve()
    at = msgs._at(1766300000.0)
    assert text == ("이거 봐 줘\n\n[받은 텔레 · 현장 방 · 김 대리 · %s · id tg.-100.1]\n안녕하세요\n(첨부: %s)\n\n"
                    "[받은 메일 · 박 과장 · 견적서 · %s · id mail.5.7]\n견적 보냅니다\n%s" % (at, f, at, msgs.REPLY_HINT))
    assert m.get("tg.-100.1")["sid"] == "echo:1" and m.state()[0]["new"] == {"tg": 0, "mail": 0}
    assert m.hand(["tg.-100.9"], "echo:1")[0] == 404
    assert m.hand(["mail.5.7"], "echo:9")[1]["error"] == "없는 세션이에요"
    assert m.get("mail.5.7")["sid"] == "echo:1"                                           # 실패는 그대로


def test_hand_long_goes_to_file(box):
    m = box.m
    for i in range(5):
        m.add(tg_item(i + 1, text="가" * 4000))
    m.hand(["tg.-100.%d" % (i + 1) for i in range(5)], "echo:1")
    text = box.brain.calls[0][1]
    assert len(text) < msgs.HAND_N and "길어서 전문은 파일" in text and text.endswith(msgs.REPLY_HINT)
    p = next((box.dir / "inbox_files").glob("hand_*.txt"))
    assert p.read_text(encoding="utf-8").count("가" * 4000) == 5


def test_draft_send_drop(box):
    m = box.m
    m.add(tg_item(1))
    m.add(mail_item())
    m.hand(["mail.5.7"], "claude:abc")
    assert m.draft("tg", "mail.5.7", "x")[0]                                             # src · id 안 맞음
    assert m.draft("tg", "tg.-100.1", "  ")[0] == "보낼 글이 비었어요"
    assert m.draft("tg", "tg.-100.1", "x" * 4001)[0]
    assert m.draft("tg", "tg.-100.8", "x")[0].startswith("없는 받은 말")
    assert m.draft("tg", "tg.-100.1", "네 알겠습니다", "claude:s1") == (None, msgs.WAIT)
    assert m.draft("mail", "mail.5.7", "받았습니다") == (None, msgs.WAIT)
    st, drafts = m.state()
    assert [(d["src"], d["to_label"], d.get("subject"), d["sid"]) for d in drafts] == [
        ("tg", "현장 방", None, "claude:s1"), ("mail", "박 과장", "Re: 견적서", "claude:abc")]   # sid 없으면 넘긴 세션
    assert all(set(d) <= set(msgs.DRAFT_PUB) for d in drafts)
    d1, d2 = drafts
    assert m.send_draft(d1["id"], cid="s-1") == (200, {"ok": True, "error": None})
    assert m.send_draft(d1["id"], cid="s-1") == (200, {"ok": True, "error": None, "dup": True})   # 같은 cid = 한 번만
    assert m.links["tg"].sent == [({"chat": -100, "msg": 1}, "네 알겠습니다", None)]
    assert m.send_draft(d1["id"])[0] == 404
    m.links["mail"].err = "메일 보내기 실패 (SMTPException)"
    assert m.send_draft(d2["id"]) == (502, {"ok": False, "error": "메일 보내기 실패 (SMTPException)"})
    assert [d["id"] for d in m.state()[1]] == [d2["id"]]                                  # 실패 = 남음
    assert msgs.Msgs(box.brain, data=lambda: box.dir).state()[1][0]["id"] == d2["id"]      # 파일에 남음
    assert m.drop_draft(d2["id"])[0] == 200 and m.state()[1] == [] and m.drop_draft(d2["id"])[0] == 404
    m.links["tg"].is_on = False
    assert m.draft("tg", "tg.-100.1", "x")[0] == "텔레 연결이 꺼져 있어요"


# ---- 기기 문 · 가상 기기 ----

class GBrain(test_gate.FakeBrain):
    def __init__(self, m):
        super().__init__()
        self.msgs = m

    def send(self, sid, text, files=(), cid=None, cut=False):
        self.calls.append(("send", sid, text, cid))
        return 200, {"ok": True, "how": "sent", "mid": "m1", "error": None}

    def state(self):
        st = super().state()
        st["msgs"], st["drafts"] = self.msgs.state()
        return st


@pytest.fixture
def doors(tmp_path, box):
    brain = GBrain(box.m)
    box.m.brain = brain
    g = tmp_path / "g"
    token = gate.init(g, "192.0.2.9", 47620)
    srv = gate.serve(brain, g, "127.0.0.1", 0)
    cfg = Config(tmp_path / "c.json")
    w = webapp.Web(brain, cfg, g, types.SimpleNamespace(host=lambda: "192.0.2.9", port=lambda: 47620, doctor=list,
                                                        seen=srv.seen_copy), spawn=lambda f: f(), key=WEB_KEY)
    loc = local.serve(Permits(), "127.0.0.1", 0, "k-local", web=w, msgs=box.m)
    yield types.SimpleNamespace(dev=test_gate.caller(g, srv.server_address[1], token), web=web_caller(loc.server_address[1]),
                                brain=brain, m=box.m, port=loc.server_address[1])
    for s in (srv, loc):
        s.shutdown()
        s.server_close()


def test_device_paths(doors):
    m = doors.m
    m.add(tg_item(1))
    code, st = doors.dev("GET", "/api/state")
    assert code == 200 and st["msgs"]["new"] == {"tg": 1, "mail": 0} and st["drafts"] == []
    assert doors.dev("GET", "/api/msgs?src=tg&n=5")[1][0]["id"] == "tg.-100.1"
    for q in ("src=kakao", "src=tg&n=x"):
        assert doors.dev("GET", "/api/msgs?" + q)[0] == 400
    assert doors.dev("POST", "/api/msgs/seen", {"ids": ["tg.-100.1"]}) == (200, {"ok": True, "error": None})
    code, res = doors.dev("POST", "/api/msgs/hand", {"ids": ["tg.-100.1"], "sid": "echo:1", "text": "봐 줘", "cid": "h-1"})
    assert code == 200 and res["how"] == "sent"
    assert doors.brain.calls[-1][0:2] == ("send", "echo:1") and doors.brain.calls[-1][3] == "h-1"
    for b in ({"ids": ["tg.-100.1"], "sid": "a..b"}, {"ids": ["tg.-100.1"], "sid": "echo:1", "cid": "한"}, {"sid": "echo:1"}):
        assert doors.dev("POST", "/api/msgs/hand", b)[0] == 400
    m.draft("tg", "tg.-100.1", "답장")
    did = doors.dev("GET", "/api/state")[1]["drafts"][0]["id"]
    # 가상 기기 옆 칸 = 403 · 가상 기기 화면 = 됨 (위험 허락과 같은 규칙)
    assert doors.web("POST", "/api/drafts/send", {"id": did, "from": "panel"})[:2] == (403, {"ok": False, "error": gate.NOT_HERE})
    assert doors.dev("POST", "/api/drafts/send", {"id": did, "cid": "s-9"}) == (200, {"ok": True, "error": None})
    assert m.links["tg"].sent[0][1] == "답장"
    m.draft("tg", "tg.-100.1", "또")
    did = m.state()[1][0]["id"]
    assert doors.web("POST", "/api/drafts/send", {"id": did})[:2] == (200, {"ok": True, "error": None})
    m.draft("tg", "tg.-100.1", "빼기")
    did = m.state()[1][0]["id"]
    assert doors.dev("POST", "/api/drafts/drop", {"id": did}) == (200, {"ok": True, "error": None})
    assert doors.dev("POST", "/api/drafts/drop", {"id": "../x"})[0] == 400


def test_no_msgs_brain_gives_404(tmp_path):
    token = gate.init(tmp_path / "g", "192.0.2.9", 47620)
    s = gate.serve(test_gate.FakeBrain(), tmp_path / "g", "127.0.0.1", 0)
    try:
        call = test_gate.caller(tmp_path / "g", s.server_address[1], token)
        assert call("GET", "/api/msgs?src=tg")[0] == 404
        assert call("POST", "/api/drafts/send", {"id": "d00001"})[0] == 404
    finally:
        s.shutdown()
        s.server_close()


def test_brain_state_has_msgs(tmp_path, box):
    from tests.test_sessions import Fake, cfg
    b = sessions.Brain([Fake("aa", rows=[{"id": "1", "title": "t", "state": "done"}])], cfg(tmp_path, aa=True), spawn=lambda f: f())
    assert "msgs" not in b.state()
    b.msgs = box.m
    v = b.state()["v"]
    assert b.state()["msgs"]["on"] == ["tg", "mail"] and b.state()["drafts"] == []
    box.m.add(tg_item(1))
    assert b.state()["v"] != v                                                             # 새 말 = v 바뀜


# ---- MCP reply_draft → PC 안 문 /draft ----

def test_mcp_reply_draft(doors, tmp_path):
    doors.m.add(tg_item(1))
    env = {"HERMES_LOCAL_URL": "http://127.0.0.1:%d" % doors.port, "HERMES_LOCAL_KEY": "k-local", "HERMES_SID": "claude:s1"}
    assert permit_mcp.draft({"src": "tg", "msg_id": "tg.-100.1", "text": "네"}, env) == (True, msgs.WAIT)
    assert doors.m.state()[1][0]["sid"] == "claude:s1"
    assert permit_mcp.draft({"src": "tg", "msg_id": "tg.-100.2", "text": "네"}, env)[0] is False
    assert permit_mcp.draft({"src": "tg", "msg_id": "tg.-100.1", "text": "네"}, dict(env, HERMES_LOCAL_KEY="wrong")) == \
        (False, "뇌가 답장을 못 받았어요 (403)")
    # 환경 변수 없음 (PC 앱 세션에 따로 붙인 MCP) = 자료 폴더 config.json web_port · local.key
    d = tmp_path / "data"
    d.mkdir()
    (d / "config.json").write_text(json.dumps({"web_port": doors.port}), encoding="utf-8")
    (d / "local.key").write_text("k-local", encoding="utf-8")
    assert permit_mcp.link({"HERMES_DATA": str(d)}) == ("http://127.0.0.1:%d" % doors.port, "k-local")
    assert permit_mcp.draft({"src": "tg", "msg_id": "tg.-100.1", "text": "둘"}, {"HERMES_DATA": str(d)}) == (True, msgs.WAIT)
    sent = []
    permit_mcp.handle({"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                       "params": {"name": "reply_draft", "arguments": {"src": "tg", "msg_id": "x", "text": "y"}}},
                      sent.append, env, lambda f: f())
    assert sent[0]["result"]["isError"] is True and sent[0]["result"]["content"][0]["text"]


# ---- 텔레 (가짜 클라이언트) ----

class SessionPasswordNeededError(Exception):
    pass


class PhoneCodeInvalidError(Exception):
    pass


class FakeTg:
    def __init__(self, path, api_id, api_hash, loop):
        self.args, self.conn, self.calls, self.handlers, self.need_pw = (path, api_id, api_hash), False, [], [], True

    def is_connected(self):
        return self.conn

    async def connect(self):
        self.conn = True

    async def disconnect(self):
        self.conn = False

    async def send_code_request(self, phone):
        self.calls.append(("code", phone))
        return types.SimpleNamespace(phone_code_hash="h1")

    async def sign_in(self, phone=None, code=None, phone_code_hash=None, password=None):
        self.calls.append(("sign_in", code, password))
        if code == "00000":
            raise PhoneCodeInvalidError("bad code for " + PHONE)
        if code and self.need_pw:
            raise SessionPasswordNeededError()
        if password and password != TG_PW:
            raise PhoneCodeInvalidError()

    async def get_me(self):
        return types.SimpleNamespace(first_name="가짜", last_name="이름")

    def add_event_handler(self, f, ev):
        self.handlers.append(f)

    async def is_user_authorized(self):
        return True

    async def send_message(self, chat, text, reply_to=None):
        self.calls.append(("send", chat, text, reply_to))

    async def log_out(self):
        self.calls.append(("log_out",))


def ev(out=False, channel=False, group=True, media=None):
    msg = types.SimpleNamespace(id=45, message="공사 일정 바뀜", date=None, media=media,
                                file=types.SimpleNamespace(name="a.jpg", size=99, ext=".jpg"))

    async def chat():
        return types.SimpleNamespace(title="현장 방")

    async def sender():
        return types.SimpleNamespace(first_name="김", last_name="대리")
    return types.SimpleNamespace(out=out, is_channel=channel, is_group=group, message=msg, chat_id=-1001,
                                 get_chat=chat, get_sender=sender)


def test_tg_login_flow_and_no_secret_leak(tmp_path, caplog):
    made = []
    m = msgs.Msgs(SendBrain(), data=lambda: tmp_path)
    t = tg.Tg(m, data=lambda: tmp_path, make=lambda *a: made.append(FakeTg(*a)) or made[-1])
    m.links = {"tg": t}
    with caplog.at_level(logging.DEBUG):
        assert t.start("12", API_HASH, PHONE) and t.start("12345", "zz", PHONE) and t.start("12345", API_HASH, "전화")
        assert t.code("123") == "먼저 전화번호부터"
        assert t.start("12345", API_HASH, PHONE) is None and t.state()["step"] == "code"
        assert made[0].args == (str(tmp_path / "tg"), 12345, API_HASH) and made[0].calls == [("code", "+821012345678")]
        assert t.code("00000") == "코드가 틀렸어요"                                        # 원문 (번호 든 글) 은 안 보임
        assert t.code("12345") is None and t.state()["step"] == "password"
        assert t.password("틀림") == "코드가 틀렸어요"
        assert t.password(TG_PW) is None
        st = t.state()
        assert st == {"step": "on", "who": "가짜 이름", "error": "", "keys": True} and m.on() == ["tg"]
        item = t.run(t.item(ev()))
        assert item["id"] == "tg.-1001.45" and item["chat"] == "현장 방" and item["from"] == "김 대리" and item["files"] == []
        assert t.run(t.item(ev(media=object())))["files"] == [{"name": "a.jpg", "size": 99}]
        assert t.run(t.item(ev(out=True))) is None and t.run(t.item(ev(channel=True, group=False))) is None
        assert t.run(t.item(ev(channel=True, group=True))) is not None                  # 큰 단체방 (메가그룹) 은 받음
        t.run(made[0].handlers[0](ev()))
        assert m.listing("tg")[0]["text"] == "공사 일정 바뀜"
        assert t.reply({"chat": -1001, "msg": 45}, {"text": "네"}, {}) is None
        assert made[0].calls[-1] == ("send", -1001, "네", 45)
        t.logout()
    assert not (tmp_path / "tg.json").exists() and t.state()["step"] == "off" and m.on() == []
    for secret in (API_HASH, PHONE, "1012345678", TG_PW, "공사 일정"):
        assert secret not in caplog.text
        assert secret not in json.dumps(t.state(), ensure_ascii=False)


def test_tg_errors_map(tmp_path):
    t = tg.Tg(msgs.Msgs(SendBrain(), data=lambda: tmp_path))
    assert t._why(PhoneCodeInvalidError(PHONE)) == "코드가 틀렸어요"
    assert t._why(OSError("x")) == "텔레에 못 닿았어요"
    assert t._why(ValueError(API_HASH)) == "텔레 오류 (ValueError)"


# ---- 메일 (가짜 IMAP · SMTP) ----

def raw_mail(subject="견적서", body="안녕하세요\n견적 보냅니다", html=None, attach=None):
    e = EmailMessage()
    e["From"] = "박 과장 <park@example.com>"
    e["To"] = "me@example.com"
    e["Subject"] = subject
    e["Message-ID"] = "<m1@example.com>"
    e["References"] = "<m0@example.com>"
    e["Date"] = "Mon, 21 Dec 2026 10:00:00 +0900"
    if html:
        e.set_content(html, subtype="html")
    else:
        e.set_content(body)
    if attach:
        e.add_attachment(attach, maintype="application", subtype="pdf", filename="견적.pdf")
    return e.as_bytes()


class FakeImap:
    boxes = {}

    def __init__(self, host, port):
        self.host, self.port, self.uv = host, port, 5
        FakeImap.last = self

    def login(self, a, p):
        if p != PW:
            raise imaplib.IMAP4.error("AUTHENTICATIONFAILED " + p)

    def select(self, name, readonly=False):
        assert readonly
        return "OK", [b"1"]

    def response(self, code):
        return code, [str(self.uv).encode()]

    def uid(self, cmd, *a):
        if cmd == "search":
            return "OK", [b" ".join(str(u).encode() for u in sorted(FakeImap.boxes))]
        u = int(a[0])
        return "OK", [(b"%d (RFC822 {1}" % u, FakeImap.boxes[u]), b")"]

    def logout(self):
        pass


class FakeSmtp:
    sent = []

    def __init__(self, host, port):
        self.host, self.port = host, port

    def login(self, a, p):
        if p != PW:
            raise smtplib.SMTPAuthenticationError(535, b"bad " + p.encode())

    def send_message(self, e):
        FakeSmtp.sent.append(e)

    def quit(self):
        pass


@pytest.fixture
def ml(tmp_path):
    FakeImap.boxes, FakeSmtp.sent = {1: raw_mail("옛 메일")}, []
    m = msgs.Msgs(SendBrain(), data=lambda: tmp_path)
    x = mail.Mail(m, data=lambda: tmp_path, imap=FakeImap, smtp=FakeSmtp)
    x.boot = lambda: None                                                                  # 뒤 스레드 없이 poll() 을 직접
    m.links = {"mail": x}
    return types.SimpleNamespace(m=m, x=x, dir=tmp_path)


def test_mail_connect_poll_reply_fetch(ml, caplog):
    x, m = ml.x, ml.m
    with caplog.at_level(logging.DEBUG):
        assert x.connect({"preset": "daum", "addr": "me", "pw": PW}) == "메일 주소 모양이 아니에요"
        assert x.connect({"preset": "daum", "addr": "me@example.com", "pw": ""}) == "앱 비밀번호를 넣어 주세요"
        assert x.connect({"addr": "me@example.com", "pw": PW}) == "서버 이름이 이상해요"
        err = x.connect({"preset": "daum", "addr": "me@example.com", "pw": "틀린비번"})
        assert err.startswith("받는 서버 (IMAP) 로그인이 안 됐어요") and "틀린비번" not in err
        assert not x.on()
        assert x.connect({"preset": "naver", "addr": "me@example.com", "pw": PW}) is None
        assert FakeImap.last.host == "imap.naver.com" and x.on() and m.on() == ["mail"]
        assert x.poll() == 0                                                               # 처음 = 있던 것 건너뜀
        FakeImap.boxes[2] = raw_mail(attach=b"%PDF-1")
        FakeImap.boxes[3] = raw_mail("알림", html="<p>첫 줄<br>둘째 &amp; 셋째</p><script>x()</script>")
        assert x.poll() == 2 and x.poll() == 0
        a, b = m.listing("mail")[::-1]
        assert (a["id"], a["from"], a["subject"], a["text"]) == ("mail.5.2", "박 과장", "견적서", "안녕하세요\n견적 보냅니다")
        assert a["files"] == [{"name": "견적.pdf", "size": 6}]
        assert b["text"] == "첫 줄\n둘째 & 셋째" and b["files"] == []
        assert m.draft("mail", "mail.5.2", "받았습니다") == (None, msgs.WAIT)
        did = m.state()[1][0]["id"]
        assert m.send_draft(did) == (200, {"ok": True, "error": None})
        (e,) = FakeSmtp.sent
        assert (e["To"], e["From"], e["Subject"], e["In-Reply-To"]) == ("park@example.com", "me@example.com", "Re: 견적서", "<m1@example.com>")
        assert e["References"] == "<m0@example.com> <m1@example.com>" and e.get_content().strip() == "받았습니다"
        code, res = m.hand(["mail.5.2"], "echo:1")
        f = ml.dir / "inbox_files" / "mail_5_2" / "견적.pdf"
        assert f.read_bytes() == b"%PDF-1" and str(f.resolve()) in m.brain.calls[-1][1]
        x.disconnect()
    assert not x.on() and not (ml.dir / "mail.json").exists()
    for secret in (PW, "안녕하세요", "견적 보냅니다"):
        assert secret not in caplog.text
    assert PW not in json.dumps(x.state(), ensure_ascii=False)


def test_mail_uidvalidity_change_skips(ml):
    assert ml.x.connect({"preset": "gmail", "addr": "me@example.com", "pw": PW}) is None
    ml.x.poll()
    FakeImap.boxes[9] = raw_mail()
    orig = FakeImap.response
    FakeImap.response = lambda self, code: (code, [b"6"])                                 # 받은편지함이 바뀜
    try:
        assert ml.x.poll() == 0 and ml.m.listing("mail") == []
    finally:
        FakeImap.response = orig


# ---- 웹앱 연결 칸 ----

class FakeLink:
    def __init__(self):
        self.calls = []

    def state(self):
        return {"step": "off"}

    def start(self, *a):
        self.calls.append(("start",) + a)
        return None if a[1] == API_HASH else "api_id (숫자) · api_hash (32 자) 모양이 아니에요"

    def code(self, c):
        self.calls.append(("code", c))
        return None

    def password(self, p):
        self.calls.append(("pw", p))
        return "비밀번호가 틀렸어요"

    def logout(self):
        self.calls.append(("logout",))

    def connect(self, d):
        self.calls.append(("connect", d))
        return None

    def disconnect(self):
        self.calls.append(("disconnect",))


def test_web_link_posts(tmp_path, caplog):
    links = {"tg": FakeLink(), "mail": FakeLink()}
    g = tmp_path / "g"
    gate.init(g, "192.0.2.9", 47620)
    fb = test_gate.FakeBrain()
    fb.agents = {}
    w = webapp.Web(fb, Config(tmp_path / "c.json"), g,
                   types.SimpleNamespace(host=lambda: "x", port=lambda: 1, doctor=list), spawn=lambda f: f(), key=WEB_KEY,
                   links=links)
    loc = local.serve(Permits(), "127.0.0.1", 0, "k", web=w)
    call = web_caller(loc.server_address[1])
    try:
        with caplog.at_level(logging.DEBUG):
            assert call("POST", "/api/web/tg_start", {"api_id": "12345", "api_hash": API_HASH, "phone": PHONE})[:2] == \
                (200, {"ok": True, "error": None, "tg": {"step": "off"}})
            assert call("POST", "/api/web/tg_code", {"code": "12345"})[0] == 200
            code, d, _ = call("POST", "/api/web/tg_pw", {"pw": TG_PW})
            assert (code, d["error"]) == (400, "비밀번호가 틀렸어요")
            assert call("POST", "/api/web/tg_pw", {"pw": 5})[0] == 400
            assert call("POST", "/api/web/tg_off", {})[0] == 200
            assert call("POST", "/api/web/mail_set", {"preset": "daum", "addr": "me@example.com", "pw": PW})[0] == 200
            assert call("POST", "/api/web/mail_set", {"addr": ["x"], "pw": PW})[0] == 400
            assert call("POST", "/api/web/mail_off", {})[0] == 200
            assert call("POST", "/api/web/tg_start", {"api_id": "1"}, cookie=None)[0] == 401
            st = call("GET", "/api/web/state")[1]
        assert st["tg"] == {"step": "off"} and st["mail"] == {"step": "off"}
        assert links["tg"].calls[:3] == [("start", "12345", API_HASH, PHONE), ("code", "12345"), ("pw", TG_PW)]
        for secret in (API_HASH, PHONE, TG_PW, PW):
            assert secret not in caplog.text
    finally:
        loc.shutdown()
        loc.server_close()


def test_mail_presets_and_parse_helpers():
    assert set(mail.PRESETS) == {"daum", "naver", "gmail", "outlook"}
    msg = email.message_from_bytes(raw_mail(html="<div>a</div><style>b</style>"), policy=email.policy.default)
    assert mail._body(msg)[0] == "a"
    assert tg._person(types.SimpleNamespace(first_name="", last_name="", title="", username="u1")) == "u1"
    assert msgs.safe_name('a/b:c*?.pdf') == "a_b_c__.pdf"
