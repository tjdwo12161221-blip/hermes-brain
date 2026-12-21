"""1.5.0 「AI 무전기」 뇌 쪽: 말 보내기 how · mid · outbox · cid · 취소 · 끼어들기 · ch · 되묻기 · 위험 명령."""
import threading
import time

import pytest

from hermes import appask, gate, permit
from hermes.agents.echo import EchoAgent
from hermes.config import Config
from hermes.permit import Permits
from hermes.sessions import AGAIN, Brain
from tests.helpers import wait_until
from tests.test_sessions import Clock, Fake, cfg


def echo_brain(tmp_path, delay=0.0, **kw):
    a = EchoAgent(tmp_path / "e.json", delay=delay)
    return a, Brain([a], cfg(tmp_path, echo=True), spawn=lambda f: f(), **kw)


def row_of(b, sid):
    return next(r for r in b.state()["sessions"] if r["id"] == sid)


# ── 2 · 12 말 보내기 · 수신 확인 · cid ──

def test_send_gives_mid_and_outbox_goes_got(tmp_path):
    a, b = echo_brain(tmp_path)
    sid = "echo:" + a.tell(None, "처음")[0]
    wait_until(lambda: not a.runner.busy(sid[5:]))
    code, res = b.send(sid, "안녕")
    assert code == 200 and res["ok"] and res["how"] == "sent" and res["mid"] and res["error"] is None
    wait_until(lambda: [m["st"] for m in row_of(b, sid).get("outbox", [])] == ["got"])
    m = row_of(b, sid)["outbox"][0]
    assert m["mid"] == res["mid"] and m["text"] == "안녕" and isinstance(m["at"], float)
    assert set(m) == {"mid", "text", "at", "st"}


def test_outbox_queued_then_got_and_short_list(tmp_path):
    a, b = echo_brain(tmp_path, delay=0.3)
    sid = "echo:" + a.tell(None, "길게")[0]
    wait_until(lambda: a.runner.busy(sid[5:]))
    mids = [b.send(sid, "말 %d" % i)[1] for i in range(6)]
    assert all(r["how"] == "queued" for r in mids)
    ob = row_of(b, sid)["outbox"]
    assert len(ob) == 5 and [m["mid"] for m in ob] == [r["mid"] for r in mids[1:]]   # 최근 5 개
    assert all(m["st"] == "queued" for m in ob)
    v0 = b.state()["v"]
    wait_until(lambda: row_of(b, sid)["outbox"][0]["st"] in ("sent", "got"), timeout=5)
    assert b.state()["v"] != v0                           # 상태가 바뀌면 v 도 바뀜 (기기가 다시 그림)


def test_outbox_got_drops_after_2_min(tmp_path):
    clock = Clock()
    a = Fake("aa", rows=[{"id": "1", "title": "t", "state": "done"}])
    b = Brain([a], cfg(tmp_path, aa=True), spawn=lambda f: f(), clock=clock)
    mid = b.outbox.new("aa:1", "말")
    b.outbox.mark("aa:1", mid, "got")
    assert b.state()["sessions"][0]["outbox"][0]["st"] == "got"
    clock.t += 121
    assert "outbox" not in b.state()["sessions"][0]


def test_cid_same_result_no_second_insert(tmp_path):
    a, b = echo_brain(tmp_path)
    sid = "echo:" + a.tell(None, "처음")[0]
    wait_until(lambda: not a.runner.busy(sid[5:]))
    c1, r1 = b.send(sid, "한 번만", cid="dev-1")
    wait_until(lambda: not a.runner.busy(sid[5:]))
    c2, r2 = b.send(sid, "한 번만", cid="dev-1")
    assert c1 == c2 == 200 and r2 == dict(r1, dup=True) and "dup" not in r1
    wait_until(lambda: not a.runner.busy(sid[5:]))
    assert [t["me"] for t in a.runner.db[sid[5:]]["turns"]] == ["처음", "한 번만"]
    b.outbox.clock = lambda: time.time() + 601                  # 10 분 지나면 새 말
    assert "dup" not in b.send(sid, "한 번만", cid="dev-1")[1]


def test_cid_failure_not_remembered_and_shape(tmp_path):
    a, b = echo_brain(tmp_path)
    assert b.send("echo:없음", "x", cid="c-2")[0] == 409
    sid = "echo:" + a.tell(None, "처음")[0]
    wait_until(lambda: not a.runner.busy(sid[5:]))
    assert b.send("echo:없음", "x", cid="c-2")[1].get("dup") is None    # 실패는 기억 안 함 → 다시 해 봄
    for bad in ("", "x" * 41, "가나", 3, "a b"):
        with pytest.raises(ValueError):
            gate.api_post(b, "/api/tell", {"sid": sid, "text": "x", "cid": bad})
    code, res = gate.api_post(b, "/api/tell", {"sid": sid, "text": "x", "cid": "ok-1"})
    assert code == 200 and set(res) == {"ok", "how", "mid", "error"}


def test_cid_twice_at_once_inserts_once(tmp_path):
    a, b = echo_brain(tmp_path, delay=0.2)
    sid = "echo:" + a.tell(None, "처음")[0]
    wait_until(lambda: not a.runner.busy(sid[5:]))
    out = []
    ths = [threading.Thread(target=lambda: out.append(b.send(sid, "같이", cid="same"))) for _ in range(3)]
    for t in ths:
        t.start()
    for t in ths:
        t.join(5)
    assert len(out) == 3 and len({r["mid"] for _, r in out}) == 1 and sum(1 for _, r in out if r.get("dup")) == 2
    wait_until(lambda: not a.runner.busy(sid[5:]))
    assert [t["me"] for t in a.runner.db[sid[5:]]["turns"]].count("같이") == 1


def test_old_adapter_without_mid_still_sends(tmp_path):
    a = Fake("aa", rows=[{"id": "1", "title": "t", "state": "working"}])
    b = Brain([a], cfg(tmp_path, aa=True), spawn=lambda f: f())
    assert b.send("aa:1", "x") == (200, {"ok": True, "how": "queued", "mid": None, "error": None})
    assert a.told == [("1", "x")] and "outbox" not in b.state()["sessions"][0]
    assert b.send("aa:1", "x", cut=True)[1]["error"] == "이 AI 는 끼어들기를 못 해요"
    assert b.send("aa:1", "  ")[1]["error"] == "빈 말이에요"


# ── 3 취소 ──

def test_outbox_cancel(tmp_path):
    a, b = echo_brain(tmp_path, delay=0.5)
    sid = "echo:" + a.tell(None, "길게")[0]
    wait_until(lambda: a.runner.busy(sid[5:]))
    r = b.send(sid, "취소할 말")[1]
    assert b.outbox_cancel(sid, r["mid"]) == (200, {"ok": True, "error": None})
    assert "outbox" not in row_of(b, sid)
    assert b.outbox_cancel(sid, r["mid"])[0] == 404
    r2 = b.send(sid, "남길 말")[1]
    wait_until(lambda: row_of(b, sid)["outbox"][0]["st"] == "got", timeout=5)
    assert b.outbox_cancel(sid, r2["mid"]) == (409, {"ok": False, "error": "이미 들어갔어요"})
    wait_until(lambda: not a.runner.busy(sid[5:]))
    assert [t["me"] for t in a.runner.db[sid[5:]]["turns"]] == ["길게", "남길 말"]
    assert gate.api_post(b, "/api/outbox/cancel", {"sid": sid, "mid": r2["mid"]})[0] == 409
    with pytest.raises(ValueError):
        gate.api_post(b, "/api/outbox/cancel", {"sid": sid, "mid": "가"})


# ── 4 끼어들기 ──

def test_cut_stops_turn_and_goes_first(tmp_path):
    a, b = echo_brain(tmp_path, delay=2.0)
    sid = "echo:" + a.tell(None, "길게")[0]
    wait_until(lambda: a.runner.busy(sid[5:]))
    b.send(sid, "다음 말")
    code, res = gate.api_post(b, "/api/cut", {"sid": sid, "text": "급한 말", "cid": "cut-1"})
    assert code == 200 and res["how"] == "queued"
    wait_until(lambda: len(a.runner.db[sid[5:]]["turns"]) == 2)
    t = a.runner.db[sid[5:]]["turns"]
    assert t[0]["err"] == "멈춤" and t[1]["me"] == "급한 말"      # 지금 차례 멈춤 → 끼어든 말 먼저
    assert a.runner.db[sid[5:]]["queue"][0][0] == "다음 말"        # 남은 말은 그대로
    a.runner.stop(sid[5:])
    wait_until(lambda: not a.runner.busy(sid[5:]))
    idle = b.send(sid, "그냥", cut=True)                            # 일 안 하는 세션 = 그냥 보냄
    assert idle[0] == 200 and idle[1]["how"] == "sent"


# ── ch ──

def test_channel_fixed_per_session_and_pins(tmp_path):
    rows = [{"id": str(i), "title": "t", "state": "done"} for i in range(8)]
    c = cfg(tmp_path, aa=True)
    b = Brain([Fake("aa", rows=rows)], c, spawn=lambda f: f())
    ch = {r["id"]: r["ch"] for r in b.state()["sessions"]}
    assert set(ch.values()) <= {1, 2, 3, 4} and len(set(ch.values())) > 1
    assert ch == {r["id"]: r["ch"] for r in b.state()["sessions"]}            # 늘 같음
    c.set("device", {"pins": ["aa:5", "aa:2"]})
    got = {r["id"]: r["ch"] for r in b.state()["sessions"]}
    assert got["aa:5"] == 1 and got["aa:2"] == 2 and got["aa:0"] == ch["aa:0"]


# ── 10 되묻기 ──

def ask_bg(p, sid, tool, inp):
    got = {}
    th = threading.Thread(target=lambda: got.__setitem__("r", p.ask(sid, tool, inp)), daemon=True)
    th.start()
    return th, got


def test_again_on_permit_and_ask(tmp_path):
    p = Permits()
    b = Brain([Fake("aa", rows=[{"id": "1", "title": "t", "state": "working"}])], cfg(tmp_path, aa=True),
              spawn=lambda f: f(), permits=p)
    th, got = ask_bg(p, "aa:1", "AskUserQuestion", {"questions": [{"question": "어느 안?", "options": [{"label": "1안"}, {"label": "2안"}]}]})
    wait_until(lambda: p.pending("aa:1"))
    rid = b.state()["sessions"][0]["req"]["id"]
    assert b.answer({"id": rid, "again": True}) == (200, {"ok": True, "error": None})
    th.join(5)
    assert got["r"]["behavior"] == "deny" and AGAIN in got["r"]["message"]
    assert p.pending("aa:1") is None
    th, got = ask_bg(p, "aa:1", "Bash", {"command": "ls"})
    wait_until(lambda: p.pending("aa:1"))
    rid = b.state()["sessions"][0]["req"]["id"]
    assert gate.api_post(b, "/api/answer", {"id": rid, "again": True})[0] == 200
    th.join(5)
    assert AGAIN in got["r"]["message"]
    assert b.answer({"id": rid, "again": True})[0] == 409            # 닫힌 물음


def test_again_on_next_is_400_and_on_pc_app_question_types_text(tmp_path):
    a = Fake("claude", rows=[{"id": "1", "title": "t", "state": "done", "text": "", "ask": "", "age": 0, "next": ["가", "끝"]}])
    b = Brain([a], Config({}), spawn=lambda f: f())
    nid = b.state()["sessions"][0]["req"]["id"]
    assert b.answer({"id": nid, "again": True})[0] == 400 and a.told == []
    one = {"tid": "toolu_9", "questions": [{"question": "어느 안?", "options": [{"label": "1안"}, {"label": "2안"}]}]}
    a2 = Fake("claude", rows=[{"id": "s1", "title": "t", "state": "done", "text": "", "ask": "", "age": 0, "pend": one}])
    a2.app_ask = lambda sid: one
    jobs = []
    apps = appask.AppAsk(run=lambda job: jobs.append(job) or "OK", find=lambda cid: None, on=True,
                         alive=lambda: True, idle=lambda: 999)
    b2 = Brain([a2], Config({}), spawn=lambda f: f(), apps=apps)
    rid = b2.state()["sessions"][0]["req"]["id"]
    assert b2.answer({"id": rid, "again": True})[0] == 200
    wait_until(lambda: jobs)
    assert jobs[0]["qs"][0]["own"] == AGAIN


# ── 11 위험 명령 ──

@pytest.mark.parametrize("tool,cmd", [
    ("Bash", "rm -rf build"), ("Bash", "rm -r -f x"), ("PowerShell", "Remove-Item C:\\x -Recurse -Force"),
    ("PowerShell", "del /s /q x"), ("Bash", "rmdir /s x"), ("Bash", "git push origin main"), ("Bash", "git -C repo push"),
    ("Bash", "git reset --hard HEAD~1"), ("Bash", "git clean -fd"), ("Bash", "git branch -D x"), ("Bash", "format C:"),
    ("PowerShell", "Copy-Item a b -Force"), ("Bash", "cp -f a b"), ("Bash", "robocopy a b /MIR"), ("Bash", "ls && rm -rf x")])
def test_danger_shell(tool, cmd):
    bad, why = permit.danger(tool, {"command": cmd})
    assert bad and why and "\n" not in why


@pytest.mark.parametrize("tool,cmd", [
    ("Bash", "rm file.txt"), ("Bash", "ls -r"), ("PowerShell", "Remove-Item a.txt"), ("Bash", "git status"),
    ("Bash", "git commit -m push"), ("Bash", "git reset HEAD"), ("Bash", "git clean -n"), ("Bash", "git branch -d x"),
    ("Bash", "npm run format"), ("Bash", "grep -rf x y"), ("Bash", "python -m pytest -q -rf"), ("Bash", "echo git pushed")])
def test_not_danger_shell(tool, cmd):
    assert permit.danger(tool, {"command": cmd}) == (False, "")


def test_danger_tools():
    assert permit.danger("mcp__gmail__send_message", {})[0]
    assert permit.danger("mcp__slack__postMessage", {})[0]
    assert permit.danger("mcp__drive__trash_file", {})[0]
    assert permit.danger("mcp__drive__share_file", {})[0]
    for ok in ("mcp__gmail__create_draft", "mcp__x__get_posts", "mcp__x__list_threads", "Write", "Edit", "Read", "WebFetch"):
        assert permit.danger(ok, {}) == (False, "")


def test_danger_req_shape_and_slim():
    r = permit.make_req("s:x-1", "Bash", {"command": "git push", "description": "올리기"})
    assert r["danger"] is True and r["why"] == "원격 저장소에 올리기 (git push)" and r["about"] == "올리기" and r["always"] == ""
    assert "danger" not in permit.make_req("s:x-2", "Bash", {"command": "ls"})
    long = "echo " + "a" * 3000 + " && git push && echo " + "b" * 3000     # 가운데가 잘리는 긴 명령
    out, cut = permit.slim("Bash", {"command": long})
    assert cut and "git push" not in out["command"] and out["_danger"]
    assert permit.make_req("s:x-3", "Bash", out, cut)["danger"] is True


def test_danger_skips_allow_all_and_always_and_needs_device(tmp_path):
    box = {"on": True}
    p = Permits(auto=lambda: box["on"])
    b = Brain([Fake("aa", rows=[{"id": "1", "title": "t", "state": "working"}])], cfg(tmp_path, aa=True),
              spawn=lambda f: f(), permits=p)
    assert p.ask("aa:1", "Bash", {"command": "ls"})["behavior"] == "allow"       # 다 허용 = 보통 명령은 통과
    th, got = ask_bg(p, "aa:1", "Bash", {"command": "git push"})
    wait_until(lambda: p.pending("aa:1"))                                         # 위험 = 다 허용이어도 물음
    req = b.state()["sessions"][0]["req"]
    assert req["danger"] is True and req["why"]
    assert b.answer({"id": req["id"], "behavior": "allow"}, "panel") == (403, {"ok": False, "error": permit.DANGER_DEV})
    assert p.pending("aa:1")                                                      # 그대로 열려 있음
    assert b.answer({"id": req["id"], "behavior": "allow"}) == (200, {"ok": True, "error": None})
    th.join(5)
    assert got["r"]["behavior"] == "allow"
    box["on"] = False
    th, got = ask_bg(p, "aa:1", "mcp__mail__send", {"to": "x"})
    wait_until(lambda: p.pending("aa:1"))
    rid = p.pending("aa:1")["id"]
    assert p.answer("aa:1", "allow", always=True, qid=rid) is None
    th.join(5)
    th, got = ask_bg(p, "aa:1", "mcp__mail__send", {"to": "y"})                  # 위험 도구는 「항상」 이 안 먹음
    wait_until(lambda: p.pending("aa:1"))
    assert b.answer({"id": p.pending("aa:1")["id"], "behavior": "deny"}, "panel")[0] == 200   # 거절은 어디서나
    th.join(5)
    assert got["r"]["behavior"] == "deny"
