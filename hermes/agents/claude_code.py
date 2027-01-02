"""클로드 코드 어댑터. 뇌가 연 세션 + (3 차) PC 웹앱에서 고른 PC 세션 (데스크톱 앱 · 터미널에서 연 대화).

새 세션 = claude -p <말> --output-format json --session-id <uuid>
이어 가기 = claude -p <말> --output-format json --resume <첫 답이 준 session_id>
첫 차례가 멈춤 · 실패로 끝나 session_id 를 못 받았는데 claude 가 세션 파일 (<설정 폴더>/projects/*/<uuid>.jsonl)
을 이미 만들었으면 --session-id 를 또 쓰면 거절됨 → --resume <uuid>.
자료 폴더 work\\ 에서 실행. 입력 닫음.
API 키 환경 변수는 지움 → 구독 로그인으로만 돎 (뇌는 토큰을 읽지도 옮기지도 않음). HERMES_IN_BRAIN=1 을 넣음 (update 막기).
--bare 는 쓰지 않음 (구독 로그인을 안 읽는 모드).
.exe 만 실행 (배치 파일은 cmd.exe 가 말 속 기호를 명령으로 읽을 수 있어서 안 씀).
허락 문 (2 차): permit(sid) = mcp 설정 파일 경로 (sid = 어댑터 안 id, 뇌 전체 id 는 "claude:" + sid)
  → --mcp-config <경로> --permission-prompt-tool mcp__hermes__permit + MCP_TOOL_TIMEOUT (기기 답 5 분 + 여유).
  --strict-mcp-config 는 안 씀 (사용자 MCP 그대로). mode = --permission-mode 값 (None = PC 설정 따름).
  --disallowedTools mcp__hermes__permit = 덧막이 (모델이 허락 도구를 보통 도구로 불러 가짜 물음을 못 만들게).
on_turn_end(sid) = 차례가 끝날 때마다 (정상 · 오류 · 시간 초과 · 멈춤) 부름 → 뇌가 남은 허락 물음을 닫음.
고른 PC 세션 (3 차): 고른 목록 = store 옆 picked.json (최대 20). 목록 · 세션 화면은 그 기록 파일을 그대로 읽음
  (claude_history). 말 넣기 = 같은 세션에 이어서 claude -p <말> --resume <sid> 를 그 세션의 cwd 에서
  (claude 는 cwd 의 프로젝트 폴더에서 세션을 찾음, 같은 id · 같은 jsonl 에 이어 씀 — 2.1.346 에서 확인).
  답의 session_id 가 sid 와 다르면 (다른 판에서 갈라짐) 오류로 끝내고 native 는 안 바꿈.
  허락 문 · 권한 모드 · 시간 제한 · 멈추기 · on_turn_end 는 뇌 세션과 같음. 차례 기록 · 대기열 = 따로 picked_runs.json.
  덧막이: 뇌 차례가 아닌데 기록이 20 초 안에 바뀌었거나 PC 차례가 열려 있으면 (PC 창에서 쓰는 중) 안 보냄.
  PC 앱 훅 (1.4.14): hook(sid, 말) 이 참이면 (그 세션이 PC 앱에 열려 Stop 훅이 기다림 → 관제탑이 깨워 넣음, pc_hook)
  claude -p 를 안 띄움 → 같은 세션이 두 갈래로 안 갈라짐. 첨부는 경로를 말 끝에 붙임.
  1.5.0 (PC 앱 세션에 바로 넣기): 고른 세션에 말이 오면
    ① 뇌가 그 세션을 돌리는 중 = 뇌 대기열 (self.pc, 차례 끝에 이어서)
    ② 훅이 받음 (앱 세션 Stop 훅이 기다림) = 앱 세션에 바로 (via "app")
    ③ PC 에서 일하는 중 (기록이 열림 · 20 초 안에 바뀜) 또는 앞 말이 기다림 = 뇌 outbox 대기열 (_appq, 취소 가능).
       뒤 스레드 (_pump, 2 초마다) 가 그 세션 차례가 끝나 훅이 기다리면 모아서 한 번에 넣음
    ④ 훅도 안 받고 PC 도 조용함 = PC 앱에 안 열린 세션 → 전처럼 claude -p --resume (이때만 따로 실행).
    관제탑이 없는 PC 는 ② 가 늘 안 되니 ③ 은 PC 가 조용해진 뒤 ④ 로 넣음 (앱에 열려 있으면 갈라질 수 있음 = 전과 같음).
  끼어들기 cut = 뇌가 돌리는 차례만 멈춤 (PC 앱 차례는 못 멈춤 → 오류). seen = 훅으로 넣은 말이 기록에 보이나 (수신 확인).
계정 여럿 (1.2): 어댑터 하나 = 클로드 로그인 폴더 하나. key = "claude" (기본 계정) · "claude2" … (더한 계정).
  더한 계정 = claude_dir 를 줌 → 자식 claude 에 CLAUDE_CONFIG_DIR=<폴더> + 환경 토큰 (CLAUDE_CODE_OAUTH_TOKEN) 지움
  (안 지우면 환경 토큰이 폴더 로그인을 조용히 이김). 기본 계정 = 로그인 파일 (.credentials.json) 이 있으면 토큰 지움,
  없으면 그대로 (토큰만 쓰는 사람). 기록 (claude_history) · 고른 목록도 계정 폴더마다 따로.
"""
import json
import logging
import os
import shutil
import threading
import time
from pathlib import Path

from . import claude_history
from .base import Agent
from .errs import ko
from .runner import ASK_N, NOTE_N, TEXT_N, TITLE_N, Runner, one_line, run_cmd, safe_arg
from ..config import clean_text, write_atomic
from ..update import IN_BRAIN

log = logging.getLogger("hermes.claude")
DROP_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL")
TOKEN_ENV = "CLAUDE_CODE_OAUTH_TOKEN"
LOGIN_FILE = ".credentials.json"
HELLO = "안녕이라고 한 단어로만 답해"
PERMIT_TOOL = "mcp__hermes__permit"
MCP_TIMEOUT_MS = "330000"
PICK_MAX = 20
AUTO_S, AUTO_N, AUTO_KEEP, AUTO_EVERY_S = 86400, 5, 8, 5   # 저절로 띄우기 (1.6.2): 하루 안에 쓴 것 · 계정마다 5 개 · 이미 뜬 건 8 위까지 둠 · 다시 고르는 간격
OFF_MAX = 200
PC_BUSY_S = 20             # 뇌 차례가 아닌데 이 안에 기록이 바뀌었으면 = PC 에서 쓰는 중
NO_DIR = "그 세션 폴더가 없어요"
PC_BUSY = "PC 에서 쓰는 중이에요 · 잠시 뒤에"
NO_CUT = "PC 앱에서 일하는 중이라 멈출 수 없어요"
PUMP_S = 2                 # 뇌 대기열 (PC 앱 차례 끝 기다림) 보는 간격


def find_exe(name, which=shutil.which):
    if os.name == "nt":                                  # PATH 에서 npm 의 name.cmd 가 앞에 있어도 .exe 를 찾게
        p = which(name + ".exe")
        return str(p) if p and str(p).lower().endswith(".exe") else None
    p = which(name)
    return str(p) if p else None


def parse_result(code, out, err, sid):
    """claude --output-format json 출력 → (답, session_id, 오류)."""
    d = None
    s = (out or "").strip()
    for cand in (s, s.splitlines()[-1] if s else ""):
        try:
            d = json.loads(cand)
            break
        except ValueError:
            continue
    if isinstance(d, dict) and d.get("type") == "result":
        text = str(d.get("result") or "")
        native = d.get("session_id") or sid
        if d.get("is_error"):
            return None, native, one_line(ko(text or d.get("subtype") or "오류"), 200)
        return text, native, None
    return None, None, one_line(ko(err or out or ("claude 종료 코드 %s" % code)), 200)


class ClaudeCodeAgent(Agent):
    key = "claude"                           # 기본값. 어댑터마다 self.key (계정 여럿)
    kind = "claude"                          # 기기 · 가상 기기가 로고를 고르는 값 (key 와 달리 늘 "claude")
    label = "클로드 코드"
    caps = {"ask": True, "photo": True}      # ask = 2 차 허락 문

    def __init__(self, store, work, timeout=1800, which=shutil.which, run=run_cmd, claude_dir=None,
                 permit=None, mode=None, on_turn_end=None, key="claude", name="", hook=None):
        self.key, self.name = key, name                         # name = 계정 표시 이름 (기본 계정은 "")
        self.work, self.timeout, self.which, self.run = Path(work), timeout, which, run
        self.permit, self.mode, self.on_turn_end = permit, mode, on_turn_end
        self._cdir = Path(claude_dir) if claude_dir else None   # 계정 폴더 (없으면 기본 = CLAUDE_CONFIG_DIR 또는 ~/.claude)
        self.runner = Runner(self.key, store, self._run)
        self.pc = Runner(self.key, Path(store).with_name("picked_runs.json"), self._run)   # 고른 PC 세션에 뇌가 넣은 차례
        self.picked_file = Path(store).with_name("picked.json")
        self._plk = threading.Lock()
        self._last_picked = []
        self.auto = None                                         # 저절로 띄우기: () → None (끔) 또는 숨긴 id 들 (cli 가 끼움)
        self.off_file = Path(store).with_name("picked_off.json")  # 저절로 뜬 것 중 사용자가 끈 것
        self.hold_file = Path(store).with_name("picked_hold.json")   # 저절로 뜬 것을 끈 시각 + 그때 남은 것 (1.6.17)
        self._auto_got, self._auto_t = [], None
        self._pc_end = {}                                        # sid -> 뇌 차례가 끝난 시각 (덧막이용)
        self.hook = hook                                         # PC 앱 세션에 훅으로 넣기 (pc_hook.tell) · None = 안 씀
        self.on_msg = None                                       # (sid, mid, st, via) → 뇌 outbox (1.5.0)
        self.runner.on_msg = self.pc.on_msg = self._note
        self._appq = {}                                          # sid -> [[말, 첨부, mid]] PC 앱 차례 끝을 기다리는 말
        self._qlk = threading.Lock()
        self._pumping = False

    def claude_dir(self):
        return self._cdir or Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")

    def _has_transcript(self, sid):
        try:
            return any((self.claude_dir() / "projects").glob("*/%s.jsonl" % sid))
        except OSError:
            return False

    def exe(self):
        return find_exe("claude", self.which)

    def _login_file(self):
        return (self.claude_dir() / LOGIN_FILE).is_file()

    def auth(self):
        """로그인 방식 → "login" (폴더 로그인 파일) · "token" (기본 계정 + 환경 토큰만) · "none". 파일 내용은 안 읽음."""
        if self._login_file():
            return "login"
        if self._cdir is None and os.environ.get(TOKEN_ENV):
            return "token"
        return "none"

    def env(self):
        env = {k: v for k, v in os.environ.items() if k not in DROP_ENV}
        if self._cdir is not None:                       # 계정 폴더 = 그 폴더 로그인만
            env["CLAUDE_CONFIG_DIR"] = str(self._cdir)
            env.pop(TOKEN_ENV, None)
        elif self._login_file():                         # 기본 계정도 로그인 파일이 있으면 그것이 이김
            env.pop(TOKEN_ENV, None)
        env[IN_BRAIN] = "1"                              # 이 세션 안에서 hermes update 를 막는 표시 (update.run)
        return env

    def _run(self, sid, native, text, files, cancel, cwd=None):
        try:
            return self._turn(sid, native, text, files, cancel, cwd)
        finally:
            if cwd:
                self._pc_end[sid] = time.time()
            if self.on_turn_end:
                try:
                    self.on_turn_end(sid)
                except Exception:
                    log.exception("차례 끝 알림 실패 %s", sid)

    def _turn(self, sid, native, text, files, cancel, cwd=None):
        exe = self.exe()
        if not exe:
            return None, None, "claude 를 못 찾아요"
        if cwd and not os.path.isdir(cwd):                   # run_cmd 가 폴더를 새로 만들지 않게
            return None, None, NO_DIR
        prompt = text + "".join("\n\n[첨부 파일] %s" % f for f in files)
        args = [exe, "-p", safe_arg(prompt), "--output-format", "json"]
        if native:
            args += ["--resume", native]
        else:
            args += ["--resume", sid] if self._has_transcript(sid) else ["--session-id", sid]
        env = self.env()
        if self.mode:
            args += ["--permission-mode", self.mode]
        if self.permit:                                  # 여러 값 옵션 (--disallowedTools · --mcp-config) 바로 뒤엔 옵션을 둠
            args += ["--disallowedTools", PERMIT_TOOL, "--mcp-config", str(self.permit(sid)),
                     "--permission-prompt-tool", PERMIT_TOOL]
            env["MCP_TOOL_TIMEOUT"] = MCP_TIMEOUT_MS
        code, out, err = self.run(args, str(cwd or self.work), env, self.timeout, cancel)
        text, native2, e = parse_result(code, out, err, sid)
        if cwd and native2 and native2 != sid:               # 고른 세션이 다른 id 로 갈라짐 (claude 판 바뀜) → native 그대로
            return None, None, "세션이 갈라졌어요 (새 id %s…) · PC 에서 확인해 주세요" % str(native2)[:8]
        return text, native2, e

    # ── 고른 PC 세션 (3 차) ──
    def _picked(self):
        try:
            got = json.loads(self.picked_file.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []
        except (OSError, ValueError):                        # 못 읽음 → 직전 값 (기기는 목록에서 빠진 세션을 버려서)
            return list(self._last_picked)
        out = []
        for s in got if isinstance(got, list) else ():
            if isinstance(s, str) and claude_history.ID_RE.match(s) and s not in out:
                out.append(s)
        self._last_picked = out[:PICK_MAX]
        return list(self._last_picked)

    def _off(self):
        try:
            got = json.loads(self.off_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        return [s for s in got if isinstance(s, str)] if isinstance(got, list) else []

    def _hold(self):
        """저절로 뜬 것을 마지막으로 끈 때 (시각, 그때 남은 것 + 그 뒤 뜬 것들) 또는 None = 끈 적 없음."""
        try:
            d = json.loads(self.hold_file.read_text(encoding="utf-8"))
            return float(d["t"]), [s for s in d["keep"] if isinstance(s, str)]
        except (OSError, ValueError, TypeError, KeyError):
            return None

    def _set_hold(self, t=None, keep=()):
        """t 없음 = 지움. 못 써도 세션 목록은 나와야 해서 기록만 남김."""
        try:
            if t is None:
                self.hold_file.unlink(missing_ok=True)
            else:
                write_atomic(self.hold_file, json.dumps({"t": t, "keep": list(keep)[-OFF_MAX:]}))
        except OSError as e:
            log.warning("끈 자리 기록을 못 씀: %s", e)

    def _auto(self, picked):
        """하루 안에 쓴 PC 세션 (고른 것 말고) AUTO_N 개까지: 답 기다림 · 일하는 중 먼저, 그다음 새것.
        뺌 = 프로그램이 돌린 것 · 뇌가 연 것 · 사용자가 끈 것 · 목록에서 숨긴 것. 말이 기다리는 세션은 끝까지 둠.
        하나 끄면 그 자리는 비워 둠 (1.6.17): 그때 남은 것 + 그 뒤에 사람이 말을 건 세션만 뜸. 기능을 껐다 켜면 처음처럼."""
        hid = self.auto() if self.auto else None
        if hid is None:
            self._auto_got, self._auto_t = [], None
            self._set_hold()
            return []
        now = time.monotonic()
        if self._auto_t is None or now - self._auto_t >= AUTO_EVERY_S:
            skip, mine, rows = set(hid) | set(self._off()), self._mine(), []
            was, hold = set(self._auto_got), self._hold()
            if was & skip:                                   # 떠 있던 것을 끔 · 숨김 → 지금부터 자리를 안 채움
                hold = time.time(), sorted(was - skip)
                self._set_hold(*hold)
            for f in claude_history.used(self.claude_dir(), time.time() - AUTO_S):
                if f.stem in skip or f.stem in mine or f.stem in picked or claude_history.auto_run(f):
                    continue
                try:
                    d = claude_history.info(f)
                except OSError:
                    continue
                if not d["title"] or self._is_mine(d):
                    continue
                keep = self.pc.busy(f.stem) or bool(self._appq.get(f.stem))
                if hold and not keep and f.stem not in hold[1] and (d["said"] or 0) <= hold[0]:
                    continue
                rows.append((0 if keep else 1 if d.get("pend") else 2 if d["state"] == "working" else 3, -d["mtime"], f.stem))
            rows.sort()
            # 보던 세션 (was) 이 새 세션에 밀려 바로 사라지지 않게 AUTO_KEEP 까지 둠
            self._auto_got = [x[2] for i, x in enumerate(rows) if x[0] == 0 or i < AUTO_N or (i < AUTO_KEEP and x[2] in was)]
            new = [s for s in self._auto_got if s not in hold[1]] if hold else []
            if new:                                          # 끈 뒤 뜬 것도 남을 것에 (뇌를 다시 켜도 그대로)
                self._set_hold(hold[0], hold[1] + new)
            self._auto_t = now
        return [s for s in self._auto_got if s not in picked]

    def _shown(self):
        """기기에 보이는 PC 세션 = 고른 것 + 저절로 뜬 것."""
        got = self._picked()
        return got + self._auto(got)

    def _mine(self):
        """뇌가 연 세션 id."""
        with self.runner.lk:
            return set(self.runner.db)

    def _is_mine(self, d):
        return d["id"] in self._mine() or (d["cwd"] and claude_history._norm(d["cwd"]) == claude_history._norm(self.work))

    def history(self, limit=40):
        """PC 웹앱용: PC 의 클로드 세션 (새것 먼저) + "picked". 뇌가 연 세션은 뺌. 목록 밖으로 밀린 고른 세션은 끝에 붙임."""
        picked, mine = self._shown(), self._mine()          # 저절로 뜬 것도 켜진 것으로
        rows = [dict(r, picked=r["id"] in picked)
                for r in claude_history.recent(self.claude_dir(), limit, skip_cwds=(self.work,), skip_ids=mine)]
        seen = {r["id"] for r in rows}
        for sid in picked:
            p = None if sid in seen else claude_history.find(self.claude_dir(), sid)
            if p is not None:
                try:
                    d = claude_history.info(p)
                except OSError:
                    continue
                rows.append({"id": sid, "title": d["title"], "cwd": d["cwd"], "mtime": d["mtime"], "state": d["state"],
                             "picked": True})
        return rows

    def pick(self, sid, on=True):
        """PC 세션을 기기 목록에 넣기 · 빼기 → 바라는 대로 됐나. sid 글자가 틀리면 ValueError.
        뺀 것은 저절로도 다시 안 뜸 (다시 넣으면 풀림).
        안 됨 = 기록 없음 · 뇌가 연 세션 · 이미 20 개."""
        sid = str(sid or "")
        if not claude_history.ID_RE.match(sid):
            raise ValueError("세션 id 가 이상해요")
        if not on:
            self._shown()                                    # 지금 떠 있는 것을 알아야 그 자리를 비워 둠 (뇌를 막 켠 때)
        with self._plk:
            cur = self._picked()
            off = [x for x in self._off() if x != sid]
            if not on:
                write_atomic(self.off_file, json.dumps((off + [sid])[-OFF_MAX:]))
                self._auto_t = None
                if sid in cur:
                    cur.remove(sid)
                    write_atomic(self.picked_file, json.dumps(cur))
                return True
            if sid in cur:
                return True
            if len(cur) >= PICK_MAX:
                return False
            p = claude_history.find(self.claude_dir(), sid)
            try:
                if p is None or self._is_mine(claude_history.info(p)):
                    return False
            except OSError:
                return False
            cur.append(sid)
            write_atomic(self.picked_file, json.dumps(cur))
            write_atomic(self.off_file, json.dumps(off))
            return True

    def _pc_row(self, sid, run, now):
        p = claude_history.find(self.claude_dir(), sid)
        if p is None:                                        # 기록 파일이 없어지면 목록에서 빠짐
            return None
        try:
            d = claude_history.info(p, now)
        except OSError:
            return None
        age = max(0, int(now - d["mtime"]))
        row = {"id": sid, "title": one_line(d["title"], TITLE_N), "state": d["state"],
               "note": "PC 에서 작업 중" if d["state"] == "working" else one_line(d["bad"] or d["text"], NOTE_N),
               "text": d["text"][:TEXT_N], "ask": d["ask"][:ASK_N], "next": d["next"], "age": age,
               "since": max(0, int(now - d["start"])) if d["start"] else None}
        if run and run["state"] == "working":                # 뇌가 쓰는 중
            row.update(state="working", note=run["note"], since=run["since"])
        elif d.get("pend"):                                  # PC 앱 질문 창이 답을 기다림 → 기기에도 띄움 (sessions)
            row["pend"] = d["pend"]
        elif run and run["state"] == "stalled" and run["age"] <= age:   # 뇌 차례가 오류로 끝났고 그 뒤 PC 가 안 씀
            row.update(state="stalled", note=run["note"])
        return row

    def sessions(self):
        rows, now = self.runner.rows(), time.time()
        runs = {r["id"]: r for r in self.pc.rows()}
        picked = self._picked()
        for sid in self._shown():
            r = self._pc_row(sid, runs.get(sid), now)
            if r:
                r["picked"] = True                           # 뇌가 색을 줌 (sessions.Brain.state, 기기로는 안 나감)
                if sid not in picked:
                    r["auto"] = True                         # 저절로 뜬 것 (폰 알림은 질문만)
                rows.append(r)
        return rows

    def app_ask(self, sid):
        """기기에 올린 PC 세션이 PC 앱 질문 창에서 기다리는 객관식 {"tid", "questions"} 또는 None."""
        if sid not in self._shown() or self.pc.busy(sid):
            return None
        p = claude_history.find(self.claude_dir(), sid)
        try:
            return claude_history.info(p).get("pend") if p else None
        except OSError:
            return None

    def detail(self, sid, n=1):
        if sid in self._shown():
            p = claude_history.find(self.claude_dir(), sid)
            return claude_history.feed(p, n) if p else None
        return self.runner.detail(sid, n)

    def _pc_writing(self, sid, d):
        """뇌 차례가 아닌데 기록이 20 초 안에 바뀜 (또는 PC 차례가 아직 열림 — 긴 도구는 기록이 오래 조용함)
        = PC 창에서 쓰는 중. 마지막으로 쓴 게 뇌 차례면 (멈춘 뒤 열린 채 남은 것 포함) 막지 않음."""
        if d["mtime"] <= self._pc_end.get(sid, 0):
            return False
        return time.time() - d["mtime"] < PC_BUSY_S or d["state"] == "working"

    def _note(self, sid, mid, st, via=None, why=None):
        if mid and self.on_msg:
            try:
                self.on_msg(sid, mid, st, via, **({"why": why} if why else {}))
            except Exception:
                log.exception("outbox 알림 실패")

    def _info(self, sid):
        p = claude_history.find(self.claude_dir(), sid)
        try:
            return claude_history.info(p) if p else None
        except OSError:
            return None

    def _deliver(self, sid, d, items):
        """PC 세션에 말 넣기 → (넣었나, 오류). 넣었나 False = PC 에서 일하는 중이라 기다려야 함."""
        if self.hook:                                        # PC 앱에서 기다리는 세션 = 앱 세션을 깨워 넣음 (안 갈라짐)
            msg = "\n\n".join(clean_text(str(t or "")).strip() + "".join("\n첨부: %s" % f for f in fs) for t, fs, _ in items)
            if msg.strip() and self.hook(sid, msg.strip()):
                for _, _, mid in items:
                    self._note(sid, mid, "sent", "app")
                return True, None
        if d["state"] == "working" or self._pc_writing(sid, d):
            return False, None
        if not d["cwd"] or not os.path.isdir(d["cwd"]):
            return True, NO_DIR
        self.pc.add(sid, d["title"], native=sid, cwd=d["cwd"])   # 앱에 안 열린 세션 = 같은 세션에 이어서 (--resume sid)
        err = None
        for t, fs, mid in items:
            err = self.pc.tell(sid, t, fs, mid)[1] or err
        return True, err

    def tell(self, sid, text, files=(), mid=None):
        if sid is None or sid not in self._shown():
            return self.runner.tell(sid, text, files, mid)
        d = self._info(sid)
        if d is None:
            return sid, "없는 세션이에요"
        if not clean_text(str(text or "")).strip():
            return sid, "빈 말이에요"
        if self.pc.busy(sid):                                # 뇌가 돌리는 중 = 뇌 대기열 (차례 끝에 이어서)
            return self.pc.tell(sid, text, files, mid)
        item = [str(text), [str(f) for f in files], mid]
        with self._qlk:
            waiting = bool(self._appq.get(sid))
        if not waiting:
            done, err = self._deliver(sid, d, [item])
            if done:
                return sid, err
        with self._qlk:                                      # PC 에서 일하는 중 = 차례가 끝나면 넣음 (그새 취소 가능)
            self._appq.setdefault(sid, []).append(item)
            go, self._pumping = not self._pumping, True
        self._note(sid, mid, "queued")
        if go:
            threading.Thread(target=self._pump, name="hermes-appq", daemon=True).start()
        return sid, None

    def _pump(self):
        while True:
            time.sleep(PUMP_S)
            with self._qlk:
                sids = [k for k, q in self._appq.items() if q]
                if not sids:
                    self._appq.clear()
                    self._pumping = False
                    return
            for sid in sids:
                try:
                    self._pump_one(sid)
                except Exception:
                    log.exception("PC 세션 대기열 넣기 실패")

    def _pump_one(self, sid):
        with self._qlk:
            items = self._appq.pop(sid, [])
        if not items:
            return
        d = self._info(sid) if sid in self._shown() else None
        if d is None:                                        # 목록에서 뺐거나 기록이 없어짐 = 버림
            for _, _, mid in items:
                self._note(sid, mid, "drop")
            return
        if self.pc.busy(sid):                                # 그새 뇌가 돌리기 시작 = 뇌 대기열로
            for t, fs, mid in items:
                self.pc.tell(sid, t, fs, mid)
            return
        done, err = self._deliver(sid, d, items)
        if not done:
            with self._qlk:                                  # 아직 일하는 중 = 그대로 (그새 온 말은 뒤에)
                self._appq[sid] = items + self._appq.get(sid, [])
        elif err:
            log.warning("PC 세션 대기열 말을 못 넣었어요 %s: %s", sid[:8], err)
            for _, _, mid in items:                          # 세션 줄에 「못 넣은 말」 로 (1.6.12: 전엔 로그만)
                self._note(sid, mid, "fail", why=err)

    def unqueue(self, sid, mid):
        """아직 안 들어간 말 빼기 → 뺐나."""
        with self._qlk:
            q = self._appq.get(sid) or []
            for x in q:
                if x[2] == mid:
                    q.remove(x)
                    return True
        return self.pc.unqueue(sid, mid) or self.runner.unqueue(sid, mid)

    def cut(self, sid, text, files=(), mid=None):
        """끼어들기: 뇌가 돌리는 차례만 멈추고 이 말 먼저. PC 앱에서 일하는 중이면 NO_CUT."""
        if sid is None or sid not in self._shown():
            return self.runner.cut(sid, text, files, mid)
        if self.pc.busy(sid):
            return self.pc.cut(sid, text, files, mid)
        d = self._info(sid)
        if d is not None and d["state"] == "working":
            return sid, NO_CUT
        return self.tell(sid, text, files, mid)

    def seen(self, sid, items):
        """훅으로 넣은 말 [(mid, 원문, 넣은 시각)] 중 기록에 나타난 mid 들."""
        p = claude_history.find(self.claude_dir(), sid) if sid in self._shown() else None
        if p is None or not items:
            return set()
        try:
            return claude_history.said(p, items)
        except OSError:
            return set()

    def stop(self, sid):
        if self.pc.busy(sid):
            return self.pc.stop(sid)
        return self.runner.stop(sid)

    def pick_why(self, sid):
        """pick 이 안 된 까닭 한 줄 (1.6.12)."""
        with self._plk:
            if len(self._picked()) >= PICK_MAX:
                return "직접 켤 수 있는 건 %d 개까지예요 · 하나를 끄고 다시 켜 주세요" % PICK_MAX
        if claude_history.find(self.claude_dir(), str(sid)) is None:
            return "이 세션의 기록이 PC 에 없어요"
        return "기기에서 연 세션이라 이미 떠 있어요"

    def login(self):
        """로그인 돼 있나 (claude auth status, 구독 안 씀) → 참 · 거짓 · None (모름). doctor 만 부름 (1.6.12)."""
        exe = self.exe()
        if not exe:
            return None
        try:
            _, out, _ = self.run([exe, "auth", "status", "--json"], str(self.work), self.env(), 20, threading.Event())
            d = json.loads((out or "").strip())
        except Exception:
            return None
        return d.get("loggedIn") if isinstance(d, dict) and isinstance(d.get("loggedIn"), bool) else None

    def login_fix(self):
        return "로그인이 필요해요 → 제어 앱 「AI · 계정」 에서 「로그인」"

    def status(self):
        if not self.exe():
            return "missing", "클로드 코드 (claude.exe) 가 없어요"
        return "ready", ""

    def hello(self):
        exe = self.exe()
        if not exe:
            return False, "claude.exe 없음"
        args = [exe, "-p", HELLO, "--output-format", "json", "--no-session-persistence"]
        code, out, err = self.run(args, str(self.work), self.env(), 120, threading.Event())
        text, _, e = parse_result(code, out, err, None)
        return (False, e) if e else (True, one_line(text, 60))
