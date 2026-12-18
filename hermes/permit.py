"""허락 문: 클로드의 「해도 돼?」 를 기기에 띄우고 답을 기다림.

흐름 = claude → permit_mcp (MCP 도구) → local (PC 안 문) → Permits.ask (막고 기다림)
       기기 → gate /api/state 에 question 줄 → /api/answer → Permits.answer → ask 가 풀림.
sid = 뇌 전체 id (예 "claude:<uuid>"). 같은 세션의 물음은 하나씩 차례로 띄웁니다.
마감 = 물음이 도착한 때부터 5 분 (줄 서서 기다린 시간 포함). 클로드 차례가 끝나면 cancel 로 모두 거절.
「항상 허용」 = 그 세션 · 그 도구 이름은 뒤로 안 묻고 허용 (메모리에만, 뇌를 끄면 잊음).
  Bash · PowerShell · 가운데를 숨긴 긴 물음은 단추 없음 (한 번 「항상」 = 그 세션의 모든 명령이 안 묻게 되니).
물음 id = "<sid>:<켤 때마다 다른 6 자>-<번호>" → 늦게 온 답 · 재시작 전 답이 다른 물음에 들어가지 않게.
「다 허용」 (3 차, auto) = auto() 가 참이면 묻지 않고 바로 허용 (웹앱 스위치 → 뇌 메모리 · 설정 파일엔 안 남음).
"""
import itertools
import logging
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
GONE = "이미 끝난 물음이에요"
BAD = "behavior 는 allow · deny"
TIMEOUT = "기기에서 5 분 안에 답이 없어 거절했어요"
DENIED = "기기에서 거절했어요"
ENDED = "클로드 차례가 끝나 거절했어요"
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


def slim(tool, inp):
    """permit_mcp → local 로 보낼 입력 = 표시 칸 · description 만, 한 줄로 펴서 SEND_N 자까지.
    → (입력, 표시 칸을 잘랐나)"""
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
    return out, cut


def make_req(qid, tool, inp, cut=False):
    """기기 줄의 req. always = 글자 (펌웨어가 「<글자> · 다시 안 물어요」 로 보여 줌, 빈 글자면 단추 없음).
    cut = permit_mcp 가 원본을 잘라 보냄."""
    k = show_key(tool, inp)
    v = _flat(inp[k]) if k else ""
    if len(v) > LONG_N:                              # 가운데를 숨김 → 「항상」 으로 넘기지 않게
        v, cut = v[:HEAD_N] + " … " + v[-TAIL_N:], True
    why = inp.get("description")
    name = one_line(clean_text(tool), TOOL_N)
    return {"id": qid, "kind": "perm", "tool": name, "desc": v,
            "why": one_line(clean_text(why), WHY_N) if isinstance(why, str) else "",
            "always": "" if cut or tool in NO_ALWAYS else name}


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
        if self.auto is not None and self.auto():
            log.info("다 허용으로 통과 %s", one_line(clean_text(tool), TOOL_N))
            return allow
        with self._cv:
            gen = self._gen.setdefault(sid, 0)
            while True:                              # 앞 물음이 끝날 때까지 남은 시간만큼만 줄 섬
                if self._gen[sid] != gen:
                    return {"behavior": "deny", "message": ENDED}
                if tool in self._always.get(sid, ()):          # 앞 물음에서 「항상 허용」 됐을 수 있음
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
        return allow if res == "allow" else {"behavior": "deny", "message": DENIED}

    def pending(self, sid):
        """기다리는 물음의 req (없으면 None)."""
        with self._cv:
            q = self._open.get(sid)
            return dict(q["req"]) if q and q["res"] is None else None

    def answer(self, sid, behavior, always=False, qid=None):
        """→ 오류 글 또는 None. qid 를 주면 그 물음일 때만 받음."""
        with self._cv:
            q = self._open.get(sid)
            if not q or q["res"] is not None or (qid is not None and qid != q["req"]["id"]):
                return GONE
            if behavior not in ("allow", "deny"):
                return BAD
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
