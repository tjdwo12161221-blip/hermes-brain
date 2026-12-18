import os
import sys
import threading
import time

import pytest

from hermes.agents import runner
from tests.helpers import kill_pid, pid_alive, wait_until


def make(tmp_path, fn):
    return runner.Runner("t", tmp_path / "s.json", fn)


def state_of(r, sid):
    return next(x for x in r.rows() if x["id"] == sid)


def test_new_session_runs_and_finishes(tmp_path):
    calls = []

    def fn(sid, native, text, files, cancel):
        calls.append((sid, native, text, list(files)))
        return "답:" + text, "N1", None

    r = make(tmp_path, fn)
    sid, err = r.tell(None, "안녕")
    assert err is None and sid
    wait_until(lambda: state_of(r, sid)["state"] == "done")
    row = state_of(r, sid)
    assert row["title"] == "안녕"
    assert row["text"] == "답:안녕"
    assert row["ask"] == "안녕"
    assert row["note"] == "답:안녕"
    assert row["since"] is None
    assert calls == [(sid, None, "안녕", [])]
    d = r.detail(sid)
    assert d == {"id": sid, "feed": [{"me": "안녕", "me_imgs": [], "items": [{"t": "답:안녕", "final": True}]}], "more": False}


def test_second_turn_gets_native_id(tmp_path):
    seen = []

    def fn(sid, native, text, files, cancel):
        seen.append(native)
        return "ok", "N1", None

    r = make(tmp_path, fn)
    sid, _ = r.tell(None, "a")
    wait_until(lambda: state_of(r, sid)["state"] == "done")
    r.tell(sid, "b")
    wait_until(lambda: len(seen) == 2 and state_of(r, sid)["state"] == "done")
    assert seen == [None, "N1"]
    d = r.detail(sid, n=5)
    assert [t["me"] for t in d["feed"]] == ["b", "a"]
    assert r.detail(sid, n=1)["more"] is True


def test_busy_session_queues(tmp_path):
    go = threading.Event()
    order = []

    def fn(sid, native, text, files, cancel):
        order.append(text)
        if text == "1":
            go.wait(5)
        return "r" + text, None, None

    r = make(tmp_path, fn)
    sid, _ = r.tell(None, "1")
    wait_until(lambda: order == ["1"])
    row = state_of(r, sid)
    assert row["state"] == "working" and row["since"] is not None
    assert r.tell(sid, "2") == (sid, None)
    assert "대기 1" in state_of(r, sid)["note"]
    go.set()
    wait_until(lambda: state_of(r, sid)["state"] == "done")
    assert order == ["1", "2"]
    assert state_of(r, sid)["text"] == "r2"


def test_stop_cancels_and_clears_queue(tmp_path):
    started = threading.Event()

    def fn(sid, native, text, files, cancel):
        started.set()
        if cancel.wait(5):
            raise runner.Cancelled()
        return "안 옴", None, None

    r = make(tmp_path, fn)
    sid, _ = r.tell(None, "길게")
    started.wait(2)
    r.tell(sid, "다음")
    assert r.stop(sid) is None
    wait_until(lambda: state_of(r, sid)["state"] == "stalled")
    row = state_of(r, sid)
    assert row["note"] == "멈춤"
    assert len(r.detail(sid, n=5)["feed"]) == 1          # 대기열 「다음」 은 안 돌아감
    assert r.stop(sid) == "일하는 중이 아니에요"


def test_error_and_exception_become_stalled(tmp_path):
    def fn(sid, native, text, files, cancel):
        if text == "boom":
            raise RuntimeError("터짐")
        return None, None, "한도 초과"

    r = make(tmp_path, fn)
    a, _ = r.tell(None, "x")
    b, _ = r.tell(None, "boom")
    wait_until(lambda: state_of(r, a)["state"] == "stalled" and state_of(r, b)["state"] == "stalled")
    assert state_of(r, a)["note"] == "한도 초과"
    assert "터짐" in state_of(r, b)["note"]
    assert r.detail(a)["feed"][0]["items"] == [{"t": "[오류] 한도 초과", "final": True}]


def test_empty_text_and_unknown_session(tmp_path):
    r = make(tmp_path, lambda *a: ("x", None, None))
    assert r.tell(None, "  ")[1] == "빈 말이에요"
    assert r.tell("없음", "a")[1] == "없는 세션이에요"
    assert r.detail("없음") is None


def test_persist_and_mark_interrupted(tmp_path):
    go = threading.Event()

    def fn(sid, native, text, files, cancel):
        go.wait(5)
        return "끝", "N", None

    r1 = make(tmp_path, fn)
    sid, _ = r1.tell(None, "a")
    # 일꾼이 「도는 차례」 를 파일에 쓸 때까지 (tell 직후엔 아직 차례 줄이 없을 수 있음)
    def has_open_turn():
        try:
            return '"end": null' in (tmp_path / "s.json").read_text(encoding="utf-8")
        except OSError:                           # 윈도우: 바꿔치기 순간에는 못 읽을 수 있음
            return False

    wait_until(has_open_turn)
    r2 = make(tmp_path, fn)                       # 뇌가 다시 켜진 것처럼 같은 파일을 다시 읽음
    row = state_of(r2, sid)
    assert row["state"] == "stalled" and "중단" in row["note"]
    go.set()


def test_files_passed_through(tmp_path):
    got = []

    def fn(sid, native, text, files, cancel):
        got.append(list(files))
        return "ok", None, None

    r = make(tmp_path, fn)
    sid, _ = r.tell(None, "사진", files=["C:/a.jpg"])
    wait_until(lambda: got)
    assert got == [["C:/a.jpg"]]


def test_run_cmd_ok(tmp_path):
    # 자식 파이썬은 파이프로 cp949 를 낼 수 있어 영문으로 시험 (claude · agy 는 UTF-8 로 냄)
    code, out, err = runner.run_cmd([sys.executable, "-c", "print('hi')"], str(tmp_path / "w"), None, 30, threading.Event())
    assert code == 0 and out.strip() == "hi"
    assert (tmp_path / "w").is_dir()


def test_run_cmd_cancel_kills(tmp_path):
    ev = threading.Event()
    threading.Timer(0.3, ev.set).start()
    t0 = time.monotonic()
    try:
        runner.run_cmd([sys.executable, "-c", "import time; time.sleep(30)"], str(tmp_path), None, 60, ev)
        raise AssertionError("멈춰야 함")
    except runner.Cancelled:
        pass
    assert time.monotonic() - t0 < 10


def test_run_cmd_timeout(tmp_path):
    code, out, err = runner.run_cmd([sys.executable, "-c", "import time; time.sleep(30)"], str(tmp_path), None, 0.5, threading.Event())
    assert code == -1 and err == "시간 초과"


def test_run_cmd_stdin_closed(tmp_path):
    code, out, err = runner.run_cmd([sys.executable, "-c", "import sys; print(repr(sys.stdin.read()))"], str(tmp_path), None, 30, threading.Event())
    assert out.strip() == "''"


def test_safe_arg():
    assert runner.safe_arg("-rf 지워") == " -rf 지워"
    assert runner.safe_arg("안녕") == "안녕"


def test_one_line():
    assert runner.one_line("a\n  b", 10) == "a b"
    assert runner.one_line("가" * 20, 5) == "가가가가…"


def test_lone_surrogate_in_reply_and_text_cleaned(tmp_path):
    # CLI 의 JSON 출력 속 "\ud83d" 같은 짝 없는 대리 문자 → 저장 전에 U+FFFD
    def fn(sid, native, text, files, cancel):
        return "답 \ud83d", "N\udc00", "경고 \ud800"

    r = make(tmp_path, fn)
    sid, err = r.tell(None, "hi \ud83d")
    assert err is None
    wait_until(lambda: not r.busy(sid))
    t = r.db[sid]["turns"][0]
    assert (t["me"], t["reply"], t["err"]) == ("hi \ufffd", "답 \ufffd", "경고 \ufffd")
    assert r.db[sid]["native"] == "N\ufffd"
    (tmp_path / "s.json").read_text(encoding="utf-8").encode("utf-8")


def test_save_failure_does_not_stop_worker(tmp_path, monkeypatch):
    # 저장이 OSError 가 아닌 오류로 실패해도 (예: UnicodeEncodeError) 일꾼은 돌고 「작업 중」 에 안 갇힘
    def bad(path, text):
        raise UnicodeEncodeError("utf-8", "x", 0, 1, "surrogates not allowed")

    monkeypatch.setattr(runner, "write_atomic", bad)
    r = make(tmp_path, lambda *a: ("ok", None, None))
    sid, err = r.tell(None, "a")
    assert err is None
    wait_until(lambda: state_of(r, sid)["state"] == "done")


def test_tell_right_after_stop_is_not_dropped(tmp_path):
    # 멈춤 직후 (끄는 중) 보낸 말은 「대기」 로 받았으면 실제로 돌아야 함
    seen = []

    def fn(sid, native, text, files, cancel):
        seen.append((text, cancel.is_set()))
        if text == "길게":
            cancel.wait(5)
            time.sleep(0.3)                          # run_cmd 가 프로세스를 끄는 시간
            raise runner.Cancelled()
        return "re:" + text, None, None

    r = make(tmp_path, fn)
    sid, _ = r.tell(None, "길게")
    wait_until(lambda: seen)
    assert r.stop(sid) is None
    assert r.tell(sid, "다음") == (sid, None) and r.busy(sid)
    wait_until(lambda: not r.busy(sid))
    assert seen == [("길게", False), ("다음", False)]
    assert [(t["me"], t["reply"], t["err"]) for t in r.db[sid]["turns"]] == [("길게", None, "멈춤"), ("다음", "re:다음", None)]


def _tree_child(pidf):
    # 자식이 손자 (도구 · 훅 흉내) 를 띄우고, 손자가 표준 출력 파이프를 쥔 채 잠듦
    return ("import subprocess, sys, time\n"
            "subprocess.Popen([sys.executable, '-c', 'import os, time; open(r\"%s\", \"w\").write(str(os.getpid())); time.sleep(60)'], stdout=1)\n"
            "time.sleep(60)\n" % pidf.as_posix())


@pytest.mark.skipif(os.name != "nt", reason="윈도우 전용 (taskkill /T)")
@pytest.mark.parametrize("how", ["cancel", "timeout"])
def test_run_cmd_kills_grandchildren(tmp_path, how):
    pidf = tmp_path / "gc.pid"
    cancel = threading.Event()
    got = {}

    def go():
        try:
            got["r"] = runner.run_cmd([sys.executable, "-c", _tree_child(pidf)], str(tmp_path), None,
                                      60 if how == "cancel" else 3, cancel)
        except runner.Cancelled:
            got["r"] = "멈춤"
        got["t"] = time.monotonic()

    th = threading.Thread(target=go, daemon=True)
    th.start()
    pid = None
    try:
        pid = int(wait_until(lambda: pidf.exists() and pidf.read_text().strip(), timeout=20))
        t0 = time.monotonic()
        if how == "cancel":
            cancel.set()
        th.join(15)
        assert not th.is_alive()
        assert got["r"] == ("멈춤" if how == "cancel" else (-1, "", "시간 초과"))
        assert got["t"] - t0 < 3 + (3 if how == "timeout" else 0)   # 손자 파이프 때문에 5 초씩 안 기다림
        wait_until(lambda: not pid_alive(pid), timeout=3)
    finally:
        if pid and pid_alive(pid):
            kill_pid(pid)


def test_add_existing_session_passes_cwd(tmp_path):
    # 3 차: 밖에서 만든 세션 (PC 클로드 세션) 을 등록 → 그 세션만 run_fn(..., cwd=) 로 부름
    calls = []

    def fn(sid, native, text, files, cancel, cwd=None):
        calls.append((sid, native, text, cwd))
        return "답", native, None

    r = make(tmp_path, fn)
    assert r.tell("pc-1", "a")[1] == "없는 세션이에요"
    r.add("pc-1", "PC 세션", native="pc-1", cwd=tmp_path / "proj")
    assert r.tell("pc-1", "a") == ("pc-1", None)
    wait_until(lambda: not r.busy("pc-1") and calls)
    r.add("pc-1", "다른 이름", native="바뀌면 안 됨", cwd=tmp_path / "proj2")    # 있으면 cwd 만 새로
    r.tell("pc-1", "b")
    wait_until(lambda: len(calls) == 2 and not r.busy("pc-1"))
    new, _ = r.tell(None, "c")
    wait_until(lambda: len(calls) == 3 and not r.busy(new))
    assert calls == [("pc-1", "pc-1", "a", str(tmp_path / "proj")), ("pc-1", "pc-1", "b", str(tmp_path / "proj2")),
                     (new, None, "c", None)]
    assert state_of(r, "pc-1")["title"] == "PC 세션"
    assert make(tmp_path, fn).db["pc-1"]["cwd"] == str(tmp_path / "proj2")   # 다시 켜도 남음


def test_old_run_fn_without_cwd_still_called(tmp_path):
    # cwd 를 안 준 세션은 옛 부름 그대로 (agy · echo 의 run_fn 은 cwd 인자가 없음)
    r = make(tmp_path, lambda sid, native, text, files, cancel: ("ok", None, None))
    sid, _ = r.tell(None, "a")
    wait_until(lambda: state_of(r, sid)["state"] == "done")
    assert state_of(r, sid)["text"] == "ok"
