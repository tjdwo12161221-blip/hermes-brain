"""화면 없는 AI 도구 (claude -p · agy -p) 를 차례마다 한 번씩 부르는 공통 일꾼.

- 세션마다 차례 기록 (me · reply · err · start · end) 을 자료 폴더 JSON 하나에 저장
- tell = 바로 돌아옴. 일하는 중이면 대기열에 넣고 차례가 끝나면 이어서
- stop = 지금 차례를 멈춤 (cancel 이 섬) + 대기열 비움. 멈춘 뒤 (끄는 중) 들어온 말은 그다음 차례로 돎
- 1.5.0: 말마다 mid (뇌 outbox) → on_msg(sid, mid, st): 대기열에 들어감 queued · 바로 돎 sent · 차례 시작 got ·
  stop 으로 버림 drop. unqueue = 대기열에서 하나 빼기, cut = 지금 차례를 멈추고 이 말을 대기열 맨 앞에 (남은 대기열은 그대로)

run_fn(sid, native, text, files, cancel) -> (reply, native, err)
  native = 그 AI 쪽 대화 id (클로드는 sid 그대로, agy 는 agy 가 준 id). 처음엔 None
  멈추면 Cancelled 를 던짐 (run_cmd 가 던져 줌)
  add() 로 cwd 를 준 세션만 run_fn(..., cwd=폴더) 로 부름 (3 차: PC 에서 연 클로드 세션은 그 폴더에서 이어 감)
"""
import json
import logging
import os
import re
import subprocess
import threading
import time
import uuid
from pathlib import Path

from ..config import clean_text, write_atomic

log = logging.getLogger("hermes.runner")
TITLE_N, TEXT_N, ASK_N, NOTE_N = 40, 1600, 400, 70
NEXT_RE = re.compile(r"^[\s*_>`-]*▸\s*다음\s*[:：]\s*(.+?)[\s*_`]*$")
NEXT_K, NEXT_L = 4, 30                          # 다음 후보 최대 4 개 · 한 개 30 자 (규칙은 8~20 자, 조금 넘쳐도 안 자르게)


def next_opts(text):
    """답 맨 끝 줄 「▸ 다음: 가 | 나 | 다」 → ["가", "나", "다"] (없으면 [])."""
    lines = [x for x in str(text or "").splitlines() if x.strip()]
    m = NEXT_RE.match(lines[-1]) if lines else None
    if not m:
        return []
    out = []
    for x in m.group(1).split("|"):
        x = one_line(x.strip(" *_`"), NEXT_L)
        if x and x not in out:
            out.append(x)
    return out[:NEXT_K]


STOPPED = "멈춤"             # 사람이 「멈추기」 를 눌러 끝난 차례의 오류 글 (줄 note 로 나감 · 폰 알림 · 기기 불빛은 이것을 뺌)


class Cancelled(Exception):
    pass


def one_line(s, n):
    s = " ".join(str(s or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def safe_arg(text):
    """「-」 로 시작하는 말은 옵션으로 읽히니 앞에 빈칸."""
    return " " + text if text.startswith("-") else text


def kill_tree(p):
    """프로세스와 그 자식 (도구 · 훅) 까지 끔. 자식이 파이프를 쥐고 있으면 communicate 가 안 끝나서.
    윈도우 = taskkill /T (부모가 살아 있어야 자식을 찾으니 p.kill 보다 먼저)."""
    if os.name == "nt":
        exe = os.path.join(os.environ.get("SystemRoot") or r"C:\Windows", "System32", "taskkill.exe")
        try:
            subprocess.run([exe, "/T", "/F", "/PID", str(p.pid)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=5, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError):
            log.warning("taskkill 실패 %s", p.pid, exc_info=True)
    try:
        p.kill()
    except OSError:
        pass


def run_cmd(args, cwd, env, timeout, cancel):
    """프로세스 하나 실행. 입력은 닫음 · 창 안 띄움. cancel 이 서면 끄고 Cancelled, timeout 넘으면 끄고 (-1, "", "시간 초과").
    → (종료 코드, 표준 출력, 표준 오류)"""
    Path(cwd).mkdir(parents=True, exist_ok=True)
    p = subprocess.Popen(args, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    got = {}

    def read():
        got["o"], got["e"] = p.communicate()

    th = threading.Thread(target=read, daemon=True)
    th.start()
    t0 = time.monotonic()
    while th.is_alive():
        th.join(0.1)
        stop = cancel.is_set()
        if stop or time.monotonic() - t0 > timeout:
            kill_tree(p)
            th.join(5)
            if stop:
                raise Cancelled()
            return -1, "", "시간 초과"
    dec = lambda b: (b or b"").decode("utf-8", "replace")
    return p.returncode, dec(got.get("o")), dec(got.get("e"))


class Runner:
    def __init__(self, key, store, run_fn, clock=time.time):
        self.key, self.store, self.run_fn, self.clock = key, Path(store), run_fn, clock
        self.on_msg = None          # (sid, mid, st) → 뇌 outbox (1.5.0)
        self.lk = threading.Lock()
        self.live = {}              # sid -> cancel Event (일하는 중인 세션)
        self.db = self._load()      # sid -> {"title", "native", "created", "turns": [...], "queue": [[text, files], ...]}

    def _load(self):
        try:
            db = json.loads(self.store.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            db = {}
        if not isinstance(db, dict):
            db = {}
        for s in db.values():
            for t in s.get("turns", []):
                if t.get("end") is None:                     # 뇌가 꺼질 때 돌던 차례
                    t["end"] = t.get("start")
                    t["err"] = t.get("err") or "중단됨 (PC 의 Collo 가 다시 켜짐)"
            s["queue"] = []
        return db

    def _save(self):                                         # lk 안에서만 부름
        try:
            write_atomic(self.store, json.dumps(self.db, ensure_ascii=False))
        except Exception:                                    # 저장 실패로 일꾼이 죽으면 세션이 「작업 중」 에 갇힘
            log.exception("차례 기록 저장 실패 %s", self.key)

    def _note(self, sid, mid, st):
        if mid and self.on_msg:
            try:
                self.on_msg(sid, mid, st)
            except Exception:
                log.exception("outbox 알림 실패 %s", self.key)

    def tell(self, sid, text, files=(), mid=None, front=False):
        text = clean_text(str(text or "")).strip()
        if not text:
            return sid, "빈 말이에요"
        files = [str(f) for f in files]
        with self.lk:
            if sid is None:
                sid = str(uuid.uuid4())
                self.db[sid] = {"title": one_line(text, TITLE_N), "native": None, "created": self.clock(),
                                "turns": [], "queue": []}
            s = self.db.get(sid)
            if s is None:
                return sid, "없는 세션이에요"
            if sid in self.live:
                s["queue"].insert(0, [text, files, mid]) if front else s["queue"].append([text, files, mid])
                self._note(sid, mid, "queued")
                return sid, None
            self.live[sid] = threading.Event()
            self._save()
            self._note(sid, mid, "sent")
        threading.Thread(target=self._work, args=(sid, text, files, mid), daemon=True).start()
        return sid, None

    def unqueue(self, sid, mid):
        """대기열에서 그 말을 뺌 → 뺐나."""
        with self.lk:
            q = (self.db.get(sid) or {}).get("queue") or []
            for x in q:
                if len(x) > 2 and x[2] == mid:
                    q.remove(x)
                    self._save()
                    return True
        return False

    def queued(self, sid):
        with self.lk:
            return [x[2] for x in (self.db.get(sid) or {}).get("queue") or [] if len(x) > 2 and x[2]]

    def cut(self, sid, text, files=(), mid=None):
        """끼어들기: 일하는 중이면 지금 차례를 멈추고 이 말을 맨 앞에 (남은 대기열은 그대로) · 아니면 그냥 tell."""
        with self.lk:
            ev = self.live.get(sid)
            if ev is not None:
                ev.set()
        return self.tell(sid, text, files, mid, front=ev is not None)

    def add(self, sid, title, native=None, cwd=None):
        """밖에서 만든 세션 (PC 에서 연 클로드 세션) 을 이어 갈 수 있게 등록. 이미 있으면 cwd 만 새로."""
        with self.lk:
            s = self.db.get(sid)
            if s is None:
                s = self.db[sid] = {"title": one_line(title, TITLE_N), "native": native, "created": self.clock(),
                                    "turns": [], "queue": []}
            if cwd:
                s["cwd"] = str(cwd)

    def _work(self, sid, text, files, mid=None):
        while True:
            with self.lk:
                s, cancel = self.db[sid], self.live[sid]
                turn = {"me": text, "reply": None, "err": None, "start": self.clock(), "end": None}
                s["turns"].append(turn)
                native = s.get("native")
                kw = {"cwd": s["cwd"]} if s.get("cwd") else {}     # 없으면 옛 부름 그대로 (agy · echo)
                self._save()
                self._note(sid, mid, "got")                        # 차례 기록에 내 말이 들어감
            try:
                reply, native2, err = self.run_fn(sid, native, text, files, cancel, **kw)
            except Cancelled:
                reply, native2, err = None, None, STOPPED
            except Exception as e:                           # 일꾼은 안 죽음
                reply, native2, err = None, None, "실행 오류: " + one_line(e, 120)
            reply, native2, err = clean_text(reply), clean_text(native2), clean_text(err)   # CLI 출력 속 깨진 글자
            with self.lk:
                if err and cancel.is_set():                  # 멈추는 사이 도구가 낸 오류 = 그래도 사람이 멈춘 것
                    err = STOPPED
                turn.update(reply=reply, err=err, end=self.clock())
                if native2:
                    s["native"] = native2
                if cancel.is_set():                          # 대기열은 stop 이 비움 → 남은 건 멈춘 뒤 들어온 말
                    self.live[sid] = threading.Event()
                if not s["queue"]:
                    del self.live[sid]
                    self._save()
                    return
                text, files, mid = (s["queue"].pop(0) + [None])[:3]
                self._save()

    def stop(self, sid):
        with self.lk:
            ev = self.live.get(sid)
            if ev is None:
                return "일하는 중이 아니에요"
            ev.set()
            for x in self.db[sid]["queue"]:
                self._note(sid, x[2] if len(x) > 2 else None, "drop")
            self.db[sid]["queue"].clear()
            return None

    def busy(self, sid):
        with self.lk:
            return sid in self.live

    def rows(self):
        now, out = self.clock(), []
        with self.lk:
            for sid, s in self.db.items():
                t = s["turns"][-1] if s["turns"] else None
                working = sid in self.live
                if working:
                    state = "working"
                    note = "작업 중" + (" · 대기 %d" % len(s["queue"]) if s["queue"] else "")
                elif t and t.get("err"):
                    state, note = "stalled", one_line(t["err"], NOTE_N)
                else:
                    state, note = "done", one_line(t.get("reply") if t else "", NOTE_N)
                last = (t.get("end") or t.get("start")) if t else s.get("created")
                out.append({
                    "id": sid,
                    "title": s.get("title") or "세션",
                    "state": state,
                    "note": note,
                    "text": ((t.get("reply") or "") if t else "")[:TEXT_N],
                    "ask": ((t.get("me") or "") if t else "")[:ASK_N],
                    "next": next_opts(t.get("reply")) if state == "done" and t else [],
                    "age": max(0, int(now - (last or now))),
                    "since": max(0, int(now - t["start"])) if working and t else None,
                })
        return out

    def detail(self, sid, n=1):
        n = max(1, min(int(n or 1), 30))
        with self.lk:
            s = self.db.get(sid)
            if s is None:
                return None
            feed = []
            for t in s["turns"][-n:][::-1]:
                items = []
                if t.get("reply"):
                    items.append({"t": t["reply"], "final": True})
                if t.get("err"):
                    items.append({"t": "[오류] " + t["err"], "final": True})
                feed.append({"me": t.get("me") or "", "me_imgs": [], "items": items})
            return {"id": sid, "feed": feed, "more": len(s["turns"]) > n}
