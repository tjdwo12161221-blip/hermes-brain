"""1.6.11: 폰 앱이 알림을 직접 띄우게 — GET /api/web/notes (길게 기다리는 읽기). 웹 푸시와 같은 때 · 같은 글."""
import threading
import time

import pytest

from hermes import webpush as wp
from tests.test_webapp import app  # noqa: F401  (시험 틀)
from tests.test_webpush import FakeBrain, _push, _sub

ASK = {"id": "claude:a", "title": "주문", "state": "question",
       "req": {"id": "claude:a:q-1", "kind": "ask", "questions": [{"q": "어느 쪽으로 할까요?"}]}}
WORK = {"id": "claude:a", "title": "주문", "state": "working"}


def test_app_gets_same_notes_without_push(tmp_path):
    p, sent, t = _push(tmp_path)
    d = p.notes()                                        # 처음 = 지금 자리만 (옛 알림을 몰아 주지 않음)
    assert d["items"] == [] and d["next"] == 0 and d["run"]
    p.brain.rows = [WORK]
    assert p.tick() == 0                                 # 처음 한 번은 보기만
    p.brain.rows = [ASK]
    assert p.tick() == 1 and not sent                    # 웹 푸시 구독이 없어도 됨
    d2 = p.notes(d["run"], d["next"])
    assert d2["next"] == 1 and d2["run"] == d["run"]
    assert d2["items"] == [{"n": 1, "at": 1000, "t": "주문", "b": "질문 · 어느 쪽으로 할까요?", "sid": "claude:a", "u": "/device?sid=claude%3Aa"}]
    assert p.notes(d["run"], 0)["items"] == d2["items"]  # 답을 못 받았으면 같은 자리로 다시
    assert p.notes(d["run"], 1)["items"] == []


def test_nobody_listening_keeps_nothing(tmp_path):
    p, sent, t = _push(tmp_path)
    p.brain.rows = [WORK]
    p.tick()
    p.brain.rows = [ASK]
    assert p.tick() == 0 and not p._notes                # 듣는 앱도 구독도 없음 = 안 봄
    p.notes()
    t.now += wp.APP_S + 1                                # 앱이 오래 안 옴 → 다시 안 모음
    p.tick()
    p.brain.rows = [dict(WORK, state="done", note="됨")]
    assert p.tick() == 0 and not p._notes


def test_bell_and_stopped_recording_reach_app(tmp_path):
    p, sent, t = _push(tmp_path)
    p.notes()
    p.ring({"id": "claude:a", "title": "주문", "state": "done", "note": "됨"})
    p.brain.devapps = type("A", (), {"stalled": lambda self: {"m1": 5}})()
    p.stall([])
    assert [x["sid"] for x in p.notes(p.run, 0)["items"]] == ["claude:a", "meet"]


def test_alert_setting_off(tmp_path):
    p, sent, t = _push(tmp_path)
    p.notes()
    p.brain.rows = [WORK]
    p.tick()
    p.brain.set, p.brain.rows = {"alerts": "off"}, [ASK]
    assert p.tick() == 0 and p.notes(p.run, 0)["items"] == []


def test_push_and_app_together(tmp_path):
    p, sent, t = _push(tmp_path)
    p.add(_sub())
    p.notes()
    p.brain.rows = [WORK]
    p.tick()
    p.brain.rows = [ASK]
    assert p.tick() == 1 and len(sent) == 1 and len(p.notes(p.run, 0)["items"]) == 1


def test_only_latest_kept_and_restart(tmp_path):
    p, sent, t = _push(tmp_path)
    p.notes()
    for i in range(wp.NOTE_MAX + 7):
        p.note({"t": str(i), "b": "", "sid": "s"})
    d = p.notes(p.run, 0)
    assert len(d["items"]) == wp.NOTE_MAX and d["next"] == wp.NOTE_MAX + 7
    assert len(p.notes("옛번호", 999)["items"]) == wp.NOTE_MAX   # 뇌를 다시 켬 = 순번이 새로 → 들고 있는 것부터
    assert p.notes(p.run, 10 ** 9)["next"] == wp.NOTE_MAX + 7     # 앞선 순번 = 지금 자리로


def test_wait_wakes_on_note(tmp_path):
    p = wp.Push(FakeBrain(), tmp_path)
    p.notes()
    out = []
    th = threading.Thread(target=lambda: out.append(p.notes(p.run, 0, 20)))
    t0 = time.monotonic()
    th.start()
    time.sleep(0.2)
    assert not out
    p.note({"t": "a", "b": "b", "sid": "s"})
    th.join(5)
    assert out and out[0]["items"][0]["t"] == "a" and time.monotonic() - t0 < 5


def test_waiters_do_not_pile_up(tmp_path):
    p = wp.Push(FakeBrain(), tmp_path)
    p.notes()
    ths = [threading.Thread(target=p.notes, args=(p.run, 0, 20), daemon=True) for _ in range(wp.WAITERS + 3)]
    for th in ths:                                       # 폰이 망을 바꿔 끊긴 옛 기다림이 쌓이면 오래된 것부터 놓아 줌
        th.start()
    time.sleep(0.5)
    assert sum(th.is_alive() for th in ths) == wp.WAITERS
    p.note({"t": "a", "b": "", "sid": "s"})
    for th in ths:
        th.join(5)
    assert not any(th.is_alive() for th in ths)


def _waiting(p, n=1):
    end = time.monotonic() + 5
    while p._waiting < n and time.monotonic() < end:
        time.sleep(0.01)
    assert p._waiting == n


def test_test_note_counts_only_live_app(tmp_path):
    p, sent, t = _push(tmp_path)
    assert p.test() == []
    p.notes()
    assert p.test() == []                                # 지금 안 붙어 있는 앱을 「받음」 으로 안 셈 (글은 남겨 둠)
    out = []
    th = threading.Thread(target=lambda: out.append(p.notes(p.run, 1, 20)))
    th.start()
    _waiting(p)
    assert p.test() == [{"host": "폰 앱", "code": 201}]
    th.join(5)
    assert out[0]["items"][0]["sid"] == "test" and p._waiting == 0


def test_restart_before_app_comes_back(tmp_path):
    """뇌를 다시 켜고 앱이 붙기 전에 끝난 것도 앱이 받음."""
    p, sent, t = _push(tmp_path)
    old = p.notes()
    q, _, t2 = _push(tmp_path)                           # 같은 자료 폴더로 새로 켬
    t2.now = t.now + 60
    q.brain.rows = [WORK]
    q.tick()
    q.brain.rows = [dict(WORK, state="done", note="됨")]
    assert q.tick() == 1
    d = q.notes(old["run"], old["next"])
    assert d["run"] != old["run"] and [x["b"] for x in d["items"]] == ["끝 · 됨"]


def test_app_back_after_hours_gets_recent_only(tmp_path):
    p, sent, t = _push(tmp_path)
    p.notes()
    t.now += 3600
    p.note({"t": "옛것", "b": "", "sid": "a"})
    t.now += 7 * 3600                                    # 8 시간째 안 옴
    assert p.note({"t": "방금", "b": "", "sid": "b"})
    t.now += 60
    assert [x["t"] for x in p.notes(p.run, 0)["items"]] == ["방금"]   # 6 시간 지난 것은 웹 푸시처럼 버림


def test_slow_push_server_does_not_delay_app(tmp_path):
    p, sent, t = _push(tmp_path)
    p.add(_sub())
    p.notes()
    p.brain.rows = [WORK, dict(WORK, id="claude:b")]
    p.tick()
    seen = []
    p.post = lambda *a: seen.append(len(p._notes)) or 201
    p.brain.rows = [ASK, dict(WORK, id="claude:b", state="done", note="됨")]
    assert p.tick() == 2 and seen == [2, 2]              # 앱 몫을 먼저 다 넣고 푸시 서버로


def test_same_words_as_push(tmp_path, monkeypatch):
    p, sent, t = _push(tmp_path)
    p.add(_sub())
    p.notes()
    pushed = []
    monkeypatch.setattr(p, "send", lambda s, obj: pushed.append(obj) or 201)
    p.brain.rows = [WORK]
    p.tick()
    p.brain.rows = [ASK]
    p.tick()
    app_obj = p.notes(p.run, 0)["items"][0]
    assert pushed == [{k: app_obj[k] for k in ("t", "b", "sid")}]


# ---- 웹앱 길 ----

@pytest.fixture
def papp(app, tmp_path):  # noqa: F811
    app.push = app.web.push = wp.Push(FakeBrain(), tmp_path)
    return app


def test_http_shape(papp):
    code, d = papp.jcall("GET", "/api/web/notes")
    assert code == 200 and d["ok"] is True and d["items"] == [] and d["next"] == 0
    papp.push.note({"t": "주문", "b": "끝 · 됨", "sid": "claude:a"})
    code, d = papp.jcall("GET", "/api/web/notes?run=%s&after=0&wait=5" % d["run"])
    assert code == 200 and [x["t"] for x in d["items"]] == ["주문"]


def test_http_wait_and_key_change(papp):
    run = papp.jcall("GET", "/api/web/notes")[1]["run"]
    path, out = "/api/web/notes?run=%s&after=%%d&wait=8" % run, []
    th = threading.Thread(target=lambda: out.append(papp.jcall("GET", path % 0)))
    th.start()
    _waiting(papp.push)
    papp.push.note({"t": "a", "b": "", "sid": "s"})
    th.join(5)
    assert out[0][0] == 200 and out[0][1]["items"][0]["t"] == "a"
    th = threading.Thread(target=lambda: out.append(papp.jcall("GET", path % 1)))
    th.start()
    _waiting(papp.push)
    papp.web.key = b"new-key"                            # 웹앱 「키 새로 만들기」 = 잃어버린 폰 끊기
    papp.push.note({"t": "비밀", "b": "", "sid": "s"})
    th.join(5)
    assert out[1][0] == 401 and "items" not in out[1][1]


def test_http_needs_login_and_header(papp):
    assert papp.jcall("GET", "/api/web/notes", cookie=None)[0] == 401
    assert papp.jcall("GET", "/api/web/notes", cookie="hermes_web_%d=x" % papp.port)[0] == 401
    assert papp.jcall("GET", "/api/web/notes", xweb=None)[0] == 403
    assert papp.jcall("GET", "/api/web/notes", host="evil.example")[0] == 403
    assert papp.push._app_at is None                     # 막힌 요청은 듣는 앱으로 안 침


@pytest.mark.parametrize("q", ["after=-1", "after=x", "wait=x", "wait=-1", "wait=nan", "run=" + "a" * 65, "after=" + "9" * 30])
def test_http_bad_query(papp, q):
    assert papp.jcall("GET", "/api/web/notes?" + q + "&run=r")[0] == 400


def test_http_without_push(app):  # noqa: F811
    assert app.jcall("GET", "/api/web/notes")[0] == 404


def test_403_says_why(papp):
    """앱이 「QR 이 지났어요」 와 「주소가 달라요」 를 가름."""
    code, d = papp.jcall("GET", "/open?k=" + "0" * 32, cookie=None)
    assert code == 403 and d["why"] == "login"
    code, d = papp.jcall("GET", "/", host="other.example:1")
    assert code == 403 and d["why"] == "host"
