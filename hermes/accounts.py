"""클로드 계정 여럿 (1.2). 계정 = 클로드 로그인 폴더 하나 (CLAUDE_CONFIG_DIR=<폴더> claude /login 으로 만든 것).

설정: agents.claude = 기본 계정 (기본 폴더), 더한 계정 = agents.claude2 · claude3 … 각각 {on, name, dir}.
찾기: 홈 폴더의 .claude* 폴더 중 로그인 파일 (.credentials.json) 이 있는 것 → 폴더마다
  claude auth status --json (안 되는 판이면 claude auth status 글) 을 CLAUDE_CONFIG_DIR=<폴더> 로,
  환경 토큰 (CLAUDE_CODE_OAUTH_TOKEN) · ANTHROPIC_* 없이 → 메일 · 요금제 · 로그인 끝나는 시각 (epoch 초) 만.
  토큰 · 출력 원문은 로그 · 파일 · 응답 어디에도 안 남김. claude 가 멈춰도 STATUS_S 초면 끔.
뒤 스레드 + 캐시 (웹앱 doctor 와 같은 방식) → 웹 화면은 기다리지 않음.
"""
import json
import logging
import os
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from .agents.claude_code import TOKEN_ENV, find_exe
from .agents.runner import run_cmd

log = logging.getLogger("hermes.accounts")
ACCT_RE = re.compile(r"^claude([2-9]|[1-9]\d+)$")      # 더한 계정 key (claude2 …)
LOGIN_FILE = ".credentials.json"
STATUS_S = 15                                          # claude auth status 하나 최대 초
TTL_S = 30                                             # 계정 목록을 다시 보는 간격 (계정 더하기 창 · 로그인 풀린 계정이 있을 때)
PEEK_S = 600                                           # 웹앱을 켜 둔 동안 로그인이 풀렸는지 다시 보는 간격
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}$")
PLAN_RE = re.compile(r"^[A-Za-z0-9_ .-]{1,40}$")
EMAIL_LINE = re.compile(r"^\s*Email:\s*(\S+)\s*$", re.M)
NONE = {"email": None, "plan": None, "expires": None}


def _thread(f):
    threading.Thread(target=f, name="hermes-accounts", daemon=True).start()


def _norm(p):
    return os.path.normcase(os.path.normpath(str(p)))


def label(d):
    """폴더 표시 이름 (.claude-work)."""
    return Path(d).name


def account_keys(cfg):
    """설정에 더한 계정 key (claude2 …) 번호 순. dir 이 없는 것은 계정 아님."""
    ags = cfg.get("agents") or {}
    ks = [k for k, v in ags.items() if ACCT_RE.match(k) and isinstance(v, dict) and v.get("dir")]
    return sorted(ks, key=lambda k: int(k[len("claude"):]))


def next_key(cfg, used=lambda k: False):
    """새 계정 key: 설정에 없고 옛 자료 폴더 (used) 도 없는 가장 작은 claudeN (빼고 다시 더한 계정이 옛 세션을 물려받지 않게)."""
    have = set(cfg.get("agents") or {})
    n = 2
    while "claude%d" % n in have or used("claude%d" % n):
        n += 1
    return "claude%d" % n


def scan(home):
    """홈의 .claude* 폴더 중 로그인 파일이 있는 것 (이름 순)."""
    try:
        ds = [p for p in Path(home).iterdir() if p.name.startswith(".claude") and p.is_dir()]
    except OSError:
        return []
    return sorted((p for p in ds if (p / LOGIN_FILE).is_file()), key=lambda p: p.name)


def _email(v):
    return v if isinstance(v, str) and EMAIL_RE.match(v) else None


def _plan(v):
    return v if isinstance(v, str) and PLAN_RE.match(v) else None


def _epoch(v):
    """loginExpiresAt (ISO 글 · 초 · 밀리초) → epoch 초 (정수) 또는 None."""
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, str):
        try:
            v = float(v)
        except ValueError:
            try:
                t = datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
            except ValueError:
                return None
            if t.tzinfo is None:
                t = t.replace(tzinfo=timezone.utc)
            return int(t.timestamp())
    if isinstance(v, (int, float)) and v > 0:
        return int(v / 1000 if v > 1e11 else v)
    return None


def parse_status(out):
    """claude auth status 출력 → {email, plan, expires} (그 밖의 칸은 버림). 모르는 모양이면 None.
    로그인이 풀렸다고 하면 빈 값 + out=True (로그인 파일은 남아 있을 수 있음, 1.6.13)."""
    s = (out or "").strip()
    d = None
    for cand in (s, s.splitlines()[-1] if s else ""):
        try:
            d = json.loads(cand)
            break
        except ValueError:
            continue
    if isinstance(d, dict):
        if d.get("loggedIn") is False:
            return dict(NONE, out=True)
        return {"email": _email(d.get("email")), "plan": _plan(d.get("subscriptionType")),
                "expires": _epoch(d.get("loginExpiresAt"))}
    m = EMAIL_LINE.search(s)
    return dict(NONE, email=_email(m.group(1))) if m else None


def status_env(d):
    env = {k: v for k, v in os.environ.items() if k != TOKEN_ENV and not k.startswith("ANTHROPIC_")}
    env["CLAUDE_CONFIG_DIR"] = str(d)
    return env


def check(d, exe, run=run_cmd, timeout=STATUS_S):
    """폴더 하나의 로그인 정보. 실패해도 예외 없이 빈 값 (출력 · 오류 글은 안 남김)."""
    if not exe:
        return dict(NONE)
    env = status_env(d)
    for args in ([exe, "auth", "status", "--json"], [exe, "auth", "status"]):   # --json 없는 옛 판 대비
        try:
            code, out, err = run(args, str(d), env, timeout, threading.Event())
        except Exception:
            log.warning("계정 확인 실패 %s", label(d))
            return dict(NONE)
        got = parse_status(out)
        if got is not None:
            return got
        if code == -1:                                 # 시간 초과 = 또 부르지 않음
            break
    log.warning("계정 확인: 모르는 출력 %s", label(d))
    return dict(NONE)


class Accounts:
    """계정 찾기 + 캐시. found() = 웹 계정 목록 (TTL_S 지나면 뒤에서 다시),
    peek() = 웹 상태 (처음 한 번 · 그 뒤 PEEK_S 마다, 로그인 풀린 계정이 있으면 TTL_S 마다)."""

    def __init__(self, home=None, exe=None, run=run_cmd, spawn=None, clock=time.time, extra=None,
                 make=None, used=None):
        self.home = Path(home) if home else Path.home()
        self.exe = exe or (lambda: find_exe("claude"))
        self.run, self.spawn, self.clock = run, spawn or _thread, clock
        self.extra = extra or list                     # 설정에 있는 계정 폴더 (홈 밖이어도 정보를 보게)
        self.make = make                               # key → 어댑터 (웹앱 계정 더하기)
        self.used = used or (lambda k: False)          # key 의 옛 자료 폴더가 있나
        self._lk = threading.Lock()
        self._at, self._list, self._busy = None, [], False
        self._out = set()                              # 클로드가 「로그인 안 됨」 이라고 한 폴더

    def _go(self, again):
        with self._lk:
            go = again and not self._busy
            if go:
                self._busy = True
        if go:
            try:
                self.spawn(self._scan)
            except Exception:
                log.exception("계정 찾기를 못 띄움")
                with self._lk:
                    self._busy = False
        with self._lk:
            return {"found": [dict(x) for x in self._list], "busy": self._busy}

    def found(self, again=False):
        with self._lk:
            old = self._at is None or self.clock() - self._at >= TTL_S
        return self._go(again or old)

    def peek(self):
        with self._lk:
            old = self._at is None or self.clock() - self._at >= (TTL_S if self._out else PEEK_S)
        return self._go(old)

    def out(self, d):
        """로그인 파일은 있어도 클로드가 로그인 안 됐다고 한 폴더인가 (아직 안 봤거나 못 물어봤으면 거짓)."""
        with self._lk:
            return _norm(d) in self._out

    def info(self, d):
        """폴더의 {email, plan, expires} (캐시, 못 봤으면 None)."""
        k = _norm(d)
        with self._lk:
            x = next((x for x in self._list if _norm(x["dir"]) == k), None)
        return {n: x[n] for n in NONE} if x else None

    def _dirs(self):
        out, seen = [], set()
        for d in scan(self.home) + [Path(x) for x in self.extra() if x]:
            k = _norm(d)
            if k not in seen and (d / LOGIN_FILE).is_file():
                seen.add(k)
                out.append(d)
        return out

    def _scan(self):
        got, bye = [], set()
        try:
            exe = self.exe()
            for d in self._dirs():
                x = check(d, exe, self.run)
                if x.pop("out", False):
                    bye.add(_norm(d))
                got.append(dict({"dir": str(d), "label": label(d)}, **x))
        except Exception:
            log.exception("계정 찾기 실패")
        finally:
            with self._lk:
                self._at, self._list, self._out, self._busy = self.clock(), got, bye, False
