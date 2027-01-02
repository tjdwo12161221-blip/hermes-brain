"""뇌: 어댑터들의 세션을 한 목록으로. 기기 문 (gate.py) 은 이 클래스만 부릅니다.

기기에 보내는 세션 id = "<어댑터 key>:<어댑터 안 id>".
AI 의 세션은 늘 보입니다 (동의 전 (off) 만 통째로 숨김). 기기는 목록에서 사라진 id 의 캐시를 버리기 때문.
로그인 풀림 · 한도는 세션들 위에 상태 줄 하나 ("<key>:_", stalled, 고치는 한 줄) 를 더 붙이고,
설치 안 됨은 상태 줄 없이 세션만 (doctor 가 알림).
상태 확인 (agy login --status 등) 은 뒤 스레드에서 → /api/state 는 기다리지 않음.
허락 문 (2 차, permits = permit.Permits): 기다리는 허락이 있는 줄은 state="question" + req.
기기는 req.id (물음 id = "<세션 id>:<6 자>-<번호>") 로 /api/answer 를 보냄.
on_turn_end 가 있는 어댑터 (클로드) 는 차례가 끝나면 그 세션의 남은 물음을 모두 거절 (permits.cancel).
계정 여럿 (1.2): 줄의 agent = 어댑터 종류 (kind, 클로드 계정은 모두 "claude" — 기기가 로고를 이걸로 고름),
acct = 계정 표시 이름 (기본 계정 · 다른 AI = ""). id 앞붙임은 어댑터 key 그대로 (claude2:<uuid>).
기기 제목 = 바꾼 이름 (titles) 또는 원래 제목, 16 자 넘으면 15 자 + "…".
웹앱이 계정을 더하고 빼면 add_agent · drop_agent (목록을 통째로 바꿔 끼움 → 도는 중인 state 와 안 부딪힘).
PC 앱 질문 (1.4, apps = appask.AppAsk): 기기에 올린 PC 세션이 데스크톱 앱 질문 창에서 기다리면 같은 객관식을
req (kind ask, id "<세션 id>:a-<6 자>") 로 띄움. 기기 답 → apps 가 앱 창 보기를 대신 누름 (앱 창은 그대로 떠 있음).
끝나면 알림 (1.4.23, 종): set_bell 로 켠 세션 = 줄에 bell 참. 그 세션이 끝 (done) 으로 바뀌면 종을 끄고
rang {"at", "id", "title", "text"} 을 새로 씀 (기기 = at 이 커지면 진동) + on_ring(줄). 메모리에만 (뇌를 끄면 잊음).
AI 무전기 (1.5.0): send = 말 보내기 · 끼어들기 (cut) → {ok, how (app · sent · queued), mid, error}, cid 로 두 번 안 넣음.
  보낸 말 = outbox (outbox.py) → 세션 줄 outbox [{mid, text, at, st}] (있을 때만). outbox_cancel = 대기열에서 빼기.
  세션 줄 ch = 1~4 채널 (고정 세션 = 기기 설정 pins 순서, 나머지 = id 해시). answer {again} = 되묻기 말.
  허락 답은 where ("device" · "panel") 를 permits 에 넘김 (위험 명령 허락은 device 만).
받은 말 (1.6.0, msgs = msgs.Msgs): 붙어 있으면 목록에 msgs {on, new, v} · drafts [보낼 준비 답장] 을 더하고 v 에도 넣음.
"""
import hashlib
import inspect
import json
import logging
import re
import threading
import time

from . import appask
from .agents.runner import Runner, one_line
from .outbox import Outbox
from . import permit
from .permit import ask_qs

log = logging.getLogger("hermes.sessions")
ORDER = {"question": 0, "stalled": 1, "working": 2, "done": 3}
ID_RE = re.compile(r"^[A-Za-z0-9_\-:.]{1,90}$")
STATUS_TTL = 60
SHOW_STATUS = ("logged_out", "limit")
UNKNOWN = ("ready", "")                                # 첫 확인이 끝나기 전 = 준비됨으로 봄 (목록이 비지 않게)
MAX_ROWS = 96
FULL_ROWS, ROW_TEXT_N = 8, 1600                         # 위 8 줄만 답 글 전부, 나머지는 줄여서 (기기가 받는 양)
DEV_TITLE_N = 16                                       # 기기 목록 제목 글자 수
FULL_TITLE_N = 60                                      # 가상 기기 옆 칸 (넓은 화면) 제목 글자 수
GONE = "이미 끝난 물음이에요"
NO_PC = "이 세션은 기기에서 답해요"
BELL_MAX = 20                                          # 종 켠 세션 수 상한
RANG_N = 80                                            # 울림 글 글자 수
HIDE_N = 200                                           # 기기가 「PC에서 답하기」 · 「끝」 으로 닫은 물음 id 기억 수
SET_KEYS, SET_KEY_N, SET_VAL_B = 64, 40, 2048      # 기기 설정: 모두 합쳐 키 수 · 키 길이 · 값 하나 JSON 바이트
CH_N = 4                                               # 진동 채널 수
AGAIN = "질문을 잘 못 알아들었어요. 더 쉬운 말로, 예를 들어 다시 물어봐 주세요."
SENT_IN = "이미 들어갔어요"


def _thread(f):
    threading.Thread(target=f, name="hermes-status", daemon=True).start()


class Brain:
    def __init__(self, agents, cfg, clock=time.time, spawn=None, permits=None, titles=None, apps=None,
                 outbox_file=None, colors=None):
        self.agents = {a.key: a for a in agents}
        self.cfg, self.clock, self.permits, self.titles, self.apps = cfg, clock, permits, titles, apps
        self.colors = colors                           # 세션마다 색 (1.6.28, colors.Colors)
        self.spawn = spawn or _thread                  # 상태 확인을 띄우는 법 (시험은 그 자리에서 부름)
        for a in agents:
            self._hook(a)
        self._st = {}                                  # key -> (시각, (상태, 한 줄))
        self._checking = set()                         # 지금 확인 중인 key (AI 마다 하나만)
        self._lk = threading.Lock()
        self._new_t = -1e9
        self._hidden = []                              # 기기가 닫은 다음 후보 · PC 앱 질문 id (다시 안 띄움)
        self.full = {}                                 # 마지막 목록의 세션 id → 안 자른 제목 (가상 기기 옆 칸용, 기기 문엔 안 감)
        self.bells = set()                             # 끝나면 알릴 세션 id (1.4.23)
        self._last_st = {}                             # 세션 id → 지난 목록의 상태 (종 울림 판단)
        self.rang = None                               # 마지막 울림 {"at", "id", "title", "text"}
        self.on_ring = None                            # 울릴 때 부름 (줄)
        self.outbox = Outbox(clock, outbox_file)                    # 보낸 말 · 수신 확인 · cid (1.5.0)
        self.msgs = None                               # 받은 말 · 답장 준비 (1.6.0, msgs.Msgs)
        for a in agents:
            self._hook_msg(a)

    def _hook(self, a):
        if self.permits and hasattr(a, "on_turn_end") and a.on_turn_end is None:
            a.on_turn_end = lambda local, k=a.key, p=self.permits: p.cancel("%s:%s" % (k, local))

    def _hook_msg(self, a):
        cb = lambda local, mid, st, via=None, why=None, k=a.key: self.outbox.mark("%s:%s" % (k, local), mid, st, via, why)
        if hasattr(a, "on_msg"):
            if a.on_msg is None:
                a.on_msg = cb
        elif isinstance(getattr(a, "runner", None), Runner) and a.runner.on_msg is None:
            a.runner.on_msg = cb

    def add_agent(self, a):
        """돌던 중 어댑터 더하기 (웹앱 계정 더하기)."""
        self._hook(a)
        self._hook_msg(a)
        with self._lk:
            self.agents = dict(self.agents, **{a.key: a})

    def drop_agent(self, key):
        with self._lk:
            self.agents = {k: v for k, v in self.agents.items() if k != key}
            self._st.pop(key, None)

    def _on(self, key):
        return bool(self.cfg.agent(key).get("on"))

    def status(self, key):
        """캐시된 상태. 기다리지 않음 (agy login --status 는 20 초까지 걸리고 기기는 6 초면 포기).
        60 초 지났거나 없으면 뒤에서 다시 확인."""
        with self._lk:
            c = self._st.get(key)
            go = (not c or self.clock() - c[0] >= STATUS_TTL) and key not in self._checking
            if go:
                self._checking.add(key)
        if go:
            try:
                self.spawn(lambda: self._check(key))
            except Exception:
                log.exception("상태 확인을 못 띄움 %s", key)
                with self._lk:
                    self._checking.discard(key)
        with self._lk:
            c = self._st.get(key)
        return c[1] if c else UNKNOWN

    def _check(self, key):
        st = ("missing", "상태 확인 실패")
        try:
            st = tuple(self.agents[key].status())
        except Exception as e:
            log.exception("상태 확인 실패 %s", key)
            st = ("missing", "상태 확인 실패: %s" % str(e)[:80])
        finally:
            with self._lk:
                self._st[key] = (self.clock(), st)
                self._checking.discard(key)

    def _split(self, sid):
        key, _, local = str(sid or "").partition(":")
        a = self.agents.get(key)
        if not a or not local or local == "_" or not self._on(key):
            return None, None
        return a, local

    def _title(self, sid, title, n=DEV_TITLE_N):
        t = self.titles.get(sid) if self.titles else ""
        return one_line(t or title, n)

    def state(self):
        rows, full = [], {}
        for key, a in self.agents.items():
            if not self._on(key):
                continue
            st, fix = self.status(key)
            if st == "off":                            # 사용자가 아직 안 켬 (제미나이 동의 전)
                continue
            kind = getattr(a, "kind", "") or key
            acct = (getattr(a, "name", "") or key) if key != kind else ""
            if st in SHOW_STATUS:
                rows.append({"id": key + ":_", "agent": kind, "acct": acct, "title": one_line(a.label, DEV_TITLE_N),
                             "state": "stalled", "note": fix or st, "text": "", "ask": "", "age": 0, "since": None})
            try:
                got = a.sessions()
            except Exception:
                log.exception("세션 목록 실패 %s", key)
                continue
            for r in got:
                r = dict(r)
                r["id"] = "%s:%s" % (key, r.get("id"))
                r["agent"], r["acct"] = kind, acct
                if ID_RE.match(r["id"]):
                    full[r["id"]] = self._title(r["id"], r.get("title"), FULL_TITLE_N)
                    r["title"] = self._title(r["id"], r.get("title"))
                    req = self.permits.pending(r["id"]) if self.permits else None
                    nxt, pend = r.pop("next", None), r.pop("pend", None)
                    if req:
                        r["state"], r["req"] = "question", req
                    elif pend and self.apps and self.apps.app_up():   # PC 앱 질문 창이 기다림 → 기기에도 (앱이 꺼졌으면 안 띄움)
                        self._app_req(r, pend)
                    elif nxt and r.get("state") == "done":   # 답 끝 「▸ 다음:」 후보 → 기기가 골라 보냄 (/api/tell · /api/answer text)
                        h = hashlib.sha1(json.dumps([r.get("ask"), r.get("text"), nxt], ensure_ascii=False).encode("utf-8"))
                        nid = "%s:n-%s" % (r["id"], h.hexdigest()[:6])
                        if nid not in self._hidden:
                            r["req"] = {"id": nid, "kind": "next", "options": nxt}
                    self._seen(a, r["id"], r["id"][len(key) + 1:])
                    ob = self.outbox.rows(r["id"])
                    if ob:
                        r["outbox"] = ob
                    rows.append(r)
        picked = [r["id"] for r in rows if r.pop("picked", False)]
        if self.colors:                                # 고른 PC 세션 = 저절로 하나씩, 나머지 (기기에서 연 것 · 상태 줄) = 주황
            self.colors.give(picked)
            for r in rows:
                r["color"] = self.colors.get(r["id"])
        rows.sort(key=lambda r: (ORDER.get(r.get("state"), 3), r.get("age") or 0))
        self._channels(rows)
        rows = rows[:MAX_ROWS]
        self._ring(rows)
        self.full = {r["id"]: full[r["id"]] for r in rows if r["id"] in full}
        for r in rows[FULL_ROWS:]:
            t = r.get("text")
            if isinstance(t, str) and len(t) > ROW_TEXT_N:
                r["text"] = t[:ROW_TEXT_N] + " …"
        # 물음 id 도 넣음: 같은 세션에 다음 물음이 바로 떠도 v 가 바뀌게
        allow_all = bool(self.permits and self.permits.auto and self.permits.auto())   # 기기가 「다 허용 중」 표시
        rang = self.rang
        mg = self.msgs.state() if self.msgs else None
        sig = json.dumps([allow_all, rang and rang["at"], mg and mg[0]["v"]] + [(r["id"], r.get("state"), r.get("note"), (r.get("req") or {}).get("id"),
                                         r.get("title"), r.get("acct"), r.get("bell"), r.get("ch"), r.get("color"),
                                         [(m["mid"], m["st"]) for m in r.get("outbox") or ()]) for r in rows], ensure_ascii=False)
        out = {"v": hashlib.sha1(sig.encode("utf-8")).hexdigest()[:12], "now": float(self.clock()),
               "allow_all": allow_all, "sessions": rows}
        if rang:
            out["rang"] = dict(rang)
        if mg:
            out["msgs"], out["drafts"] = mg
        return out

    def _seen(self, a, sid, local):
        """훅으로 PC 앱에 넣은 말이 기록에 보이면 got (수신 확인)."""
        items = self.outbox.waiting(sid)
        if not items or not hasattr(a, "seen"):
            return
        try:
            got = a.seen(local, items)
        except Exception:
            log.exception("수신 확인 실패 %s", sid)
            return
        for mid in got or ():
            self.outbox.mark(sid, mid, "got")

    def _channels(self, rows):
        """세션 줄 ch = 1~4: 고정 세션 (기기 설정 pins) = 그 순서, 나머지 = id 해시 (세션마다 늘 같음)."""
        pins = (self.cfg.get("device") or {}).get("pins")
        pins = [p for p in pins if isinstance(p, str)] if isinstance(pins, list) else []
        for r in rows:
            sid = r["id"]
            r["ch"] = (pins.index(sid) % CH_N + 1) if sid in pins else \
                int(hashlib.sha1(sid.encode("utf-8")).hexdigest()[:8], 16) % CH_N + 1

    def _ring(self, rows):
        """종: 켠 세션이 끝으로 바뀌었으면 울림 (종 끔 · rang · on_ring), 아니면 줄에 bell 참."""
        rung = []
        with self._lk:
            for r in rows:
                sid, st = r["id"], r.get("state")
                if sid in self.bells:
                    if st == "done" and self._last_st.get(sid) != "done":
                        self.bells.discard(sid)
                        from .webpush import _summary          # 늦게 읽기 (webpush 가 암호 꾸러미를 읽어서)
                        self.rang = {"at": float(self.clock()), "id": sid, "title": str(r.get("title") or ""),
                                     "text": one_line(_summary(r.get("text") or r.get("note")) or "다 됐어요", RANG_N)}
                        rung.append(r)
                    else:
                        r["bell"] = True
            self._last_st = {r["id"]: r.get("state") for r in rows}
        for r in rung:
            log.info("종 울림 %s", r["id"])
            if self.on_ring:
                try:
                    self.on_ring(r)
                except Exception:
                    log.exception("종 on_ring 실패")

    def set_bell(self, sid, on):
        """끝나면 알림 켜기 · 끄기 → 오류 글 또는 None."""
        a, _ = self._split(sid)
        if not a:
            return "없는 세션이에요"
        with self._lk:
            if on and sid not in self.bells and len(self.bells) >= BELL_MAX:
                return "종은 %d 개까지예요" % BELL_MAX
            (self.bells.add if on else self.bells.discard)(sid)
        return None

    def _app_req(self, r, pend):
        st, why = self.apps.status(r["id"], pend["tid"])
        if st == "sending":
            r["state"], r["note"] = "working", appask.BUSY
            return
        qs = ask_qs(pend.get("questions"))
        rid = "%s:a-%s" % (r["id"], appask.tag(pend["tid"]))
        if rid in self._hidden:                          # 기기에서 「PC에서 답하기」
            r["note"] = "PC 앱에서 답 기다림"
            return
        if qs:
            r["state"] = "question"
            r["req"] = {"id": rid, "kind": "ask", "questions": qs, "via": "app", "pc": True}
            if self.apps.in_use():                         # PC 를 쓰는 중 → 기기는 보기만, 답은 PC 에서
                why = appask.IN_USE
            if why:                                        # why = 질문 카드에 한 줄 (1.6.12: 전엔 왜 안 들어갔는지 안 보였음)
                r["note"] = r["req"]["why"] = why

    def _answer_app(self, sid, t, body):
        a, local = self._split(sid)
        pend = a.app_ask(local) if a and self.apps and hasattr(a, "app_ask") else None
        if not pend or appask.tag(pend["tid"]) != t:
            return 409, {"ok": False, "error": GONE}
        if body.get("behavior") == "deny":
            return 400, {"ok": False, "error": "거절은 PC 앱에서"}
        if not self.apps.app_up():
            return 409, {"ok": False, "error": appask.ERRS["noapp"]}
        text = body.get("text") if body.get("answers") is None else None
        err = self.apps.start(sid, local, pend, body.get("answers"), text=text)
        if err:
            return 400, {"ok": False, "error": err}
        return 200, {"ok": True, "error": None}

    def session(self, sid, n=1):
        a, local = self._split(sid)
        if not a:
            return None
        d = a.detail(local, n)
        if d is None:
            return None
        d = dict(d)
        d["id"] = sid
        return d

    def tell(self, sid, text, files=()):
        """옛 모양 → (how, 오류). how = app · sent · queued · error."""
        _, res = self.send(sid, text, files)
        return (res["how"], None) if res["ok"] else ("error", res["error"])

    def send(self, sid, text, files=(), cid=None, cut=False):
        """말 보내기 · 끼어들기 (1.5.0) → (코드, {ok, how, mid, error[, dup]}). cid = 10 분 안 같은 cid 는 첫 결과 그대로."""
        if cid is not None:
            prev = self.outbox.claim(cid)
            if prev is not None:
                return 200, prev
        res = {"ok": False, "how": "error", "mid": None, "error": "PC 오류"}
        try:
            res = self._send(sid, text, files, cut)
        finally:
            if cid is not None:
                self.outbox.done(cid, res)
        return (200 if res["ok"] else 409), res

    @staticmethod
    def _takes_mid(f):
        try:
            return "mid" in inspect.signature(f).parameters
        except (TypeError, ValueError):
            return False

    def _send(self, sid, text, files, cut):
        def bad(e):
            return {"ok": False, "how": "error", "mid": None, "error": e}
        a, local = self._split(sid)
        if not a:
            return bad("없는 세션이에요")
        st, fix = self.status(a.key)
        if st != "ready":
            return bad(fix or st)
        if not str(text or "").strip():
            return bad("빈 말이에요")
        runner = getattr(a, "runner", None) if isinstance(getattr(a, "runner", None), Runner) else None
        f = (getattr(a, "cut", None) or (runner.cut if runner else None)) if cut else a.tell
        if f is None:
            return bad("이 AI 는 끼어들기를 못 해요")
        if self._takes_mid(f):
            mid = self.outbox.new(sid, str(text).strip())
            _, err = f(local, text, files, mid=mid)
            if err:
                self.outbox.mark(sid, mid, "drop")
                return bad(err)
            m = self.outbox.get(sid, mid) or {}
            how = "queued" if m.get("st") == "queued" else "app" if m.get("via") == "app" else "sent"
            return {"ok": True, "how": how, "mid": mid, "error": None}
        busy = any(r.get("id") == local and r.get("state") == "working" for r in a.sessions())   # mid 모르는 어댑터 (덧붙이기)
        _, err = f(local, text, files)
        if err:
            return bad(err)
        return {"ok": True, "how": "queued" if busy else "sent", "mid": None, "error": None}

    def outbox_cancel(self, sid, mid):
        """아직 안 들어간 말 빼기 → (코드, {ok, error})."""
        a, local = self._split(sid)
        m = self.outbox.get(sid, mid) if a else None
        if not m:
            return 404, {"ok": False, "error": "없는 말이에요"}
        if m["st"] == "fail":                            # 못 넣은 말 = 목록에서 치우기 (1.6.12)
            self.outbox.mark(sid, mid, "drop")
            return 200, {"ok": True, "error": None}
        if m["st"] != "queued":
            return 409, {"ok": False, "error": SENT_IN}
        runner = getattr(a, "runner", None)
        f = getattr(a, "unqueue", None) or (runner.unqueue if isinstance(runner, Runner) else None)
        if f is None or not f(local, mid):
            return 409, {"ok": False, "error": SENT_IN}
        self.outbox.mark(sid, mid, "drop")
        return 200, {"ok": True, "error": None}

    def new(self, text, key=None):
        text = str(text or "").strip()
        if not text:
            return "빈 말이에요"
        now = self.clock()
        with self._lk:
            if now - self._new_t < 10:
                return "새 세션은 10 초에 하나만 열어요"
            prev, self._new_t = self._new_t, now
        err = self._new(text, key)
        if err:                                          # 못 열었으면 바로 다시 해 볼 수 있게 (1.6.12)
            with self._lk:
                self._new_t = prev
        return err

    def _new(self, text, key):
        if key is not None:                              # 골라서 보낸 계정 = 그 계정만 (다른 계정으로 몰래 안 엶)
            if key in self.agents and self._on(key) and self.status(key)[0] == "ready":
                return self.agents[key].tell(None, text)[1]
            return "고른 AI 를 지금 못 써요"
        first = self.cfg.get("new_agent") or "claude"
        for k in [first] + [k for k in self.agents if k != first]:
            if k in self.agents and self._on(k) and self.status(k)[0] == "ready":
                _, err = self.agents[k].tell(None, text)
                return err
        return "쓸 수 있는 AI 가 없어요 · PC 웹앱 「판 · 확인」 을 봐 주세요"

    def stop(self, sid):
        a, local = self._split(sid)
        if not a:
            return "없는 세션이에요"
        err = a.stop(local)
        if self.permits:
            self.permits.cancel(sid)                     # 일하는 중이 아니어도 남은 물음은 닫음 (5 분 안 막히게)
        return err

    def _hide(self, qid):
        with self._lk:
            if qid not in self._hidden:
                self._hidden.append(qid)
                del self._hidden[:-HIDE_N]

    def answer(self, body, where="device"):
        """기기 답. 펌웨어 · 옛 PC 쪽 (tower) 모양도 받음: 다음 후보 = {"id", "text"}, 「PC에서 답하기」 · 「끝」 = {"id", "pc": true},
        허락 · 객관식에 말로 답 = {"id", "text"}. 되묻기 (1.5.0) = {"id", "again": true} → AGAIN 을 말로 답함 (물음 닫힘).
        where = 답이 온 곳 ("device" · "panel" = 가상 기기 옆 칸) → 위험 명령 허락은 device 만."""
        qid = str(body.get("id") or "")
        sid, _, tail = qid.rpartition(":")               # 물음 id = "<세션 id>:<6 자>-<번호>"
        pc = bool(body.get("pc"))
        if body.get("again") is True:                    # 되묻기: 보기 · 허락 대신 쉬운 말로 다시 물어 달라는 말
            if tail.startswith("n-") or pc:
                return 400, {"ok": False, "error": "되물을 질문이 아니에요"}
            body = {"id": qid, "text": AGAIN}
        if tail.startswith("n-") or tail.startswith("a-"):
            if pc:                                       # 다음 후보 닫기 · PC 앱 질문은 PC 에서
                self._hide(qid)
                return 200, {"ok": True, "error": None}
            if tail.startswith("a-"):                    # PC 앱 질문 창 (1.4)
                return self._answer_app(sid, tail[2:], body)
            text = str(body.get("text") or "").strip()
            if not text:
                return 400, {"ok": False, "error": "보낼 말이 비었어요"}
            st, err = self.tell(sid, text[:2000])
            if err:
                return 400, {"ok": False, "error": err}
            self._hide(qid)
            return 200, {"ok": True, "error": None}
        if pc:
            return 409, {"ok": False, "error": NO_PC}
        if not self.permits or not sid or not self.permits.pending(sid):
            return 409, {"ok": False, "error": GONE}
        err = self.permits.answer(sid, body.get("behavior"), bool(body.get("always")), qid=qid, answers=body.get("answers"),
                                  text=body.get("text"), where=where)
        if err:
            return (409 if err == GONE else 403 if err == permit.DANGER_DEV else 400), {"ok": False, "error": err}
        return 200, {"ok": True, "error": None}

    def settings(self):
        return self.cfg.get("device") or {}

    def set_settings(self, d):
        """기기 설정 덮어쓰기. 키가 끝없이 쌓여 config.json 이 커지지 않게 상한 (넘으면 오류 글 → 400)."""
        if not isinstance(d, dict) or len(d) > SET_KEYS:
            return "설정 모양이 이상해요"
        clean = {}
        for k, v in d.items():
            if not isinstance(k, str) or not 0 < len(k) <= SET_KEY_N:
                return "설정 이름이 이상해요"
            if len(json.dumps(v, ensure_ascii=False).encode("utf-8", "replace")) > SET_VAL_B:
                return "설정 값이 너무 커요: " + k
            if isinstance(v, (bool, int, float)):
                clean[k] = v
            elif isinstance(v, str) and len(v) <= 40:
                clean[k] = v
            elif isinstance(v, list) and len(v) <= 32 and all(isinstance(x, str) and len(x) <= 200 for x in v):
                clean[k] = v
            else:
                return "설정 값이 이상해요: " + k
        cur = self.cfg.get("device") or {}
        new = [k for k in clean if k not in cur]
        if new and len(cur) + len(new) > SET_KEYS:      # 있던 키 고치기는 늘 됨
            return "설정이 너무 많아요"
        cur.update(clean)
        self.cfg.set("device", cur)
        return None
