"""클로드 로그인을 앱에서 (1.6.14): claude auth login 을 뒤에서 돌리고, 화면엔 로그인 주소와 코드 칸만.

start() → claude 가 알려 준 로그인 주소 · send(코드) → 됐나 · stop() = 그만두기 (LOGIN_S 지나면 저절로).
비밀번호 · 승인은 사람이 클로드 화면에서 직접 함. 코드는 claude 에 한 번 넘기고 버림 (로그 · 파일 · 응답에 안 남김),
토큰은 claude 가 자기 폴더에 적음 (뇌는 안 읽음). 한 번에 로그인 하나 · 새로 시작하면 앞 것은 그만둠.
"""
import logging
import os
import re
import shutil
import subprocess
import threading
import time
import types
from pathlib import Path

from .accounts import LOGIN_FILE, label
from .agents.claude_code import find_exe
from .agents.runner import kill_tree

log = logging.getLogger("hermes.signin")
URL_S, CODE_S, LOGIN_S = 20, 45, 600                   # 주소 기다림 · 코드 확인 기다림 · 로그인 하나의 수명 (초)
OUT_MAX = 64 * 1024
URL_RE = re.compile(r"(https://(?:[a-z0-9-]+\.)*(?:claude\.ai|claude\.com|anthropic\.com)/[\x21-\x7e]+)\s")   # 클로드 주소만
CODE_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_#.~=+/-]{7,2047}")


def _cmd():
    exe = find_exe("claude")
    return [exe] if exe else None


def _no_browser():
    """claude 가 PC 브라우저를 멋대로 열지 않게: BROWSER = 주소를 받고 그냥 끝나는 프로그램."""
    if os.name == "nt":
        return os.path.join(os.environ.get("SystemRoot") or r"C:\Windows", "System32", "where.exe")
    return "true"


class SignIn:
    def __init__(self, cmd=_cmd, url_s=URL_S, code_s=CODE_S, login_s=LOGIN_S):
        self.cmd, self.url_s, self.code_s, self.login_s = cmd, url_s, code_s, login_s
        self._lk = threading.Lock()
        self._cur = None

    def start(self, d, env, key="", name="", made=False):
        """폴더 d 에 로그인 시작 → 로그인 주소 (안 되면 None). made = 이 로그인 때문에 만든 폴더 (안 되면 지움)."""
        self.stop()
        c = types.SimpleNamespace(p=None, dir=Path(d), key=key, name=name, made=made, url=None, busy=False, timer=None)
        try:
            args = self.cmd()
            if args:
                c.p = subprocess.Popen(args + ["auth", "login", "--claudeai"], cwd=str(d), env=dict(env, BROWSER=_no_browser()),
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as e:
            log.warning("로그인을 못 띄움 %s: %s", label(d), type(e).__name__)
        if c.p is None:
            self._end(c)
            return None
        buf, got = bytearray(), threading.Event()

        def read():
            while True:
                b = c.p.stdout.read1(4096)
                if not b:
                    break
                if len(buf) < OUT_MAX:
                    buf.extend(b)
                    m = None if c.url else URL_RE.search(buf.decode("utf-8", "replace"))
                    if m:
                        c.url = m.group(1)
                        got.set()
            got.set()
        threading.Thread(target=read, name="hermes-signin", daemon=True).start()
        got.wait(self.url_s)
        if not c.url:
            log.warning("로그인 주소가 안 나옴 %s", label(d))
            self._end(c)
            return None
        c.timer = threading.Timer(self.login_s, self._end, (c,))
        c.timer.daemon = True
        with self._lk:
            old, self._cur = self._cur, c
        if old:
            self._end(old)
        c.timer.start()
        log.info("클로드 로그인 시작: %s", label(d))
        return c.url

    def state(self):
        with self._lk:
            c = self._cur
            return {"key": c.key, "name": c.name, "url": c.url} if c else None

    def send(self, code):
        """코드 넣기 → ("ok", {key, name, dir}) · ("bad" 안 맞음 | "slow" 답 없음 | "shape" 코드 모양 아님 | "busy" | "gone", None)."""
        code = "".join(code.split())
        with self._lk:
            c = self._cur
            if c is None:
                return "gone", None
            if c.busy:
                return "busy", None
            if not CODE_RE.fullmatch(code):
                return "shape", None
            c.busy = True
        try:
            c.p.stdin.write(code.encode("ascii") + b"\n")
            c.p.stdin.flush()
            rc = c.p.wait(self.code_s)
        except subprocess.TimeoutExpired:
            rc = None
        except OSError:                                # 이미 끝남
            rc = -1
        ok = rc == 0 and (c.dir / LOGIN_FILE).is_file()
        self._end(c, keep=ok)
        log.info("클로드 로그인 %s: %s", "됨" if ok else "안 됨", label(c.dir))
        return ("ok", {"key": c.key, "name": c.name, "dir": c.dir}) if ok else ("slow" if rc is None else "bad", None)

    def stop(self):
        with self._lk:
            c = self._cur
        if c:
            self._end(c)

    def _end(self, c, keep=False):
        with self._lk:
            if self._cur is c:
                self._cur = None
        if c.timer:
            c.timer.cancel()
        if c.p is not None and c.p.poll() is None:
            kill_tree(c.p)
            try:
                c.p.wait(5)
            except subprocess.TimeoutExpired:
                log.warning("로그인 프로세스가 안 꺼짐 %s", c.p.pid)
        if c.made and not keep and not (c.dir / LOGIN_FILE).is_file():
            for _ in range(5):                         # 막 꺼진 claude 가 파일을 잠깐 쥐고 있을 수 있음
                shutil.rmtree(c.dir, ignore_errors=True)
                if not c.dir.exists():
                    break
                time.sleep(0.2)
