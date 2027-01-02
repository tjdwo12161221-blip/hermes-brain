"""1.6.26 통화 상대 숨기기: /api/callhide · 상태 hidden_calls · 기기 목록에서 빠짐 (웹앱 녹음 목록에는 그대로)."""
import json
import logging
import threading

from hermes import devapps
from tests.test_devapps import t  # noqa: F401  (t = 시험 틀)
from tests.test_v165 import BODY, put

KIM, LEE = "김철수", "이영희 과장"


def card(t, n, who="", kind="통화", status="ready"):
    mid = "261218_09%02d00" % n
    t.apps._save({"id": mid, "kind": kind, "who": who, "at": "2026-12-18T09:%02d:00" % n, "dur": 60, "status": status, "step": "",
                  "title": who, "added": "2026-12-18T09:%02d:00" % n})
    return mid


def hide(t, name, on=True, door=None):
    return (door or t.web)("POST", "/api/callhide", {"name": name, "on": on})


def state(t, door=None):
    return (door or t.web)("GET", "/api/state")[1]


def ids(t, door=None):
    return [r["id"] for r in state(t, door)["recs"]]


OK = 200, {"ok": True, "how": "", "error": None}


def test_hide_and_show_on_both_doors(t):
    t.brain.devapps = t.apps
    a, b, m = card(t, 1, KIM), card(t, 2, LEE), card(t, 3, kind="회의")
    assert state(t)["hidden_calls"] == state(t, t.dev)["hidden_calls"] == []      # 늘 있음 (옛 PC 앱과 가르는 표)
    assert hide(t, KIM, door=t.dev) == OK
    for door in (t.web, t.dev):
        assert ids(t, door) == [m, b] and state(t, door)["hidden_calls"] == [KIM]
    L = {r["id"]: r for r in t.web("GET", "/api/recs")[1]["recs"]}
    assert set(L) == {a, b, m} and L[a]["status"] == "ready"                      # 웹앱 목록 · 카드는 그대로
    assert hide(t, KIM) == OK and state(t)["hidden_calls"] == [KIM]               # 또 숨겨도 한 번
    assert hide(t, LEE) == OK and state(t)["hidden_calls"] == [KIM, LEE]
    assert hide(t, KIM, False) == OK and ids(t) == [m, a] and state(t)["hidden_calls"] == [LEE]
    assert hide(t, "없는 사람", False) == OK
    assert json.loads((t.cfg.path).read_text(encoding="utf-8"))["hidden_calls"] == [LEE]


def test_others_fill_the_five_places(t):
    for i in range(5):
        card(t, 20 + i, KIM)
    rest = [card(t, 1 + i, "사람%d" % i) for i in range(6)]
    assert len(ids(t)) == 5 and not set(ids(t)) & set(rest)
    hide(t, KIM)
    assert ids(t) == rest[:0:-1]


def test_only_calls_with_that_very_name(t):
    keep = [card(t, 1, kind="회의"), card(t, 2, KIM, kind="폰 녹음"), card(t, 3), card(t, 4, KIM + " 부장")]
    card(t, 5, KIM)
    hide(t, KIM)
    assert ids(t) == keep[::-1]
    t.web("POST", "/api/rec", {"id": keep[3], "act": "name", "title": KIM})      # 제목을 바꿔도 상대로 봄
    assert ids(t) == keep[::-1]


def test_v_changes_when_the_last_card_goes(t):
    v0 = state(t)["v"]
    card(t, 1, KIM)
    v1 = state(t)["v"]
    hide(t, KIM)
    v2 = state(t)["v"]
    assert state(t)["recs"] == [] and len({v0, v1, v2}) == 3
    hide(t, KIM, False)
    assert state(t)["v"] == v1


def test_bad_bodies(t):
    for b in ({}, {"name": KIM}, {"name": 3, "on": True}, {"name": KIM, "on": 1}, {"name": KIM, "on": "true"}, {"on": True}):
        code, obj = t.web("POST", "/api/callhide", b)
        assert code == 400 and obj["ok"] is False and obj["error"], b
    assert hide(t, " \n ") == (400, {"ok": False, "how": "", "error": "이름이 없어요"})
    assert hide(t, "  김\n철수  ") == OK and state(t)["hidden_calls"] == ["김 철수"]
    assert hide(t, "가" * 99) == OK and state(t)["hidden_calls"][1] == "가" * devapps.TITLE_N   # 카드의 상대도 여기까지


def test_limit_does_not_drop_old_names(t):
    for i in range(devapps.HIDE_N):
        assert hide(t, "사람%d" % i) == OK
    assert hide(t, KIM) == (409, {"ok": False, "how": "", "error": "숨긴 사람은 64명까지예요"})
    L = state(t)["hidden_calls"]
    assert len(L) == devapps.HIDE_N == 64 and L[0] == "사람0" and KIM not in L
    assert hide(t, "사람0") == OK and hide(t, "사람0", False) == OK and hide(t, KIM) == OK


def test_hand_edited_config(t):
    card(t, 1, KIM)
    for v in ("김철수", None, {"a": 1}, 3):
        t.cfg.set("hidden_calls", v)
        assert state(t)["hidden_calls"] == [] and len(ids(t)) == 1
    t.cfg.set("hidden_calls", [KIM, 3, "", KIM, None])
    assert state(t)["hidden_calls"] == [KIM] and ids(t) == []


def test_two_at_once_and_no_names_in_log(t, caplog):
    with caplog.at_level(logging.DEBUG):
        ths = [threading.Thread(target=t.apps.callhide, args=({"name": "사람%d" % i, "on": True},)) for i in range(20)]
        [x.start() for x in ths], [x.join() for x in ths]
        hide(t, KIM)
    assert len(state(t)["hidden_calls"]) == 21
    assert "사람" not in caplog.text and KIM not in caplog.text


def test_new_call_from_a_hidden_person_still_kept(t):
    """숨긴 사람의 새 통화 = 카드 · 소리는 남고 기기 목록에만 안 나옴."""
    hide(t, KIM)
    mid = put(t, 0, BODY)[1]["id"]
    c = dict(t.apps._load(mid), kind="통화", who=KIM)
    t.apps._save(c)
    assert ids(t) == []
    assert [(r["id"], r["who"], r["size"]) for r in t.web("GET", "/api/recs")[1]["recs"]] == [(mid, KIM, len(BODY))]
    assert t.web("POST", "/api/recs/hand", {"ids": [mid], "sid": "echo:1"})[1]["ok"]
