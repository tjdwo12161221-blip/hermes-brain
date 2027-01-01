"""1.6.17: 저절로 뜬 세션을 끄면 그 자리는 비워 둠 · 끈 뒤 새로 말을 건 세션만 저절로 뜸."""
import time
from datetime import datetime, timezone

from hermes.agents import claude_code as cc
from tests.test_claude_code import FakeRun, make, pc_log, proj, talk

ID = "aaaaaaaa-0000-0000-0000-%012d"
NOTE = "<system-reminder>x</system-reminder><task-notification><summary>빌드 끝</summary></task-notification>"


def log(tmp_path, i, said, age=None, **kw):
    """said 초 전에 말을 걸었고 age 초 전에 기록이 바뀐 세션."""
    recs = talk(proj(tmp_path), **kw)
    recs[0]["timestamp"] = datetime.fromtimestamp(time.time() - said, timezone.utc).isoformat().replace("+00:00", "Z")
    return pc_log(tmp_path, recs, sid=ID % i, age=said if age is None else age)


def agent(tmp_path, hid=None):
    a = make(tmp_path, FakeRun([]))
    a.auto = lambda: set(hid if hid is not None else ())
    return a


def ids(a):
    return sorted(int(r["id"][-4:]) for r in a.sessions())


def start(tmp_path, monkeypatch, hid=None):
    monkeypatch.setattr(cc, "AUTO_EVERY_S", 0)
    for i in range(1, 10):
        log(tmp_path, i, 1000 + i)
    a = agent(tmp_path, hid)
    assert ids(a) == [1, 2, 3, 4, 5]
    return a


def test_closed_place_stays_empty(tmp_path, monkeypatch):
    a = start(tmp_path, monkeypatch)
    assert a.pick(ID % 2, False) and ids(a) == [1, 3, 4, 5]
    assert a.pick(ID % 4, False) and ids(a) == [1, 3, 5]
    assert ids(a) == [1, 3, 5]
    assert {int(r["id"][-4:]) for r in a.history() if r["picked"]} == {1, 3, 5}


def test_new_talk_comes_up_and_stays(tmp_path, monkeypatch):
    a = start(tmp_path, monkeypatch)
    a.pick(ID % 2, False)
    log(tmp_path, 7, -2)                                    # 끈 뒤 쓰던 세션에 말을 검
    log(tmp_path, 20, -2)                                   # 끈 뒤 새로 연 세션
    assert ids(a) == [1, 3, 4, 5, 7, 20]
    a.pick(ID % 3, False)
    assert ids(a) == [1, 4, 5, 7, 20]                       # 그것들도 남음, 8 · 9 는 안 올라옴


def test_touched_or_auto_notice_is_not_new_talk(tmp_path, monkeypatch):
    a = start(tmp_path, monkeypatch)
    a.pick(ID % 2, False)
    log(tmp_path, 6, 5000, age=0)                           # 말은 옛날, 기록 시각만 바뀜 (앱이 만짐 · 혼자 일하는 중)
    log(tmp_path, 7, -2, me=NOTE)                           # 작업 알림이 깨움
    log(tmp_path, 8, 5000, age=0, done=False)               # 끄기 전에 시킨 일을 아직 하는 중
    assert ids(a) == [1, 3, 4, 5]


def test_hiding_from_list_also_leaves_it_empty(tmp_path, monkeypatch):
    hid = set()
    a = start(tmp_path, monkeypatch, hid)
    hid.add(ID % 1)
    assert ids(a) == [2, 3, 4, 5] == ids(a)


def test_empty_place_survives_restart(tmp_path, monkeypatch):
    a = start(tmp_path, monkeypatch)
    a.pick(ID % 2, False)
    log(tmp_path, 7, -2)
    assert ids(a) == [1, 3, 4, 5, 7]
    b = agent(tmp_path)                                     # 뇌를 다시 켬
    assert ids(b) == [1, 3, 4, 5, 7]
    c = agent(tmp_path)                                     # 켜자마자 끔 (아직 목록을 안 읽은 때)
    assert c.pick(ID % 3, False) and ids(c) == [1, 4, 5, 7]


def test_switch_off_and_on_fills_again(tmp_path, monkeypatch):
    a = start(tmp_path, monkeypatch)
    a.pick(ID % 2, False)
    assert ids(a) == [1, 3, 4, 5]
    on, a.auto = a.auto, lambda: None
    assert a.sessions() == []
    a.auto = on
    assert ids(a) == [1, 3, 4, 5, 6]                        # 스위치를 껐다 켜면 처음처럼 (끈 세션은 계속 빠짐)


def test_picking_an_auto_one_by_hand_is_not_closing(tmp_path, monkeypatch):
    a = start(tmp_path, monkeypatch)
    assert a.pick(ID % 9, True)
    assert ids(a) == [1, 2, 3, 4, 5, 9]
    assert a.pick(ID % 9, False) and ids(a) == [1, 2, 3, 4, 5]


def test_broken_file_falls_back(tmp_path, monkeypatch):
    a = start(tmp_path, monkeypatch)
    for bad in ("{", "[]", '{"t": "x", "keep": 3}', '{"t": null}'):
        a.hold_file.write_text(bad, encoding="utf-8")
        assert ids(agent(tmp_path)) == [1, 2, 3, 4, 5]


def test_list_survives_when_file_cannot_be_written(tmp_path, monkeypatch):
    a = start(tmp_path, monkeypatch)
    a.pick(ID % 2, False)

    def no(*_a, **_k):
        raise PermissionError("잠김")
    monkeypatch.setattr(cc, "write_atomic", no)
    assert ids(a)[:1] == [1]                                # 목록은 나옴
    monkeypatch.setattr(type(a.hold_file), "unlink", no)
    a.auto = lambda: None
    assert a.sessions() == []
