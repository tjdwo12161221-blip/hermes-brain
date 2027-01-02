import json
import os
import shutil

import pytest

from hermes.agents import claude_code as cc
from hermes.agents.runner import Cancelled
from tests.helpers import wait_until

EXE = r"C:\tools\claude.exe"


def ok_json(text, sid):
    return json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": text, "session_id": sid})


class FakeRun:
    def __init__(self, outs):
        self.outs, self.calls = list(outs), []

    def __call__(self, args, cwd, env, timeout, cancel):
        self.calls.append({"args": args, "cwd": cwd, "env": env, "timeout": timeout})
        out = self.outs.pop(0)
        if isinstance(out, BaseException):
            raise out
        return out


def make(tmp_path, run, which=lambda n: EXE):
    return cc.ClaudeCodeAgent(tmp_path / "s.json", tmp_path / "work", timeout=99, which=which, run=run,
                              claude_dir=tmp_path / "claude-home")


def test_status(tmp_path):
    assert make(tmp_path, FakeRun([]), which=lambda n: None).status()[0] == "missing"
    assert make(tmp_path, FakeRun([]), which=lambda n: r"C:\x\claude.cmd").status()[0] == "missing"   # 배치 파일은 안 씀
    assert make(tmp_path, FakeRun([]), which=lambda n: r"C:\x\CLAUDE.EXE").status() == ("ready", "")


def test_first_then_resume(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    monkeypatch.setenv("KEEP_ME", "1")
    run = FakeRun([(0, ok_json("첫 답", "SID-PLACE"), "")])
    a = make(tmp_path, run)
    sid, err = a.tell(None, "안녕")
    assert err is None
    wait_until(lambda: a.sessions()[0]["state"] == "done")
    first = run.calls[0]
    assert first["args"][:3] == [EXE, "-p", "안녕"]
    assert first["args"][3:5] == ["--output-format", "json"]
    assert first["args"][5:] == ["--session-id", sid]
    assert first["cwd"] == str(tmp_path / "work")
    assert first["timeout"] == 99
    assert "ANTHROPIC_API_KEY" not in first["env"] and first["env"]["KEEP_ME"] == "1"
    assert first["env"]["HERMES_IN_BRAIN"] == "1"                  # 이 세션 안에서 hermes update 막기
    assert "--bare" not in first["args"]
    run.outs.append((0, ok_json("둘째 답", sid), ""))
    a.tell(sid, "-rf 같은 말")
    wait_until(lambda: len(run.calls) == 2 and a.sessions()[0]["state"] == "done")
    second = run.calls[1]["args"]
    assert second[2] == " -rf 같은 말"
    assert second[5:] == ["--resume", "SID-PLACE"]               # 첫 답이 준 session_id 로 이어 감
    assert a.sessions()[0]["text"] == "둘째 답"


def test_files_in_prompt(tmp_path):
    run = FakeRun([(0, ok_json("봤어요", "x"), "")])
    a = make(tmp_path, run)
    a.tell(None, "이거 봐", files=[r"C:\data\a.jpg"])
    wait_until(lambda: run.calls and a.sessions()[0]["state"] == "done")
    assert run.calls[0]["args"][2] == "이거 봐\n\n[첨부 파일] C:\\data\\a.jpg"


def test_error_result_is_stalled(tmp_path):
    bad = json.dumps({"type": "result", "subtype": "error_during_execution", "is_error": True,
                      "result": "Claude AI usage limit reached", "session_id": "x"})
    run = FakeRun([(1, bad, "")])
    a = make(tmp_path, run)
    a.tell(None, "x")
    wait_until(lambda: a.sessions()[0]["state"] == "stalled")
    assert "usage limit" in a.sessions()[0]["note"]


def test_garbage_output_is_stalled(tmp_path):
    run = FakeRun([(1, "not json", "boom")])
    a = make(tmp_path, run)
    a.tell(None, "x")
    wait_until(lambda: a.sessions()[0]["state"] == "stalled")
    assert a.sessions()[0]["note"] == "boom"


def test_missing_exe_turn_fails(tmp_path):
    a = make(tmp_path, FakeRun([]), which=lambda n: None)
    a.tell(None, "x")
    wait_until(lambda: a.sessions()[0]["state"] == "stalled")
    assert "claude" in a.sessions()[0]["note"]


def test_parse_result_last_line():
    out = "경고 한 줄\n" + ok_json("답", "S")
    assert cc.parse_result(0, out, "", "fallback") == ("답", "S", None)


def test_hello(tmp_path):
    run = FakeRun([(0, ok_json("안녕", "x"), "")])
    a = make(tmp_path, run)
    assert a.hello() == (True, "안녕")
    args = run.calls[0]["args"]
    assert "--no-session-persistence" in args and "--bare" not in args


@pytest.mark.skipif(os.name != "nt", reason="윈도우 전용 (.exe)")
def test_exe_found_behind_npm_cmd_shim(tmp_path):
    # PATH 에 claude.cmd (npm) 가 claude.exe 보다 앞에 있어도 .exe 를 찾음
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    (a / "claude.cmd").write_text("@echo off\n")
    (b / "claude.exe").write_bytes(b"MZ")
    path = os.pathsep.join([str(a), str(b)])
    assert cc.find_exe("claude", lambda n: shutil.which(n, path=path)) == str(b / "claude.exe")
    assert cc.find_exe("claude", lambda n: shutil.which(n, path=str(a))) is None


def test_failed_first_turn_resumes_existing_transcript(tmp_path):
    # 첫 차례가 멈춤 · 실패로 끝나도 claude 가 세션 파일을 만들었으면 --session-id 를 또 쓰면 거절됨 → --resume
    run = FakeRun([(1, "not json", "끊김")])
    a = make(tmp_path, run)
    sid, _ = a.tell(None, "첫 말")
    wait_until(lambda: a.sessions()[0]["state"] == "stalled")
    assert run.calls[0]["args"][5:] == ["--session-id", sid]
    f = tmp_path / "claude-home" / "projects" / "C--work" / (sid + ".jsonl")
    f.parent.mkdir(parents=True)
    f.write_text("{}\n", encoding="utf-8")
    run.outs.append((0, ok_json("이어 감", sid), ""))
    a.tell(sid, "또")
    wait_until(lambda: len(run.calls) == 2 and a.sessions()[0]["state"] == "done")
    assert run.calls[1]["args"][5:] == ["--resume", sid]


def test_failed_first_turn_without_transcript_reuses_session_id(tmp_path):
    run = FakeRun([(1, "not json", "끊김"), (0, ok_json("됨", "x"), "")])
    a = make(tmp_path, run)
    sid, _ = a.tell(None, "첫 말")
    wait_until(lambda: a.sessions()[0]["state"] == "stalled")
    a.tell(sid, "또")
    wait_until(lambda: len(run.calls) == 2 and a.sessions()[0]["state"] == "done")
    assert run.calls[1]["args"][5:] == ["--session-id", sid]


def test_claude_dir_from_env(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "cfg"))
    a = cc.ClaudeCodeAgent(tmp_path / "s.json", tmp_path / "work", which=lambda n: EXE, run=FakeRun([]))
    assert a.claude_dir() == tmp_path / "cfg"
    monkeypatch.delenv("CLAUDE_CONFIG_DIR")
    assert a.claude_dir() == cc.Path.home() / ".claude"


def make_p(tmp_path, run, **kw):
    return cc.ClaudeCodeAgent(tmp_path / "s.json", tmp_path / "work", timeout=99, which=lambda n: EXE, run=run,
                              claude_dir=tmp_path / "claude-home", **kw)


def test_permit_adds_mcp_args_and_timeout_env(tmp_path, monkeypatch):
    monkeypatch.delenv("MCP_TOOL_TIMEOUT", raising=False)
    asked = []

    def permit(sid):
        asked.append(sid)
        return tmp_path / "permit" / (sid + ".json")

    run = FakeRun([(0, ok_json("됨", "x"), "")])
    a = make_p(tmp_path, run, permit=permit)
    sid, _ = a.tell(None, "파일 만들어")
    wait_until(lambda: run.calls and a.sessions()[0]["state"] == "done")
    args, env = run.calls[0]["args"], run.calls[0]["env"]
    assert asked == [sid]                                          # 어댑터 안 id (뇌 전체 id 는 "claude:" + sid)
    assert args[5:7] == ["--session-id", sid]
    i = args.index("--mcp-config")
    assert args[i + 1] == str(tmp_path / "permit" / (sid + ".json"))
    assert args[i + 2:i + 4] == ["--permission-prompt-tool", "mcp__hermes__permit"]   # 여러 값 옵션 뒤엔 바로 옵션
    assert env["MCP_TOOL_TIMEOUT"] == "330000"
    assert "--strict-mcp-config" not in args and "--permission-mode" not in args


def test_no_permit_no_mcp_args(tmp_path, monkeypatch):
    monkeypatch.delenv("MCP_TOOL_TIMEOUT", raising=False)
    run = FakeRun([(0, ok_json("됨", "x"), "")])
    a = make_p(tmp_path, run)
    a.tell(None, "x")
    wait_until(lambda: run.calls and a.sessions()[0]["state"] == "done")
    args, env = run.calls[0]["args"], run.calls[0]["env"]
    assert "--mcp-config" not in args and "--permission-prompt-tool" not in args
    assert "--permission-mode" not in args
    assert "MCP_TOOL_TIMEOUT" not in env


def test_mode_passed(tmp_path):
    run = FakeRun([(0, ok_json("됨", "x"), ""), (0, ok_json("또", "x"), "")])
    a = make_p(tmp_path, run, mode="default", permit=lambda sid: "p.json")
    sid, _ = a.tell(None, "x")
    wait_until(lambda: run.calls and a.sessions()[0]["state"] == "done")
    args = run.calls[0]["args"]
    i = args.index("--permission-mode")
    assert args[i + 1] == "default"
    a.tell(sid, "또")                                               # 이어 가기에도 같은 인자
    wait_until(lambda: len(run.calls) == 2 and a.sessions()[0]["state"] == "done")
    args2 = run.calls[1]["args"]
    assert args2[5:7] == ["--resume", "x"]
    assert "--permission-mode" in args2 and "--mcp-config" in args2


def test_hello_has_no_permit_args(tmp_path):
    run = FakeRun([(0, ok_json("안녕", "x"), "")])
    a = make_p(tmp_path, run, permit=lambda sid: "p.json", mode="default")
    assert a.hello() == (True, "안녕")
    assert "--mcp-config" not in run.calls[0]["args"]


def test_permit_tool_disallowed_as_plain_tool(tmp_path):
    # 덧막이: 모델이 허락 도구를 보통 도구로 불러 가짜 물음을 못 만들게
    run = FakeRun([(0, ok_json("됨", "x"), ""), (0, ok_json("됨", "x"), "")])
    a = make_p(tmp_path, run, permit=lambda sid: "p.json")
    a.tell(None, "x")
    wait_until(lambda: run.calls and a.sessions()[0]["state"] == "done")
    args = run.calls[0]["args"]
    i = args.index("--disallowedTools")
    assert args[i + 1:i + 3] == ["mcp__hermes__permit", "--mcp-config"]    # 여러 값 옵션 뒤엔 바로 옵션
    b = make_p(tmp_path / "b", run)
    b.tell(None, "x")
    wait_until(lambda: len(run.calls) == 2 and b.sessions()[0]["state"] == "done")
    assert "--disallowedTools" not in run.calls[1]["args"]


def test_on_turn_end_every_way(tmp_path):
    # 정상 끝 · 오류 답 · 시간 초과 · 멈춤 · 실행 오류 모두 차례 끝을 알림 (남은 허락 물음을 닫게)
    bad = json.dumps({"type": "result", "subtype": "error_during_execution", "is_error": True,
                      "result": "x", "session_id": "S"})
    run = FakeRun([(0, ok_json("됨", "S"), ""), (1, bad, ""), (-1, "", "시간 초과"), Cancelled(),
                   RuntimeError("고장")])
    ended = []
    a = make_p(tmp_path, run, on_turn_end=ended.append)
    sid, _ = a.tell(None, "하나")
    for i in range(1, 6):
        wait_until(lambda: len(ended) == i and not a.runner.busy(sid))
        if i < 5:
            a.tell(sid, "또")
    assert ended == [sid] * 5


def test_on_turn_end_error_keeps_turn(tmp_path):
    def boom(sid):
        raise RuntimeError("콜백 고장")

    run = FakeRun([(0, ok_json("답", "x"), "")])
    a = make_p(tmp_path, run, on_turn_end=boom)
    a.tell(None, "x")
    wait_until(lambda: a.sessions()[0]["state"] == "done")
    assert a.sessions()[0]["text"] == "답"


# ── 3 차: PC 에서 연 세션 골라 기기에 보이기 ──
import threading  # noqa: E402
import time  # noqa: E402

from hermes.agents import claude_history as ch  # noqa: E402

PC = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"


def pc_log(tmp_path, recs, sid=PC, age=3600, key="C--pc-proj"):
    p = tmp_path / "claude-home" / "projects" / key / (sid + ".jsonl")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in recs), encoding="utf-8")
    t = time.time() - age
    os.utime(p, (t, t))
    return p


def talk(cwd, me="예시 질문", reply="예시 답", done=True):
    recs = [{"type": "user", "message": {"role": "user", "content": me}, "cwd": str(cwd)}]
    if done:
        recs.append({"type": "assistant", "cwd": str(cwd), "message": {"role": "assistant", "stop_reason": "end_turn",
                                                                       "content": [{"type": "text", "text": reply}]}})
    return recs


def proj(tmp_path, name="pc-proj"):
    d = tmp_path / name
    d.mkdir(exist_ok=True)
    return d


def test_history_hides_brain_sessions_and_marks_picked(tmp_path):
    run = FakeRun([(0, ok_json("됨", "x"), "")])
    a = make(tmp_path, run)
    mine, _ = a.tell(None, "뇌가 연 세션")
    wait_until(lambda: not a.runner.busy(mine))
    work = tmp_path / "work"
    pc_log(tmp_path, talk(work), sid="bbbbbbbb-0000-0000-0000-000000000001", key="C--work", age=10)   # 뇌 작업 폴더
    pc_log(tmp_path, talk(proj(tmp_path)), sid=mine, key="elsewhere", age=20)                       # 뇌 runner 가 앎
    pc_log(tmp_path, talk(proj(tmp_path), "옛 질문"), sid="cccccccc-0000-0000-0000-000000000002", age=500)
    pc_log(tmp_path, talk(proj(tmp_path), "새 질문"), age=30)
    assert a.pick("cccccccc-0000-0000-0000-000000000002", True) is True
    rows = a.history()
    assert [(r["id"], r["title"], r["picked"]) for r in rows] == [(PC, "새 질문", False),
                                                                ("cccccccc-0000-0000-0000-000000000002", "옛 질문", True)]
    assert set(rows[0]) == {"id", "title", "cwd", "mtime", "state", "picked"}
    assert rows[0]["cwd"] == str(tmp_path / "pc-proj")
    one = a.history(limit=1)                                       # 목록 밖으로 밀린 고른 세션은 끝에 붙음
    assert [(r["id"], r["picked"]) for r in one] == [(PC, False), ("cccccccc-0000-0000-0000-000000000002", True)]


def test_pick_saves_limits_and_checks(tmp_path):
    a = make(tmp_path, FakeRun([]))
    pc_log(tmp_path, talk(proj(tmp_path)))
    assert a.pick(PC, True) is True and a.pick(PC, True) is True
    assert json.loads((tmp_path / "picked.json").read_text(encoding="utf-8")) == [PC]
    assert not (tmp_path / "picked.json.tmp").exists()
    assert a.pick("dddddddd-0000-0000-0000-000000000000", True) is False        # 기록 없음
    pc_log(tmp_path, talk(tmp_path / "work"), sid="eeeeeeee-0000-0000-0000-000000000000", key="C--work")
    assert a.pick("eeeeeeee-0000-0000-0000-000000000000", True) is False        # 뇌 작업 폴더 세션
    for bad in ("", "../x", "a b", "a*", "x" * 81, "가나"):
        with pytest.raises(ValueError):
            a.pick(bad, True)
    assert a.pick(PC, False) is True and a.pick(PC, False) is True
    assert json.loads((tmp_path / "picked.json").read_text(encoding="utf-8")) == []
    ids = ["ffffffff-0000-0000-0000-%012d" % i for i in range(21)]
    for i in ids:
        pc_log(tmp_path, talk(proj(tmp_path)), sid=i)
    assert [a.pick(i, True) for i in ids] == [True] * 20 + [False]  # 최대 20


def test_picked_row_and_detail_from_transcript(tmp_path):
    run = FakeRun([(0, ok_json("뇌 답", "x"), "")])
    a = make(tmp_path, run)
    brain, _ = a.tell(None, "뇌 말")
    wait_until(lambda: a.runner.rows()[0]["state"] == "done")
    recs = [{"type": "custom-title", "customTitle": "PC 에서 붙인 이름"}] + talk(proj(tmp_path), "첫 질문", "첫 답") \
        + talk(proj(tmp_path), "둘째 질문", "둘째\n답")
    p = pc_log(tmp_path, recs)
    assert [r["id"] for r in a.sessions()] == [brain]              # 고르기 전엔 안 보임
    a.pick(PC, True)
    rows = {r["id"]: r for r in a.sessions()}
    assert set(rows[PC]) - {"picked"} == set(rows[brain])                       # 행 칸 = runner.rows() 와 같은 모양
    r = rows[PC]
    assert (r["title"], r["state"], r["note"], r["text"], r["ask"], r["since"]) == \
        ("PC 에서 붙인 이름", "done", "둘째 답", "둘째\n답", "둘째 질문", None)
    assert 3590 <= r["age"] <= 3700
    assert a.detail(PC, 2) == ch.feed(p, 2)
    assert [t["me"] for t in a.detail(PC, 2)["feed"]] == ["둘째 질문", "첫 질문"]
    assert a.detail(brain)["feed"][0]["items"] == [{"t": "뇌 답", "final": True}]
    p.unlink()                                                     # 기록이 없어지면 행에서 빠짐
    assert [r["id"] for r in a.sessions()] == [brain]
    assert a.detail(PC) is None


def test_tell_picked_resumes_same_session_in_its_cwd(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    run = FakeRun([(0, ok_json("이어 받음", PC), ""), (0, ok_json("또", PC), "")])
    ended, asked = [], []
    a = make_p(tmp_path, run, mode="default", on_turn_end=ended.append,
               permit=lambda sid: asked.append(sid) or tmp_path / "permit" / (sid + ".json"))
    pc_log(tmp_path, talk(proj(tmp_path)))
    a.pick(PC, True)
    assert a.tell(PC, "이어서 해 줘") == (PC, None)
    wait_until(lambda: run.calls and not a.pc.busy(PC))
    c = run.calls[0]
    assert c["args"][:3] == [EXE, "-p", "이어서 해 줘"]
    assert c["args"][5:7] == ["--resume", PC]
    assert c["cwd"] == str(tmp_path / "pc-proj") and c["timeout"] == 99
    assert "ANTHROPIC_API_KEY" not in c["env"] and c["env"]["MCP_TOOL_TIMEOUT"] == "330000"
    assert c["env"]["HERMES_IN_BRAIN"] == "1"
    i = c["args"].index("--permission-mode")
    assert c["args"][i + 1] == "default" and "--mcp-config" in c["args"] and "--permission-prompt-tool" in c["args"]
    assert asked == [PC] and ended == [PC]
    assert a.runner.rows() == []                                   # 뇌 세션 목록엔 안 섞임
    a.tell(PC, "또")
    wait_until(lambda: len(run.calls) == 2 and not a.pc.busy(PC))
    assert run.calls[1]["args"][5:7] == ["--resume", PC] and run.calls[1]["cwd"] == str(tmp_path / "pc-proj")


def test_tell_picked_forked_id_is_error_and_keeps_native(tmp_path):
    # claude 판이 바뀌어 --resume 이 새 id 로 갈라지면 오류 · native 는 그대로 (다음에도 --resume PC)
    other = "99999999-0000-0000-0000-000000000000"
    run = FakeRun([(0, ok_json("갈라진 답", other), ""), (0, ok_json("됨", PC), "")])
    a = make(tmp_path, run)
    pc_log(tmp_path, talk(proj(tmp_path)))
    a.pick(PC, True)
    a.tell(PC, "x")
    wait_until(lambda: run.calls and not a.pc.busy(PC))
    r = next(x for x in a.sessions() if x["id"] == PC)
    assert r["state"] == "stalled" and r["note"] == "세션이 갈라졌어요 (새 id 99999999…) · PC 에서 확인해 주세요"
    assert a.pc.db[PC]["native"] == PC
    a.tell(PC, "y")
    wait_until(lambda: len(run.calls) == 2 and not a.pc.busy(PC))
    assert run.calls[1]["args"][5:7] == ["--resume", PC]
    assert next(x for x in a.sessions() if x["id"] == PC)["state"] == "done"


class Block:
    """멈출 때까지 도는 가짜 claude."""
    def __init__(self):
        self.calls, self.started = [], threading.Event()

    def __call__(self, args, cwd, env, timeout, cancel):
        self.calls.append({"args": args, "cwd": cwd})
        self.started.set()
        cancel.wait(5)
        raise Cancelled()


def test_picked_working_while_brain_writes_then_stop(tmp_path):
    run = Block()
    a = make(tmp_path, run)
    pc_log(tmp_path, talk(proj(tmp_path)))
    a.pick(PC, True)
    a.tell(PC, "길게")
    run.started.wait(2)
    r = next(x for x in a.sessions() if x["id"] == PC)
    assert r["state"] == "working" and r["note"] == "작업 중" and r["since"] is not None
    assert a.tell(PC, "다음") == (PC, None)                        # 뇌가 쓰는 중 = 덧막이 없이 대기열
    assert "대기 1" in next(x for x in a.sessions() if x["id"] == PC)["note"]
    assert a.stop(PC) is None
    wait_until(lambda: not a.pc.busy(PC))
    r = next(x for x in a.sessions() if x["id"] == PC)
    assert (r["state"], r["note"]) == ("stalled", "멈춤")
    assert len(run.calls) == 1
    assert a.stop(PC) == "일하는 중이 아니에요"


def test_tell_picked_queues_when_pc_window_writes(tmp_path, monkeypatch):
    # 1.5.0: PC 창에서 쓰는 중 = 오류 대신 뇌 대기열 (취소 가능) → PC 가 조용해지면 넣음
    monkeypatch.setattr(cc, "PUMP_S", 0.03)
    run = FakeRun([(0, ok_json("됨", PC), ""), (0, ok_json("됨", PC), ""), (0, ok_json("됨", PC), "")])
    a = make(tmp_path, run)
    notes = []
    a.on_msg = lambda *x: notes.append(x)
    d = proj(tmp_path)
    p = pc_log(tmp_path, talk(d), age=5)                           # 5 초 전에 바뀜 = PC 창에서 쓰는 중
    a.pick(PC, True)
    assert a.tell(PC, "x", mid="m1") == (PC, None)
    pc_log(tmp_path, talk(d, done=False), age=60)                  # 1 분 조용해도 PC 차례가 열려 있음
    assert next(x for x in a.sessions() if x["id"] == PC)["note"] == "PC 에서 작업 중"
    assert a.tell(PC, "y", mid="m2") == (PC, None)
    assert notes == [(PC, "m1", "queued", None), (PC, "m2", "queued", None)]
    time.sleep(0.15)
    assert run.calls == []                                         # 일하는 중엔 안 넣음
    assert a.unqueue(PC, "m2") is True and a.unqueue(PC, "m2") is False
    pc_log(tmp_path, talk(d), age=60)                              # PC 가 조용해짐 = 앱에 안 열린 세션 → claude -p
    wait_until(lambda: run.calls and not a.pc.busy(PC))
    assert len(run.calls) == 1 and run.calls[0]["args"][2] == "x" and run.calls[0]["args"][5:7] == ["--resume", PC]
    assert (PC, "m1", "got", None) in notes and not any(n[1] == "m2" and n[2] != "queued" for n in notes)
    wait_until(lambda: not a._pumping)                             # 대기열이 비면 뒤 스레드도 끝남
    end = a._pc_end[PC]
    os.utime(p, (end - 0.5, end - 0.5))                            # 방금 뇌 차례가 쓴 것 = 막지 않음
    assert a.tell(PC, "y") == (PC, None)
    wait_until(lambda: len(run.calls) == 2 and not a.pc.busy(PC))
    now = time.time() + 1
    os.utime(p, (now, now))                                        # 뇌 차례 뒤 PC 창이 씀 = 대기열
    assert a.tell(PC, "z", mid="m3") == (PC, None)
    assert notes[-1] == (PC, "m3", "queued", None) and len(run.calls) == 2
    a.pick(PC, False)                                              # 목록에서 빼면 대기열 말은 버림
    wait_until(lambda: notes[-1] == (PC, "m3", "drop", None))
    assert len(run.calls) == 2


def test_queued_pc_app_words_go_in_through_hook_together(tmp_path, monkeypatch):
    # PC 앱에서 일하는 중 = 뇌 대기열 → 차례가 끝나 훅이 기다리면 모아서 한 번에 (claude -p 안 띄움)
    monkeypatch.setattr(cc, "PUMP_S", 0.03)
    run = FakeRun([])
    got, ok = [], [False]
    a = make_p(tmp_path, run, hook=lambda sid, t: ok[0] and not got.append((sid, t)))
    notes = []
    a.on_msg = lambda *x: notes.append(x)
    d = proj(tmp_path)
    pc_log(tmp_path, talk(d, done=False), age=1)
    a.pick(PC, True)
    assert a.tell(PC, "하나", mid="m1") == (PC, None) and a.tell(PC, "둘", mid="m2") == (PC, None)
    time.sleep(0.1)
    assert got == [] and [n[2] for n in notes] == ["queued", "queued"]
    ok[0] = True                                                   # 차례가 끝나 훅이 기다림
    wait_until(lambda: got)
    assert got == [(PC, "하나\n\n둘")] and run.calls == []
    wait_until(lambda: (PC, "m2", "sent", "app") in notes)
    assert (PC, "m1", "sent", "app") in notes
    assert a.cut(PC, "끼어들기") == (PC, cc.NO_CUT)                 # PC 앱 차례는 못 멈춤


def test_cut_brain_turn_runs_new_words_first(tmp_path):
    run = Block()
    a = make(tmp_path, run)
    notes = []
    a.on_msg = lambda *x: notes.append(x)
    pc_log(tmp_path, talk(proj(tmp_path)))
    a.pick(PC, True)
    a.tell(PC, "길게", mid="m0")
    run.started.wait(2)
    a.tell(PC, "다음", mid="m1")
    run.started.clear()
    assert a.cut(PC, "급해", mid="m2") == (PC, None)
    wait_until(lambda: len(run.calls) == 2)
    assert run.calls[1]["args"][2] == "급해"                       # 끼어든 말이 먼저, 남은 말은 그 뒤
    assert a.pc.queued(PC) == ["m1"]
    a.stop(PC)
    wait_until(lambda: not a.pc.busy(PC) or len(run.calls) == 3)
    assert (PC, "m1", "drop", None) in notes or len(run.calls) == 3


def test_seen_finds_hook_words_in_transcript(tmp_path):
    a = make(tmp_path, FakeRun([]))
    d = proj(tmp_path)
    old = "2026-12-21T00:00:00.000Z"
    new = "2026-12-21T00:10:00.000Z"
    t_new = 1797811800.0                                           # new 의 epoch
    recs = [dict(talk(d, me="같은 말")[0], timestamp=old),
            {"type": "user", "timestamp": new, "cwd": str(d), "turnOrigin": "task_notification",
             "message": {"role": "user", "content": "<system-reminder>Stop hook blocking error from command \"Stop\": "
                                                    "[Hermes 기기] 답: 도면   검토\n해 줘</system-reminder>"}}]
    pc_log(tmp_path, recs, age=1)
    a.pick(PC, True)
    items = [("m1", "도면 검토 해 줘", t_new - 1), ("m2", "같은 말", t_new - 1), ("m3", "없는 말", 0)]
    assert a.seen(PC, items) == {"m1"}                             # 같은 말은 보낸 뒤 기록에만 (옛 차례는 안 침)
    assert a.seen("bbbbbbbb-0000-0000-0000-000000000000", items) == set()


def test_tell_picked_needs_session_folder(tmp_path):
    run = FakeRun([])
    a = make(tmp_path, run)
    gone = tmp_path / "gone"
    pc_log(tmp_path, talk(gone))
    a.pick(PC, True)
    assert a.tell(PC, "x") == (PC, cc.NO_DIR)
    assert a._turn(PC, PC, "x", [], threading.Event(), cwd=str(gone)) == (None, None, cc.NO_DIR)   # 돌기 직전에 없어짐
    assert run.calls == [] and not gone.exists()                   # 폴더를 새로 만들지 않음


def test_not_picked_goes_to_brain_runner(tmp_path):
    run = FakeRun([(0, ok_json("됨", "x"), "")])
    a = make(tmp_path, run)
    pc_log(tmp_path, talk(proj(tmp_path)))
    assert a.tell(PC, "x") == (PC, "없는 세션이에요")              # 안 고른 PC 세션엔 못 씀
    assert a.detail(PC) is None
    sid, _ = a.tell(None, "새 세션")
    wait_until(lambda: run.calls and not a.runner.busy(sid))
    assert run.calls[0]["cwd"] == str(tmp_path / "work") and run.calls[0]["args"][5:] == ["--session-id", sid]


def test_picked_file_unreadable_keeps_last_list(tmp_path):
    a = make(tmp_path, FakeRun([]))
    pc_log(tmp_path, talk(proj(tmp_path)))
    a.pick(PC, True)
    assert [r["id"] for r in a.sessions()] == [PC]
    (tmp_path / "picked.json").write_text("{깨짐", encoding="utf-8")   # 읽다 만 순간 같은 것
    assert [r["id"] for r in a.sessions()] == [PC]
    (tmp_path / "picked.json").unlink()
    assert a.sessions() == []


# ── 1.2: 클로드 계정 여럿 (계정 폴더 = CLAUDE_CONFIG_DIR) ──
TOKEN_ENV = "CLAUDE_CODE_OAUTH_TOKEN"


def login(d):
    d.mkdir(parents=True, exist_ok=True)
    (d / ".credentials.json").write_text("{}", encoding="utf-8")     # 가짜 로그인 파일 (내용 안 읽음)
    return d


def test_account_agent_key_name_and_env(tmp_path, monkeypatch):
    monkeypatch.setenv(TOKEN_ENV, "tok-test")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    acct = login(tmp_path / ".claude-work")
    run = FakeRun([(0, ok_json("됨", "x"), ""), (0, ok_json("안녕", "x"), "")])
    a = cc.ClaudeCodeAgent(tmp_path / "s.json", tmp_path / "work", which=lambda n: EXE, run=run,
                           claude_dir=acct, key="claude2", name="회사")
    assert (a.key, a.kind, a.name, a.label) == ("claude2", "claude", "회사", "클로드 코드")
    assert cc.ClaudeCodeAgent.key == "claude"                     # 다른 어댑터 (기본 계정) 는 그대로
    assert a.runner.key == "claude2"
    a.tell(None, "x")
    wait_until(lambda: run.calls and a.sessions()[0]["state"] == "done")
    env = run.calls[0]["env"]
    assert env["CLAUDE_CONFIG_DIR"] == str(acct)
    assert TOKEN_ENV not in env and "ANTHROPIC_API_KEY" not in env   # 환경 토큰이 폴더 로그인을 이기지 않게
    assert a.hello() == (True, "안녕")
    assert run.calls[1]["env"]["CLAUDE_CONFIG_DIR"] == str(acct) and TOKEN_ENV not in run.calls[1]["env"]
    assert a.auth() == "login"
    (acct / ".credentials.json").unlink()
    assert a.auth() == "none"                                     # 계정 폴더는 토큰을 안 씀


def test_main_agent_token_only_when_no_login_file(tmp_path, monkeypatch):
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.setattr(cc.Path, "home", lambda: tmp_path)
    monkeypatch.setenv(TOKEN_ENV, "tok-test")
    a = cc.ClaudeCodeAgent(tmp_path / "s.json", tmp_path / "work", which=lambda n: EXE, run=FakeRun([]))
    assert a.key == "claude" and a.name == ""
    assert a.env()[TOKEN_ENV] == "tok-test" and "CLAUDE_CONFIG_DIR" not in a.env()   # 토큰만 쓰는 사람
    assert a.auth() == "token"
    login(tmp_path / ".claude")
    assert TOKEN_ENV not in a.env() and "CLAUDE_CONFIG_DIR" not in a.env()           # 로그인 폴더가 이김
    assert a.auth() == "login"
    (tmp_path / ".claude" / ".credentials.json").unlink()
    monkeypatch.delenv(TOKEN_ENV)
    assert a.auth() == "none"


def test_history_reads_each_account_folder(tmp_path):
    main = cc.ClaudeCodeAgent(tmp_path / "a" / "s.json", tmp_path / "work", which=lambda n: EXE, run=FakeRun([]),
                              claude_dir=tmp_path / "claude-home")
    other = cc.ClaudeCodeAgent(tmp_path / "b" / "s.json", tmp_path / "work", which=lambda n: EXE, run=FakeRun([]),
                               claude_dir=tmp_path / ".claude-work", key="claude2")
    pc_log(tmp_path, talk(proj(tmp_path), "개인 질문"))
    p = tmp_path / ".claude-work" / "projects" / "C--pc-proj" / ("bbbbbbbb-1111-2222-3333-444444444444.jsonl")
    p.parent.mkdir(parents=True)
    p.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in talk(proj(tmp_path), "회사 질문")),
                 encoding="utf-8")
    assert [r["title"] for r in main.history()] == ["개인 질문"]
    assert [r["title"] for r in other.history()] == ["회사 질문"]
    assert other.pick(PC, True) is False                         # 다른 계정의 세션은 못 고름
    assert other.pick("bbbbbbbb-1111-2222-3333-444444444444", True) is True
    assert (tmp_path / "b" / "picked.json").is_file() and not (tmp_path / "a" / "picked.json").exists()


def test_tell_picked_goes_through_pc_app_hook(tmp_path):
    # 1.4.14: PC 앱에서 기다리는 세션 = 훅으로 넣고 claude -p 를 안 띄움 (같은 세션이 두 갈래로 안 갈라짐) · 훅이 못 받으면 원래 길
    run = FakeRun([(0, ok_json("됨", PC), "")])
    got, ok = [], [True]
    a = make_p(tmp_path, run, hook=lambda sid, t: got.append((sid, t)) or ok[0])
    pc_log(tmp_path, talk(proj(tmp_path)), age=60)
    a.pick(PC, True)
    f = str(tmp_path / "a.jpg")
    assert a.tell(PC, " 시험 알림 왔어 ", files=[f]) == (PC, None)
    assert got == [(PC, "시험 알림 왔어\n첨부: " + f)] and run.calls == []
    ok[0] = False
    assert a.tell(PC, "또") == (PC, None)
    wait_until(lambda: run.calls and not a.pc.busy(PC))
    assert run.calls[0]["args"][5:7] == ["--resume", PC] and got[-1] == (PC, "또")


def test_pc_hook_tell(monkeypatch):
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from hermes.agents import pc_hook
    seen = []
    state = {"sessions": [{"id": PC, "req": {"kind": "next", "status": "open"}},
                          {"id": "asking", "req": {"kind": "ask", "status": "open"}}, {"id": "working"}]}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def out(self, d):
            b = json.dumps(d).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            self.out(state if self.path == "/api/state" else {})

        def do_POST(self):
            seen.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            self.out({"ok": True, "how": "sent"})

    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    url = "http://127.0.0.1:%d" % s.server_address[1]
    try:
        monkeypatch.setenv("HERMES_HOOK_URL", url)
        assert pc_hook.tell(PC, "말") is True and seen == [("/api/tell", {"sid": PC, "text": "말"})]
        for sid in ("asking", "working", "모름"):                # 질문 중 · 일하는 중 · 관제탑이 모름 = 안 넣음
            assert pc_hook.tell(sid, "말") is False
        assert len(seen) == 1
        monkeypatch.setenv("HERMES_HOOK_URL", "http://192.0.2.1:8791")
        assert pc_hook.base_url() is None and pc_hook.tell(PC, "말") is False   # 이 PC 밖 주소는 안 씀
    finally:
        s.shutdown()
        s.server_close()
    monkeypatch.setenv("HERMES_HOOK_URL", url)
    assert pc_hook.tell(PC, "말") is False                                   # 관제탑 없음 = 원래 길
