import time


def wait_until(fn, timeout=5.0, step=0.02):
    """fn() 이 참이 될 때까지 기다림. 못 되면 AssertionError."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        v = fn()
        if v:
            return v
        time.sleep(step)
    raise AssertionError("시간 안에 안 됨")


def pid_alive(pid):
    """윈도우: 그 번호의 프로세스가 아직 있나 (tasklist)."""
    import subprocess
    out = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/NH", "/FO", "CSV"], capture_output=True,
                         text=True, errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    return ('"%d"' % pid) in out


def kill_pid(pid):
    """시험이 띄운 프로세스 뒷정리."""
    import subprocess
    subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
