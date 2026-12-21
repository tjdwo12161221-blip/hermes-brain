"""허락 문: 클로드의 「해도 돼?」 를 기기에 띄우고 답을 기다림.

흐름 = claude → permit_mcp (MCP 도구) → local (PC 안 문) → Permits.ask (막고 기다림)
       기기 → gate /api/state 에 question 줄 → /api/answer → Permits.answer → ask 가 풀림.
sid = 뇌 전체 id (예 "claude:<uuid>"). 같은 세션의 물음은 하나씩 차례로 띄웁니다.
마감 = 물음이 도착한 때부터 5 분 (줄 서서 기다린 시간 포함). 클로드 차례가 끝나면 cancel 로 모두 거절.
「항상 허용」 = 그 세션 · 그 도구 이름은 뒤로 안 묻고 허용 (메모리에만, 뇌를 끄면 잊음).
  Bash · PowerShell · 가운데를 숨긴 긴 물음은 단추 없음 (한 번 「항상」 = 그 세션의 모든 명령이 안 묻게 되니).
물음 id = "<sid>:<켤 때마다 다른 6 자>-<번호>" → 늦게 온 답 · 재시작 전 답이 다른 물음에 들어가지 않게.
「다 허용」 (3 차, auto) = auto() 가 참이면 묻지 않고 바로 허용 (웹앱 스위치 → 뇌 메모리 · 설정 파일엔 안 남음).
객관식 (1.4, AskUserQuestion) = kind "ask" 물음 (questions · 보기). 「다 허용」 이어도 기기에 띄움.
  답 = {"id", "answers": {질문 글: 고른 보기 (여러 개면 ", " 로)}} → 허용 + updatedInput.answers (원래 질문 글로 되돌려).
바뀔 내용 (1.4.23) = perm 물음의 what: [요약, "− 지운 줄", "+ 더한 줄", …] (Edit · MultiEdit · Write · NotebookEdit 만).
  permit_mcp 가 원본 입력으로 만들어 slim 결과의 "_what" 칸에 실어 보냄 (Write 는 지금 파일과 비교, 512 KB 까지).
위험 명령 (1.5.0) = perm 물음에 danger: true · why: 위험 이유 한 줄 (원래 설명은 about). 표 = DANGER_* 한 곳.
  「다 허용」 · 「항상 허용」 으로 안 넘어가고 기기에서 물음. 허락 (allow) 은 기기 문 · 가상 기기 화면에서만 (where="device"),
  가상 기기 옆 칸 (where="panel") 은 거절만.
"""
import difflib
import itertools
import logging
import os
import re
import secrets
import threading
import time

from .agents.runner import one_line
from .config import clean_text

log = logging.getLogger("hermes.permit")
WAIT_S = 300
WHY_N, TOOL_N = 120, 40
LONG_N, HEAD_N, TAIL_N = 200, 120, 70           # 200 자 넘는 표시 = 앞 120 + " … " + 끝 70
SEND_N = 2000                                    # permit_mcp → local 한 칸 길이 (넘으면 앞 · 끝 반씩)
NO_ALWAYS = ("Bash", "PowerShell")
ASK_TOOL = "AskUserQuestion"
ASK_Q, ASK_O, Q_N, HEAD_Q_N, LABEL_N, DESC_N = 4, 8, 400, 20, 60, 160
GONE = "이미 끝난 물음이에요"
BAD = "behavior 는 allow · deny"
BAD_ANS = "답이 보기와 안 맞아요"
TIMEOUT = "기기에서 5 분 안에 답이 없어 거절했어요"
DENIED = "기기에서 거절했어요"
ENDED = "클로드 차례가 끝나 거절했어요"
SAID = "사용자가 기기에서 보기 대신 말로 답했어요: %s"
SAY_N = 2000
WHAT_N, WHAT_W = 7, 80                          # 바뀔 내용 = 요약 + 6 줄, 줄마다 80 자
WHAT_FILE_MAX, WHAT_LINES_MAX = 512 * 1024, 5000 # Write 비교: 지금 파일 크기 · 줄 수 상한 (넘으면 줄 수만)
DANGER_DEV = "위험한 명령은 기기에서만 허락할 수 있어요"
GIT = r"\bgit\s+(?:(?:-[Cc]|--git-dir|--work-tree)\s+\S+\s+|-\S+\s+)*"   # git 앞 옵션 (-C 폴더 등)
# 위험 명령 표 (1.5.0): 되돌리기 어려운 것만 (파일 하나 지우기 · 보통 git 은 안 잡음). (정규식, 이유)
DANGER_SHELL = [(re.compile(x, re.I), why) for x, why in (
    (r"(?:^|[\s;&|(])rm\s+(?:-\S+\s+)*-(?:[a-z]*r[a-z]*|-recursive)\b", "폴더째 지우기 (rm -r)"),
    (r"(?:^|[\s;&|(])(?:del|erase)\b[^\n;&|]*\s/s\b", "하위 폴더까지 지우기 (del /s)"),
    (r"(?:^|[\s;&|(])(?:rmdir|rd)\b[^\n;&|]*\s/s\b", "폴더째 지우기 (rmdir /s)"),
    (r"\b(?:Remove-Item|ri|rm|rmdir|del|rd)\b[^\n;|]*\s-r(?:ecurse|ecurs|ecur|ecu|ec|e)?\b", "폴더째 지우기 (Remove-Item -Recurse)"),
    (GIT + r"push\b", "원격 저장소에 올리기 (git push)"),
    (GIT + r"reset\b[^\n;&|]*--hard\b", "고친 것 버리기 (git reset --hard)"),
    (GIT + r"clean\b[^\n;&|]*\s-[a-z]*f", "추적 안 하는 파일 지우기 (git clean)"),
    (GIT + r"(?:checkout|switch)\b[^\n;&|]*\s(?:-f|--force)\b", "고친 것 버리기 (git checkout -f)"),
    (GIT + r"branch\b[^\n;&|]*\s(?-i:-D|--delete\s+--force)\b", "브랜치 지우기 (git branch -D)"),
    (r"(?:^|[\s;&|(])format(?:\.com)?\s+[a-z]:", "디스크 포맷 (format)"),
    (r"\b(?:Format-Volume|Clear-Disk|Initialize-Disk|diskpart|mkfs(?:\.\w+)?)\b", "디스크 포맷 · 지우기"),
    (r"\b(?:Copy-Item|Move-Item|cpi|mi|copy|cp|move|mv)\b[^\n;|]*\s-Force\b", "강제 덮어쓰기 (-Force)"),
    (r"(?:^|[\s;&|(])(?:cp|mv)\s+(?:-\S+\s+)*-[a-z]*f", "강제 덮어쓰기 (-f)"),
    (r"(?:^|[\s;&|(])(?:copy|move|xcopy)\b[^\n;&|]*\s/y\b", "강제 덮어쓰기 (/y)"),
    (r"\brobocopy\b[^\n;&|]*\s/(?:mir|purge)\b", "대상 폴더를 같게 지우며 복사 (robocopy /mir)"),
)]
DANGER_SHELL_TOOLS = ("Bash", "PowerShell")
# MCP 도구 이름 (mcp__서버__도구) 의 도구 쪽 낱말 → 이유. 보내기 · 게시 · 지우기 · 공유
DANGER_WORDS = {"send": "보내기", "reply": "보내기", "forward": "보내기", "post": "게시", "publish": "게시",
                "share": "공유", "delete": "지우기", "trash": "지우기", "destroy": "지우기", "purge": "지우기", "wipe": "지우기"}
FIELD = {"Bash": "command", "PowerShell": "command", "Edit": "file_path", "Write": "file_path",
         "MultiEdit": "file_path", "Read": "file_path", "NotebookEdit": "notebook_path", "WebFetch": "url"}


def _flat(s):
    return " ".join(clean_text(s).split())


def show_key(tool, inp):
    """표시할 칸 이름: 도구별 칸, 그 밖 = 입력의 첫 문자열 칸 (없으면 None)."""
    k = FIELD.get(tool)
    if isinstance(inp.get(k), str):
        return k
    return next((k for k, x in inp.items() if isinstance(x, str)), None)


def ask_qs(v):
    """AskUserQuestion 의 questions → 짧게 다듬은 [{"q", "header", "multi", "options": [{"label", "desc"}]}]."""
    out = []
    for q in (v if isinstance(v, list) else [])[:ASK_Q]:
        if not isinstance(q, dict):
            continue
        opts = [{"label": one_line(clean_text(str(o.get("label"))), LABEL_N),
                 "desc": one_line(clean_text(str(o.get("description") or "")), DESC_N)}
                for o in (q.get("options") if isinstance(q.get("options"), list) else [])[:ASK_O]
                if isinstance(o, dict) and str(o.get("label") or "").strip()]
        if opts:
            out.append({"q": one_line(clean_text(str(q.get("question") or "")), Q_N),
                        "header": one_line(clean_text(str(q.get("header") or "")), HEAD_Q_N),
                        "multi": bool(q.get("multiSelect")), "options": opts})
    return out


def _lines(s):
    return s.splitlines() if isinstance(s, str) else []


def _diff(a, b):
    """옛 줄 · 새 줄 → (지운 수, 더한 수, ["−" 또는 "+" 와 줄 글, …])."""
    rm = add = 0
    out = []
    for ln in list(difflib.unified_diff(a, b, n=0, lineterm=""))[2:]:   # 앞 두 줄 = 파일 머리
        if ln.startswith("@@"):
            continue
        if ln[:1] == "-":
            rm += 1
            out.append(("−", ln[1:]))
        elif ln[:1] == "+":
            add += 1
            out.append(("+", ln[1:]))
    return rm, add, out


def _now_file(path):
    """Write 대상의 지금 줄들: 없음 = None · 너무 큼 = False."""
    if not isinstance(path, str) or not path or not os.path.isfile(path):
        return None
    if os.path.getsize(path) > WHAT_FILE_MAX:
        return False
    with open(path, "rb") as f:
        return f.read().decode("utf-8", "replace").splitlines()


def change_lines(tool, inp):
    """허락 물음에 보일 바뀔 내용 → [요약, "− 줄", "+ 줄", …] (7 개 · 80 자까지) 또는 [] (모르는 도구 · 오류)."""
    try:
        d = []
        if tool == "Edit":
            rm, add, d = _diff(_lines(inp.get("old_string")), _lines(inp.get("new_string")))
            head = "−%d +%d 줄" % (rm, add) + (" · 전부 바꿈" if inp.get("replace_all") else "")
        elif tool == "MultiEdit":
            eds = [e for e in inp.get("edits") if isinstance(e, dict)] if isinstance(inp.get("edits"), list) else []
            rm = add = 0
            for e in eds[:50]:
                r, a, x = _diff(_lines(e.get("old_string")), _lines(e.get("new_string")))
                rm, add, d = rm + r, add + a, d + x
            head = "−%d +%d 줄 · %d 군데" % (rm, add, len(eds))
        elif tool == "Write":
            new = _lines(inp.get("content"))
            old = _now_file(inp.get("file_path"))
            if old is None:
                head, d = "새 파일 · %d 줄" % len(new), [("+", x) for x in new[:WHAT_N]]
            elif old is False or len(old) + len(new) > WHAT_LINES_MAX:
                head = "덮어쓰기 · %s → %d 줄" % ("큰 파일" if old is False else "%d" % len(old), len(new))
            else:
                rm, add, d = _diff(old, new)
                head = "덮어쓰기 · −%d +%d 줄" % (rm, add)
        elif tool == "NotebookEdit":
            mode = inp.get("edit_mode") if inp.get("edit_mode") in ("insert", "delete") else "replace"
            new = [] if mode == "delete" else _lines(inp.get("new_source"))
            head = {"insert": "새 칸", "delete": "칸 지움", "replace": "칸 바꿈"}[mode] + ("" if mode == "delete" else " · %d 줄" % len(new))
            d = [("+", x) for x in new[:WHAT_N]]
        else:
            return []
    except (OSError, ValueError, TypeError, AttributeError):
        return []
    return [head] + [one_line("%s %s" % (m, _flat(x) or "(빈 줄)"), WHAT_W) for m, x in d[:WHAT_N - 1]]


def slim(tool, inp):
    """permit_mcp → local 로 보낼 입력 = 표시 칸 · description 만, 한 줄로 펴서 SEND_N 자까지.
    객관식은 질문 · 보기만 (ask_qs). → (입력, 표시 칸을 잘랐나)"""
    if tool == ASK_TOOL:                             # 원래 칸 이름 그대로, 다듬은 글만 (뇌가 ask_qs 를 다시 거쳐도 같게)
        return {"questions": [{"question": q["q"], "header": q["header"], "multiSelect": q["multi"],
                               "options": [{"label": o["label"], "description": o["desc"]} for o in q["options"]]}
                              for q in ask_qs(inp.get("questions"))]}, False
    out, cut = {}, False
    k = show_key(tool, inp)
    for f in (k, "description"):
        v = inp.get(f) if f else None
        if not isinstance(v, str):
            continue
        v = _flat(v)
        if len(v) > SEND_N:                          # 앞 1000 + 빈칸 + 끝 999 = 2000 자
            v = v[:SEND_N // 2] + " " + v[-(SEND_N - SEND_N // 2 - 1):]
            cut = cut or f == k
        out[f] = v
    what = change_lines(tool, inp)
    if what:
        out["_what"] = what
    bad, why = danger(tool, inp)
    if bad:                                          # 원본으로 판단 (긴 명령은 보낼 때 가운데가 잘림)
        out["_danger"] = why
    return out, cut


def _words(name):
    """도구 이름 → 낱말 (밑줄 · 빼기 · 낙타 글자에서 끊음, 작은 글자)."""
    return [w.lower() for w in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+", name)]


def danger(tool, inp):
    """위험 명령인가 → (참 · 거짓, 이유 한 줄). 판단은 이 표 (DANGER_*) 하나."""
    tool = str(tool or "")
    pre = inp.get("_danger") if isinstance(inp, dict) else None
    if isinstance(pre, str) and pre.strip():         # permit_mcp 가 원본 (자르기 전) 으로 판단해 실어 보냄
        return True, one_line(clean_text(pre), WHY_N)
    if tool in DANGER_SHELL_TOOLS:
        cmd = inp.get("command") if isinstance(inp, dict) else None
        if isinstance(cmd, str):
            for rx, why in DANGER_SHELL:
                if rx.search(cmd):
                    return True, why
        return False, ""
    if tool.startswith("mcp__"):
        name = tool.rsplit("__", 1)[-1]
        for w in _words(name):
            if w in DANGER_WORDS:
                return True, "%s 도구 (%s)" % (DANGER_WORDS[w], one_line(name, 30))
    return False, ""


def make_req(qid, tool, inp, cut=False):
    """기기 줄의 req. always = 글자 (펌웨어가 「<글자> · 다시 안 물어요」 로 보여 줌, 빈 글자면 단추 없음).
    cut = permit_mcp 가 원본을 잘라 보냄."""
    if tool == ASK_TOOL:
        qs = ask_qs(inp.get("questions"))
        if qs:
            return {"id": qid, "kind": "ask", "questions": qs, "pc": False}
    k = show_key(tool, inp)
    v = _flat(inp[k]) if k else ""
    if len(v) > LONG_N:                              # 가운데를 숨김 → 「항상」 으로 넘기지 않게
        v, cut = v[:HEAD_N] + " … " + v[-TAIL_N:], True
    why = inp.get("description")
    name = one_line(clean_text(tool), TOOL_N)
    req = {"id": qid, "kind": "perm", "tool": name, "desc": v,
           "why": one_line(clean_text(why), WHY_N) if isinstance(why, str) else "",
           "always": "" if cut or tool in NO_ALWAYS else name, "pc": False}
    bad, why2 = danger(tool, inp)
    if bad:                                          # 위험 = 이유를 why 에, 원래 설명은 about · 「항상」 단추 없음
        req.update(danger=True, why=why2, about=req["why"], always="")
    what = inp.get("_what")
    if isinstance(what, list):
        what = [one_line(clean_text(x), WHAT_W) for x in what[:WHAT_N] if isinstance(x, str)]
        if what:
            req["what"] = what
    return req


def _ask_answers(qs, answers):
    """기기 답 {질문 글: 보기} → 같은 dict (보기 이름만, 모든 질문에 답) 또는 None."""
    if not isinstance(answers, dict):
        return None
    out = {}
    for q in qs:
        v = answers.get(q["q"])
        if not isinstance(v, str):
            return None
        names = {o["label"] for o in q["options"]}
        picked = [x.strip() for x in v.split(", ")] if q["multi"] else [v.strip()]
        if not picked or any(x not in names for x in picked):
            return None
        out[q["q"]] = ", ".join(picked)
    return out


class Permits:
    def __init__(self, clock=time.monotonic, wait_s=WAIT_S, auto=None):
        self.clock, self.wait_s, self.auto = clock, wait_s, auto   # auto() 참 = 「다 허용」
        self._cv = threading.Condition()
        self._open = {}                              # sid -> 떠 있는 물음 {"tool", "req", "ev", "res"} (세션마다 하나씩)
        self._gen = {}                               # sid -> cancel 횟수 (바뀌면 줄 선 물음도 거절)
        self._always = {}                            # sid -> {도구 이름}
        self._tag = secrets.token_hex(3)             # 켤 때마다 다른 물음 id 앞글자
        self._n = itertools.count(1)

    def ask(self, sid, tool, inp, cut=False):
        """막고 기다림 → {"behavior": "allow", "updatedInput": inp} | {"behavior": "deny", "message": ...}"""
        end = self.clock() + self.wait_s             # 마감 = 도착한 때부터
        tool = str(tool or "")
        inp = inp if isinstance(inp, dict) else {}
        allow = {"behavior": "allow", "updatedInput": inp}
        bad = danger(tool, inp)[0]
        if self.auto is not None and self.auto() and tool != ASK_TOOL and not bad:   # 객관식 · 위험 명령은 「다 허용」 이어도 물음
            log.info("다 허용으로 통과 %s", one_line(clean_text(tool), TOOL_N))
            return allow
        with self._cv:
            gen = self._gen.setdefault(sid, 0)
            while True:                              # 앞 물음이 끝날 때까지 남은 시간만큼만 줄 섬
                if self._gen[sid] != gen:
                    return {"behavior": "deny", "message": ENDED}
                if tool in self._always.get(sid, ()) and not bad:   # 앞 물음에서 「항상 허용」 됐을 수 있음
                    return allow
                left = end - self.clock()
                if left <= 0:
                    return {"behavior": "deny", "message": TIMEOUT}
                if sid not in self._open:
                    break
                self._cv.wait(min(left, 0.5))
            q = {"tool": tool, "req": make_req("%s:%s-%d" % (sid, self._tag, next(self._n)), tool, inp, cut),
                 "ev": threading.Event(), "res": None}
            self._open[sid] = q
        while not q["ev"].is_set():
            left = end - self.clock()
            if left <= 0:
                break
            q["ev"].wait(min(left, 0.5))
        with self._cv:
            if self._open.get(sid) is q:
                del self._open[sid]
            res = q["res"]                                # 시간이 다 된 바로 그때 온 답도 받음
            self._cv.notify_all()
        if res is None:
            return {"behavior": "deny", "message": TIMEOUT}
        if res == "end":
            return {"behavior": "deny", "message": ENDED}
        if isinstance(res, tuple):                        # 말로 답함
            return {"behavior": "deny", "message": SAID % res[1]}
        if isinstance(res, dict):                         # 객관식 답
            return {"behavior": "allow", "updatedInput": dict(inp, answers=res)}
        return allow if res == "allow" else {"behavior": "deny", "message": DENIED}

    def pending(self, sid):
        """기다리는 물음의 req (없으면 None)."""
        with self._cv:
            q = self._open.get(sid)
            return dict(q["req"]) if q and q["res"] is None else None

    def answer(self, sid, behavior, always=False, qid=None, answers=None, text=None, where="device"):
        """→ 오류 글 또는 None. qid 를 주면 그 물음일 때만 받음. 객관식은 answers (거절은 behavior deny).
        text = 보기 · 허락 대신 말로 답함 (기기 음성 · 글) → 거절 + 그 말을 AI 에게.
        where = 답이 온 곳 ("device" = 기기 문 · 가상 기기 화면, "panel" = 가상 기기 옆 칸) → 위험 명령 허락은 device 만."""
        text = str(text or "").strip()[:SAY_N] if behavior is None and answers is None else ""
        with self._cv:
            q = self._open.get(sid)
            if not q or q["res"] is not None or (qid is not None and qid != q["req"]["id"]):
                return GONE
            if text:
                q["res"] = ("say", text)
                q["ev"].set()
                return None
            if q["req"].get("kind") == "ask" and behavior != "deny":
                res = _ask_answers(q["req"]["questions"], answers)
                if res is None:
                    return BAD_ANS
                q["res"] = res
                q["ev"].set()
                return None
            if behavior not in ("allow", "deny"):
                return BAD
            if behavior == "allow" and q["req"].get("danger") and where != "device":
                return DANGER_DEV
            q["res"] = behavior
            if behavior == "allow" and always and q["req"]["always"]:     # 단추가 없던 물음은 기억 안 함
                self._always.setdefault(sid, set()).add(q["tool"])
            q["ev"].set()
        return None

    def cancel(self, sid):
        """그 세션의 떠 있는 물음 · 줄 선 물음을 모두 거절 (클로드 차례가 끝남 · 멈춤)."""
        with self._cv:
            if sid not in self._gen:                     # 물음이 온 적 없는 세션 = 할 일 없음 (기록도 안 늘림)
                return
            self._gen[sid] += 1
            q = self._open.get(sid)
            if q and q["res"] is None:
                q["res"] = "end"
                q["ev"].set()
            self._cv.notify_all()


def orig_answers(inp, ans):
    """뇌가 받은 답 (다듬은 질문 · 보기 이름) → 원래 질문 글 · 보기 이름 (permit_mcp 가 클로드에 돌려줄 때)."""
    out = {}
    for q in (inp.get("questions") if isinstance(inp.get("questions"), list) else [])[:ASK_Q]:
        s = ask_qs([q])
        if not s or not isinstance(ans.get(s[0]["q"]), str):
            continue
        full = {}
        for o in (q.get("options") if isinstance(q.get("options"), list) else [])[:ASK_O]:
            if isinstance(o, dict) and str(o.get("label") or "").strip():
                full.setdefault(one_line(clean_text(str(o.get("label"))), LABEL_N), str(o.get("label")))
        picked = ans[s[0]["q"]].split(", ") if s[0]["multi"] else [ans[s[0]["q"]]]
        out[str(q.get("question") or "")] = ", ".join(full.get(x, x) for x in picked)
    return out
