"""1.6.26 멈춤 알림: PC 앱 세션의 기록이 오류로 끝나면 폰에 한 번 · 사람이 「멈추기」 를 누른 것은 안 보냄 · HTML 보기의 WebRTC 막기."""
import json
import os
import time

import pytest

from hermes import viewer
from hermes import webpush as wp
from hermes.agents import claude_code as cc
from hermes.agents import claude_history as ch
from hermes.agents.runner import Cancelled, Runner
from hermes.config import Config
from hermes.sessions import Brain
from tests.helpers import wait_until
from tests.test_webpush import _sub

PC = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
CWD = "C:\\proj\\a"
BASE = {"cwd": CWD, "sessionId": PC, "isSidechain": False, "userType": "external", "entrypoint": "claude-desktop", "version": "2.1.0"}
LIMIT = "You've hit your session limit · resets 3:00pm (Asia/Seoul)"


def user(text):
    return dict(BASE, type="user", message={"role": "user", "content": text}, timestamp="2027-01-02T01:00:00.000Z")


def work():
    return dict(BASE, type="assistant", timestamp="2027-01-02T01:00:05.000Z", message={
        "role": "assistant", "model": "claude", "stop_reason": "tool_use",
        "content": [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "dir"}}]})


def tool():
    return dict(BASE, type="user", timestamp="2027-01-02T01:00:06.000Z",
                message={"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "결과"}]})


def answer(text="다 됨"):
    return dict(BASE, type="assistant", timestamp="2027-01-02T01:00:07.000Z",
                message={"role": "assistant", "model": "claude", "stop_reason": "end_turn", "content": [{"type": "text", "text": text}]})


def fail(text=LIMIT, error="rate_limit", status=429):
    """클로드 코드가 진짜로 남기는 모양: 모델 <synthetic> · stop_sequence · error · apiErrorStatus."""
    return dict(BASE, type="assistant", timestamp="2027-01-02T01:00:08.000Z", isApiErrorMessage=True, error=error, apiErrorStatus=status,
                message={"role": "assistant", "model": "<synthetic>", "stop_reason": "stop_sequence", "content": [{"type": "text", "text": text}]})


AFTER = [{"type": "last-prompt", "lastPrompt": "표 고쳐 줘", "sessionId": PC}, {"type": "queue-operation", "operation": "enqueue", "sessionId": PC}]


class T:
    """진짜 어댑터 + 진짜 뇌 + 진짜 폰 알림 (푸시 서버만 가짜)."""
    def __init__(self, d, run=None):
        self.cwd = d / "proj"                                # 세션 폴더 (있어야 뇌가 이어 씀)
        self.cwd.mkdir()
        self.log = d / "claude-home" / "projects" / "C--proj-a" / (PC + ".jsonl")
        self.log.parent.mkdir(parents=True)
        self.recs, self.sent, self.now = [], [], 1000.0
        self.put(user("표 고쳐 줘"), work(), tool())
        self.a = cc.ClaudeCodeAgent(d / "s.json", d / "work", timeout=99, which=lambda n: "C:\\x\\claude.exe",
                                    run=run or (lambda *a: pytest.fail("안 불러야 함")), claude_dir=d / "claude-home")
        assert self.a.pick(PC, True)
        cfg = Config(d / "config.json")
        cfg.set_agent("claude", on=True)
        self.brain = Brain([self.a], cfg, spawn=lambda f: f())
        self.push = wp.Push(self.brain, d, clock=lambda: self.now, post=lambda u, b, h: self.sent.append(u) or 201)
        self.push.add(_sub())
        self.push.notes()                                    # 폰 앱이 붙어 봄
        assert self.push.tick() == 0

    def put(self, *recs):
        self.recs += [dict(r, cwd=str(self.cwd)) if r.get("cwd") else r for r in recs]
        self.log.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in self.recs), encoding="utf-8")
        ch._cache.clear()

    def row(self):
        return next(r for r in self.brain.state()["sessions"] if r["id"] == "claude:" + PC)

    def notes(self):
        return [x["b"] for x in self.push.notes(self.push.run, 0)["items"]]


@pytest.mark.parametrize("rec, word", [
    (fail(), "클로드 사용 한도를 다 썼어요"),
    (fail("Failed to authenticate. API Error: 401 OAuth access token has expired.", "authentication_failed", 401), "클로드 로그인이 풀렸어요"),
    (fail("API Error: 529 Overloaded.", "overloaded", 529), "AI 쪽이 바빠 멈췄어요"),
    (fail("", "unknown", None), "오류로 멈췄어요")])
def test_pc_session_that_ends_in_error_rings_once(tmp_path, rec, word):
    t = T(tmp_path)
    assert t.row()["state"] == "working"
    t.put(rec, *AFTER)
    r = t.row()
    assert r["state"] == "stalled" and r["note"].startswith(word) and r["since"] is None
    assert t.push.tick() == 1 and len(t.sent) == 1
    assert len(t.notes()) == 1 and t.notes()[0].startswith("멈춤 · " + word)
    for _ in range(3):
        t.now += 700
        assert t.push.tick() == 0                            # 그대로면 더 안 보냄
    assert len(t.sent) == 1


def test_works_again_then_done_is_quiet(tmp_path):
    t = T(tmp_path)
    t.put(fail())
    assert t.push.tick() == 1
    t.put(user("<command-name>/login</command-name>"))       # 명령만으론 아직 멈춘 것
    assert t.row()["state"] == "stalled"
    t.put(user("이어서 해 줘"))
    assert t.row()["state"] == "working" and t.push.tick() == 0
    t.put(answer())
    assert t.row()["state"] == "done" and t.row()["note"] == "다 됨" and t.push.tick() == 0
    assert len(t.sent) == 1


def test_error_then_answer_without_new_prompt_is_done(tmp_path):
    t = T(tmp_path)
    t.put(fail(), answer("이어서 끝냄"))
    assert t.row()["state"] == "done" and t.push.tick() == 0


def test_pc_app_interrupt_and_subagent_error_are_not_stalled(tmp_path):
    t = T(tmp_path)
    t.put(dict(fail(), isSidechain=True))                    # 하위 에이전트의 오류 = 그 세션은 아직 일함
    assert t.row()["state"] == "working"
    t.put(user("[Request interrupted by user]"))
    assert t.row()["state"] == "done" and t.push.tick() == 0


def hold(args, cwd, env, timeout, cancel):
    cancel.wait(5)
    raise Cancelled()


def test_stop_pressed_does_not_ring(tmp_path):
    t = T(tmp_path, run=hold)
    t.put(answer())
    os.utime(t.log, (time.time() - 3600,) * 2)               # PC 창은 조용함
    t.brain.state()
    assert t.a.tell(PC, "길게")[1] is None
    wait_until(lambda: t.row()["state"] == "working")
    t.push.tick()
    assert t.a.stop(PC) is None
    wait_until(lambda: not t.a.pc.busy(PC))
    assert (t.row()["state"], t.row()["note"]) == ("stalled", "멈춤")
    assert t.push.tick() == 0 and t.sent == [] and t.notes() == []


def test_error_raised_while_stopping_counts_as_stop(tmp_path):
    def run(sid, native, text, files, cancel):
        cancel.wait(5)
        return None, None, "시간 초과"
    r = Runner("x", tmp_path / "r.json", run)
    sid, _ = r.tell(None, "하나")
    r.stop(sid)
    wait_until(lambda: not r.busy(sid))
    assert r.rows()[0]["note"] == "멈춤"


def test_html_view_edge_cannot_use_direct_udp(tmp_path, monkeypatch):
    seen = []

    class P:
        def __init__(self, args, **kw):
            seen.append(args)
            (tmp_path / "o.pdf").write_bytes(b"x")

        def wait(self, s):
            return 0
    monkeypatch.setattr(viewer, "edge", lambda: "edge.exe")
    monkeypatch.setattr(viewer.subprocess, "Popen", P)
    (tmp_path / "a.html").write_text("x")
    viewer.print_html(tmp_path / "a.html", tmp_path / "o.pdf", tmp_path)
    assert "--force-webrtc-ip-handling-policy=disable_non_proxied_udp" in seen[0]
