import json
import os
import shutil

import pytest

from hermes.agents import gemini_agy as ga
from tests.helpers import wait_until

EXE = r"C:\tools\agy.exe"


class FakeRun:
    def __init__(self, outs):
        self.outs, self.calls = list(outs), []

    def __call__(self, args, cwd, env, timeout, cancel):
        self.calls.append({"args": args, "cwd": cwd, "env": env})
        return self.outs.pop(0)


def make(tmp_path, run, consent=True, which=lambda n: EXE, fallback=None):
    return ga.GeminiAgyAgent(tmp_path / "s.json", tmp_path / "work", consent=lambda: consent,
                             timeout=99, which=which, run=run,
                             fallback=fallback or tmp_path / "없음" / "agy.exe")


def test_exe_found_at_install_folder_when_not_on_path(tmp_path):
    # 설치 직후엔 PATH 가 새 창에서만 바뀜 → 기본 설치 위치 (~/.agy/bin/agy.exe) 도 봄
    f = tmp_path / ".agy" / "bin" / "agy.exe"
    f.parent.mkdir(parents=True)
    f.write_bytes(b"")
    assert make(tmp_path, FakeRun([]), which=lambda n: None, fallback=f).exe() == str(f)
    assert make(tmp_path, FakeRun([]), which=lambda n: None).exe() is None


def test_status_order(tmp_path):
    assert make(tmp_path, FakeRun([]), which=lambda n: None).status()[0] == "missing"
    assert make(tmp_path, FakeRun([]), consent=False).status()[0] == "off"
    assert make(tmp_path, FakeRun([(1, "", "Error: not signed in")])).status()[0] == "logged_out"
    run = FakeRun([(0, "signed in", "")])
    assert make(tmp_path, run).status() == ("ready", "")
    assert run.calls[0]["args"] == [EXE, "login", "--status"]


def test_first_then_conversation(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    run = FakeRun([(0, json.dumps({"conversation_id": "conv-123", "result": "안녕하세요"}), ""),
                   (0, json.dumps({"conversation_id": "conv-123", "result": "또 봐요"}), "")])
    a = make(tmp_path, run)
    sid, _ = a.tell(None, "안녕")
    wait_until(lambda: a.sessions()[0]["state"] == "done")
    first = run.calls[0]
    assert first["args"] == [EXE, "-p", "안녕", "--output-format", "json", "--dangerously-skip-permissions"]
    assert first["cwd"] == str(tmp_path / "work")
    assert "GEMINI_API_KEY" not in first["env"]
    assert first["env"]["HERMES_IN_BRAIN"] == "1"                  # 이 대화 안에서 hermes update 막기
    a.tell(sid, "또")
    wait_until(lambda: len(run.calls) == 2 and a.sessions()[0]["state"] == "done")
    assert run.calls[1]["args"][-2:] == ["--conversation", "conv-123"]
    assert a.sessions()[0]["text"] == "또 봐요"


def test_no_consent_turn_refused(tmp_path):
    run = FakeRun([])
    a = make(tmp_path, run, consent=False)
    a.tell(None, "x")
    wait_until(lambda: a.sessions()[0]["state"] == "stalled")
    assert run.calls == []
    assert "동의" in a.sessions()[0]["note"]


def test_parse_variants():
    assert ga.parse_agy(0, json.dumps({"conversationId": "c1", "response": "답"}), "") == ("답", "c1", None)
    assert ga.parse_agy(0, "로그\n" + json.dumps({"conversation_id": "c2", "text": "답2"}), "") == ("답2", "c2", None)
    assert ga.parse_agy(1, json.dumps({"conversation_id": "c3", "error": "quota"}), "") == (None, "c3", "quota")
    assert ga.parse_agy(0, json.dumps({"conversation_id": "c4"}), "")[2] == "agy 답 모양을 모르겠어요"
    assert ga.parse_agy(1, "", "Error: not signed in")[2] == "Error: not signed in"


def test_bad_conversation_id_ignored():
    text, conv, err = ga.parse_agy(0, json.dumps({"conversation_id": "../x y", "result": "답"}), "")
    assert (text, conv, err) == ("답", None, None)


def test_caps():
    assert ga.GeminiAgyAgent.caps == {"ask": False, "photo": False}


@pytest.mark.skipif(os.name != "nt", reason="윈도우 전용 (.exe)")
def test_exe_found_behind_cmd_shim(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    (a / "agy.cmd").write_text("@echo off\n")
    (b / "agy.exe").write_bytes(b"MZ")
    path = os.pathsep.join([str(a), str(b)])
    assert ga.find_exe("agy", lambda n: shutil.which(n, path=path)) == str(b / "agy.exe")


def test_parse_real_agy_shape():
    # 12/18 진짜 `agy -p … --output-format json` 출력 모양 (id 는 가짜로 바꿈)
    out = json.dumps({"conversation_id": "00000000-1111-2222-3333-444444444444", "status": "SUCCESS",
                      "response": "안녕", "duration_seconds": 4.2, "num_turns": 1,
                      "usage": {"input_tokens": 10, "output_tokens": 2, "thinking_tokens": 0,
                                "cache_read_tokens": 0, "total_tokens": 12}}, ensure_ascii=False)
    assert ga.parse_agy(0, out, "") == ("안녕", "00000000-1111-2222-3333-444444444444", None)
