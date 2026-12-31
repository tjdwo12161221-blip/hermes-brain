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
