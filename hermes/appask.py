"""PC 클로드 데스크톱 앱 세션의 객관식 (AskUserQuestion) 을 기기에서 답하기 (윈도우만).

앱은 평소처럼 질문 창을 띄우고 기다림. 뇌는 기록 파일에서 기다리는 질문을 읽어 기기에도 같이 띄우고 (sessions),
기기에서 고르면 앱을 그 세션으로 넘긴 뒤 화면 자동화 (UI Automation, appask.ps1) 로 앱 창의 보기를 대신 누름.
PC 에서 먼저 답하면 기록에 답이 생겨 기기 쪽 질문은 사라짐. 앱 창 모양이 바뀌어 못 누르면 이유만 알림 → 앱에서 답하면 됨.
"""
import base64
import glob
import hashlib
import json
import logging
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from .permit import BAD_ANS, _ask_answers, ask_qs

log = logging.getLogger(__name__)

SCRIPT = Path(__file__).with_name("appask.ps1")
RUN_S = 40                    # 스크립트 전체 마감
WAIT_S = 12                   # 앱이 그 세션 화면을 띄울 때까지
SENT_S = 20                   # 누른 뒤 기록에 답이 찍힐 때까지 「넣는 중」 으로 보임
FAIL_S = 120                  # 못 넣은 이유를 기기에 보이는 시간
NEXT = ["다음 질문", "Next question", "Next"]
SEND = ["모두 보내기", "보내기", "제출", "Submit all", "Submit answers", "Submit", "Send"]
ERRS = {"noapp": "PC 클로드 앱이 꺼져 있어요", "noq": "PC 앱에서 이 질문 창을 못 찾았어요 (앱에서 답해 주세요)",
        "opt": "PC 앱에서 보기를 못 찾았어요 (앱에서 답해 주세요)", "q": "PC 앱 질문 창이 넘어가지 않았어요 (앱에서 답해 주세요)",
        "send": "PC 앱에서 보내기를 못 눌렀어요 (앱에서 답해 주세요)", "time": "PC 앱이 답하지 않아요 (앱에서 답해 주세요)"}
OTHER = "PC 앱에 답을 못 넣었어요 (앱에서 답해 주세요)"
BUSY = "PC 앱에 답을 넣는 중이에요"


def tag(tid):
    """질문 (도구 호출 id) → 물음 id 꼬리 6 자."""
    return hashlib.sha1(str(tid).encode("utf-8")).hexdigest()[:6]


def plan(questions, answers):
    """원래 질문 목록 + 기기 답 {다듬은 질문 글: 보기} → 누를 차례 [{"q", "multi", "names", "labels"}] 또는 None.
    names = 앱 단추 이름 (보기 + 설명), labels = 보기 이름 (원문)."""
    qs = ask_qs(questions)
    ok = _ask_answers(qs, answers)
    if ok is None:
        return None
    out = []
    raw = [q for q in (questions if isinstance(questions, list) else []) if isinstance(q, dict) and ask_qs([q])]
    for q, s in zip(raw, qs):
        picked = ok[s["q"]].split(", ") if s["multi"] else [ok[s["q"]]]
        opts = {}
        for o in q.get("options") if isinstance(q.get("options"), list) else ():
            if isinstance(o, dict) and str(o.get("label") or "").strip():
                short = ask_qs([{"question": "x", "options": [o]}])[0]["options"][0]["label"]
                opts.setdefault(short, o)
        names, labels = [], []
        for x in picked:
            o = opts.get(x)
            if o is None:
                return None
            labels.append(str(o.get("label")))
            names.append((str(o.get("label")) + " " + str(o.get("description") or "")).strip())
        out.append({"q": str(q.get("question") or ""), "multi": s["multi"], "names": names, "labels": labels})
    return out or None


def session_roots():
    """데스크톱 앱이 세션 정보를 두는 곳 (설치 방식마다 다름)."""
    out = []
    ad, la = os.environ.get("APPDATA"), os.environ.get("LOCALAPPDATA")
    if ad:
        out.append(Path(ad) / "Claude" / "claude-code-sessions")
    if la:
        out += [Path(p) / "claude-code-sessions" for p in glob.glob(os.path.join(glob.escape(la), "Claude-Data", "*"))]
    return [p for p in out if p.is_dir()]


def local_id(cli_sid, roots=None):
    """기록 세션 id → 앱 세션 id (local_…) 또는 None."""
    cli_sid = str(cli_sid or "")
    if not cli_sid:
        return None
    for root in session_roots() if roots is None else roots:
        for f in Path(root).glob("*/*/local_*.json"):
            try:
                raw = f.read_text(encoding="utf-8")
                if cli_sid not in raw:
                    continue
                d = json.loads(raw)
            except (OSError, ValueError):
                continue
            if cli_sid in (d.get("cliSessionId"), d.get("lastAssistantCliSessionId")):
                return str(d.get("sessionId") or f.stem)
    return None


def run_script(job, timeout=RUN_S):
    """appask.ps1 실행 → "OK" | "ERR …"."""
    b64 = base64.b64encode(json.dumps(job, ensure_ascii=False).encode("utf-8")).decode("ascii")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                            "-File", str(SCRIPT), b64], capture_output=True, timeout=timeout, creationflags=flags)
    except subprocess.TimeoutExpired:
        return "ERR time"
    except OSError as e:
        return "ERR fail %s" % e
    lines = [x.strip() for x in r.stdout.decode("ascii", "replace").splitlines() if x.strip()]
    return lines[-1] if lines else "ERR fail empty"


class AppAsk:
    """기기 답을 PC 앱 질문 창에 넣기. 한 번에 하나씩 (앱 화면을 그 세션으로 넘기므로)."""

    def __init__(self, run=run_script, find=local_id, clock=time.monotonic, on=sys.platform == "win32"):
        self.run, self.find, self.clock, self.on = run, find, clock, on
        self._lk = threading.Lock()
        self._busy = False
        self._st = {}                                # 기기 세션 id -> (tid, "sending"|"sent"|"fail", 이유, 시각)

    def status(self, sid, tid):
        """→ (None | "sending" | "fail", 이유)."""
        with self._lk:
            s = self._st.get(sid)
        if not s or s[0] != tid:
            return None, None
        _, st, why, t = s
        if st == "sending" or (st == "sent" and self.clock() - t < SENT_S):
            return "sending", None
        if st == "fail" and self.clock() - t < FAIL_S:
            return "fail", why
        return None, None

    def start(self, sid, cli_sid, pend, answers):
        """기기 답으로 누르기 시작 (뒤에서). → 오류 글 또는 None."""
        if not self.on:
            return "PC 앱 질문은 윈도우에서만 기기로 답해요"
        steps = plan(pend.get("questions"), answers)
        if steps is None:
            return BAD_ANS
        with self._lk:
            if self._busy:
                return BUSY
            self._busy = True
            self._st[sid] = (pend["tid"], "sending", None, self.clock())
        threading.Thread(target=self._go, args=(sid, cli_sid, pend["tid"], steps), daemon=True).start()
        return None

    def _go(self, sid, cli_sid, tid, steps):
        why = None
        try:
            lid = self.find(cli_sid)
            url = "claude://claude.ai/epitaxy/%s" % lid if lid else ""
            out = self.run({"url": url, "wait": WAIT_S, "next": NEXT, "send": SEND, "qs": steps})
            if out != "OK":
                code = out[4:].split(" ")[0] if out.startswith("ERR ") else ""
                why = ERRS.get(code.rstrip("0123456789"), OTHER)
                log.warning("PC 앱 질문 답 넣기 실패 %s: %s", sid, out)
        except Exception:
            log.exception("PC 앱 질문 답 넣기 실패 %s", sid)
            why = OTHER
        with self._lk:
            self._busy = False
            self._st[sid] = (tid, "fail" if why else "sent", why, self.clock())
