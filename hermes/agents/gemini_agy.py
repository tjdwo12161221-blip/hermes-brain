"""제미나이 어댑터 (Antigravity CLI agy). 1 차 = 뇌가 연 대화만.

새 대화 = agy -p <말> --output-format json --dangerously-skip-permissions → 답의 대화 id 를 기억
이어 가기 = 같은 명령 + --conversation <id>
켤 때 동의 (설정 agents.gemini.consent) 전에는 상태 "off", 차례도 안 돌림.
동의 = 「묻지 않고 실행」 (agy -p 는 허락을 물을 화면이 없음) · 계정 제재 가능성 안내는 2 차 웹앱 동의 화면에.
입력 닫음 · API 키 환경 변수 지움 (사용자 로그인으로만) · HERMES_IN_BRAIN=1 (update 막기). 사진은 시험 전까지 안 받음.
"""
import json
import os
import re
import shutil
import threading
from pathlib import Path

from .base import Agent
from .runner import Runner, one_line, run_cmd, safe_arg
from ..update import IN_BRAIN

DROP_ENV = ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GOOGLE_GENAI_USE_VERTEXAI", "GOOGLE_APPLICATION_CREDENTIALS", "AGY_ADC_AUTH")
TEXT_KEYS = ("response", "result", "text", "output")       # 12/18 진짜 출력 = response (나머지는 다른 판 대비)
CONV_KEYS = ("conversation_id", "conversationId")
CONV_RE = re.compile(r"^[A-Za-z0-9_\-]{1,100}$")
HELLO = "안녕이라고 한 단어로만 답해"


def find_exe(name, which=shutil.which):
    if os.name == "nt":                                  # PATH 에서 npm 의 name.cmd 가 앞에 있어도 .exe 를 찾게
        p = which(name + ".exe")
        return str(p) if p and str(p).lower().endswith(".exe") else None
    p = which(name)
    return str(p) if p else None


def parse_agy(code, out, err):
    """agy --output-format json 출력 → (답, 대화 id, 오류)."""
    d = None
    s = (out or "").strip()
    for cand in (s, s.splitlines()[-1] if s else ""):
        try:
            d = json.loads(cand)
            break
        except ValueError:
            continue
    if not isinstance(d, dict):
        return None, None, one_line(err or out or ("agy 종료 코드 %s" % code), 200)
    conv = next((str(d[k]) for k in CONV_KEYS if d.get(k)), None)
    if conv and not CONV_RE.match(conv):
        conv = None
    if d.get("is_error") or d.get("error"):
        return None, conv, one_line(d.get("error") or d.get("result") or "오류", 200)
    text = next((d[k] for k in TEXT_KEYS if isinstance(d.get(k), str)), None)
    if text is None:
        return None, conv, "agy 답 모양을 모르겠어요"
    return text, conv, None


class GeminiAgyAgent(Agent):
    key = "gemini"
    label = "제미나이"
    caps = {"ask": False, "photo": False}

    def __init__(self, store, work, consent, timeout=1800, which=shutil.which, run=run_cmd, fallback=None):
        self.work, self.consent, self.timeout, self.which, self.run = Path(work), consent, timeout, which, run
        # 설치 직후엔 PATH 가 새 창에서만 바뀜 → 기본 설치 위치도 봄
        self.fallback = Path(fallback) if fallback else Path.home() / ".agy" / "bin" / "agy.exe"
        self.runner = Runner(self.key, store, self._run)

    def exe(self):
        p = find_exe("agy", self.which)
        if not p and os.name == "nt" and self.fallback.is_file():
            p = str(self.fallback)
        return p

    def env(self):
        env = {k: v for k, v in os.environ.items() if k not in DROP_ENV}
        env[IN_BRAIN] = "1"                              # 이 대화 안에서 hermes update 를 막는 표시 (update.run)
        return env

    def _args(self, exe, text, conv):
        args = [exe, "-p", safe_arg(text), "--output-format", "json", "--dangerously-skip-permissions"]
        return args + (["--conversation", conv] if conv else [])

    def _run(self, sid, native, text, files, cancel):
        exe = self.exe()
        if not exe:
            return None, None, "agy 를 못 찾아요"
        if not self.consent():
            return None, None, "PC 웹앱에서 제미나이 켜기 동의가 필요해요"
        code, out, err = self.run(self._args(exe, text, native), str(self.work), self.env(), self.timeout, cancel)
        return parse_agy(code, out, err)

    def sessions(self):
        return self.runner.rows()

    def detail(self, sid, n=1):
        return self.runner.detail(sid, n)

    def tell(self, sid, text, files=(), mid=None):
        return self.runner.tell(sid, text, (), mid)     # 사진은 아직 안 넘김 (caps.photo = False)

    def stop(self, sid):
        return self.runner.stop(sid)

    def status(self):
        exe = self.exe()
        if not exe:
            return "missing", "agy 가 없어요"
        if not self.consent():
            return "off", "PC 웹앱에서 제미나이 켜기 동의가 필요해요"
        code, out, err = self.run([exe, "login", "--status"], str(self.work), self.env(), 20, threading.Event())
        if code != 0:
            return "logged_out", "PC 터미널에서 agy login"
        return "ready", ""

    def hello(self):
        exe = self.exe()
        if not exe:
            return False, "agy.exe 없음"
        if not self.consent():
            return False, "동의 전"
        code, out, err = self.run(self._args(exe, HELLO, None), str(self.work), self.env(), 180, threading.Event())
        text, _, e = parse_agy(code, out, err)
        return (False, e) if e else (True, one_line(text, 60))
