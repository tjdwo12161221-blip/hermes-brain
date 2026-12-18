import os
import subprocess
import sys
from pathlib import Path

import pytest

from hermes import winjob
from tests.helpers import kill_pid, pid_alive, wait_until

ROOT = Path(__file__).resolve().parent.parent

# hermes run 을 기기 문 없이 띄우고, 뇌가 켜진 뒤 Ctrl+C (SIGINT) 를 넣음
RUN = r'''
import signal, sys, threading, time
from hermes import cli, winjob

started = threading.Event()

class Srv:
    server_address = ("127.0.0.1", 1)
    def shutdown(self):
        print("shutdown", flush=True)
    def server_close(self):
        pass

def start(cfg, host=None, port=None):
    started.set()
    return None, Srv()

def fire():
    started.wait(20)
    time.sleep(0.5)
    signal.raise_signal(signal.SIGINT)

cli.start = start
winjob.kill_children_on_exit = lambda: print("job", flush=True) or True
threading.Thread(target=fire, daemon=True).start()
sys.exit(cli.main(["run"]))
'''


def run_py(code, tmp_path, timeout=30):
    env = dict(os.environ, HERMES_DATA=str(tmp_path), PYTHONPATH=str(ROOT), PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, "-c", code], cwd=str(ROOT), env=env, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=timeout)


def test_run_stops_on_ctrl_c(tmp_path):
    # 윈도우: 시간 없는 Event().wait() 는 Ctrl+C 를 못 받아 안 꺼짐
    try:
        p = run_py(RUN, tmp_path, timeout=20)
    except subprocess.TimeoutExpired:
        raise AssertionError("Ctrl+C 로 안 꺼짐")
    assert p.returncode == 0, p.stderr
    assert "shutdown" in p.stdout
    assert p.stdout.index("job") < p.stdout.index("shutdown")      # run 은 시작 전에 작업 개체에 들어감


@pytest.mark.skipif(os.name != "nt", reason="윈도우 전용 (작업 개체)")
def test_children_die_with_brain(tmp_path):
    # 뇌가 꺼지면 claude · agy 와 그 자식도 같이 꺼짐 (고아로 안 남음)
    pidf = tmp_path / "gc.pid"
    code = ("import os, subprocess, sys, time\n"
            "from hermes import winjob\n"
            "print(winjob.kill_children_on_exit(), flush=True)\n"
            "subprocess.Popen([sys.executable, '-c', 'import os, time; open(r\"%s\", \"w\").write(str(os.getpid())); time.sleep(60)'],"
            " stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
            "t = time.monotonic()\n"
            "while time.monotonic() - t < 20 and not (os.path.exists(r'%s') and open(r'%s').read().strip()):\n"
            "    time.sleep(0.05)\n" % ((pidf.as_posix(),) * 3))
    pid = None
    try:
        p = run_py(code, tmp_path)
        assert p.stdout.strip() == "True", p.stderr
        pid = int(pidf.read_text())
        wait_until(lambda: not pid_alive(pid), timeout=3)
    finally:
        if pid and pid_alive(pid):
            kill_pid(pid)


def test_kill_children_on_exit_never_raises(monkeypatch):
    def boom(*a, **kw):
        raise OSError("kernel32 없음")

    monkeypatch.setattr(winjob.ctypes, "WinDLL", boom, raising=False)
    assert winjob.kill_children_on_exit() is False
