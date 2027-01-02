"""1.6.12: PC 앱에 답을 못 넣은 까닭 · PC 를 쓰는 중이라는 말이 물음 (req.why) 에 실림 → 기기 · 옆 칸 질문 카드에 한 줄."""
from hermes import appask
from hermes.config import Config
from hermes.sessions import Brain
from tests.test_sessions import Fake
from tests.test_v14 import QS, wait_until


def app_brain(outs, idle):
    pend = {"tid": "toolu_9", "questions": QS["questions"][:1]}
    a = Fake("claude", rows=[{"id": "s1", "title": "t", "state": "done", "text": "", "ask": "", "age": 0, "pend": pend}])
    a.app_ask = lambda sid: pend
    apps = appask.AppAsk(run=lambda job: outs.pop(0), find=lambda cid: None, on=True, alive=lambda: True, idle=lambda: idle[0],
                         locked=lambda: False)
    return Brain([a], Config({}), spawn=lambda f: f(), apps=apps), apps


def test_req_why_after_app_fail():
    b, apps = app_brain(["ERR noq"], [999])
    req = b.state()["sessions"][0]["req"]
    assert "why" not in req                                       # 막힌 게 없으면 안 붙음
    assert b.answer({"id": req["id"], "answers": {"어느 안?": "1안"}})[0] == 200
    wait_until(lambda: not apps._busy)
    r = b.state()["sessions"][0]
    assert r["req"]["id"] == req["id"] and r["req"]["why"] == r["note"] == appask.ERRS["noq"]


def test_req_why_when_pc_in_use():
    b, _ = app_brain([], [5])
    r = b.state()["sessions"][0]
    assert r["req"]["why"] == r["note"] == appask.IN_USE


# ---- 로그인 · 폰 QR · 폰 알림 (밤샘 검토) ----
import types                                                      # noqa: E402

from hermes import webapp                                          # noqa: E402
from tests.test_webapp import app                                  # noqa: E402,F401
from hermes import webpush as wp  # noqa: E402
from tests.test_webpush import APPLE, _push, _sub                  # noqa: E402

HTML = {"Accept": "text/html,application/xhtml+xml"}


def test_old_qr_shows_page_to_browser(app):  # noqa: F811
    """지난 · 쓴 QR 을 폰 카메라로 열면 날 JSON 대신 안내 화면. 앱 · 옛 도구 (html 을 안 바라는 쪽) 는 그대로 JSON + why."""
    code, h, raw = app.call("GET", "/open?k=no", cookie=None, xweb=None, origin=None, extra=HTML)
    t = raw.decode("utf-8")
    assert code == 403 and h["Content-Type"].startswith("text/html") and "<title>" in t
    assert "60 초" in t and "폰에서 열기" in t and "{" not in t.split("<body>")[1]
    assert "script" not in h["Content-Security-Policy"].replace("default-src 'none'", "") and "Set-Cookie" not in h
    code, d = app.jcall("GET", "/open?k=no", cookie=None)
    assert code == 403 and d["why"] == "login"


def test_wrong_host_shows_page_to_browser(app):  # noqa: F811
    code, h, raw = app.call("GET", "/", host="old.example:47621", cookie=None, xweb=None, origin=None, extra=HTML)
    assert code == 403 and h["Content-Type"].startswith("text/html") and "이 주소" in raw.decode("utf-8")
    code, d = app.jcall("GET", "/api/web/state", host="old.example:47621", cookie=None)
    assert code == 403 and d["why"] == "host"


def test_push_kept_when_offline_and_sent_later(tmp_path):
    codes = {APPLE: 0}
    p, sent, t = _push(tmp_path, codes=codes)
    b = p.brain
    p.add(_sub())
    b.rows = [{"id": "claude:a", "title": "주문", "state": "working"}]
    p.tick()
    b.rows = [{"id": "claude:a", "title": "주문", "state": "stalled", "note": "한도"}]
    p.tick()
    assert len(sent) == 1                                         # 인터넷이 끊겨 못 감
    p.tick()
    assert len(sent) == 1                                         # 5 초마다 두드리지는 않음
    codes[APPLE] = 201
    t.now += 40
    p.tick()
    assert len(sent) == 2                                         # 붙으면 그 글이 감
    t.now += 40
    p.tick()
    assert len(sent) == 2                                         # 한 번만


def test_late_push_dropped_when_answered_or_old(tmp_path):
    codes = {APPLE: 503}
    p, sent, t = _push(tmp_path, codes=codes)
    b = p.brain
    p.add(_sub())
    b.rows = [{"id": "claude:a", "state": "working"}]
    p.tick()
    b.rows = [{"id": "claude:a", "state": "stalled", "note": "한도"}]
    p.tick()
    b.rows = [{"id": "claude:a", "state": "working"}]              # PC 에서 이미 이어 감
    codes[APPLE] = 201
    t.now += 40
    p.tick()
    assert len(sent) == 1
    codes[APPLE] = 503
    t.now += wp.REPEAT_S
    b.rows = [{"id": "claude:a", "state": "stalled", "note": "한도"}]
    p.tick()
    codes[APPLE] = 201
    t.now += 2 * 3600                                             # 너무 늦은 글은 안 보냄
    p.tick()
    assert len(sent) == 2


def test_push_note_opens_that_session(tmp_path):
    p, _, _ = _push(tmp_path)
    p.notes()                                                     # 폰 앱이 듣는 중
    assert p.note({"t": "주문", "b": "끝", "sid": "claude:a b"})
    assert p.notes(p.run, 0, 0)["items"][0]["u"] == "/device?sid=claude%3Aa%20b"
    p.note({"t": "Hermes", "b": "시험", "sid": "test"})
    assert p.notes(p.run, 1, 0)["items"][0]["u"] == "/device"
