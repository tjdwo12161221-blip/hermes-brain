"""보낸 말 대기열 · 수신 확인 (1.5.0 「AI 무전기」).

말 하나 = {mid, text (40 자), at, st} · st = "queued" (아직 안 들어감) | "sent" (넣었음, 기록엔 아직) | "got" (기록에 나타남)
 | "fail" (끝내 못 들어감, 1.6.12: 까닭 why · 글 200 자 · 하루 동안).
file 을 주면 아직 안 들어간 말만 자료 폴더에 적어 둠 → 뇌가 다시 켜지면 그 말들은 fail (전엔 말없이 사라짐).
어댑터가 on_msg(어댑터 안 id, mid, st, via) 로 알려 줌 (runner = 차례 시작 때 got · PC 앱 = 훅으로 넣으면 sent, via "app").
via "app" 인 sent 는 뇌가 목록을 만들 때 어댑터 seen() 으로 기록을 보고 got 으로 바꿈.
got 은 2 분, 끝내 기록에 안 보이는 sent 는 30 분 뒤 목록에서 빠짐. 세션 줄엔 최근 5 개만.
cid (기기가 만든 고유 글자) = 10 분 안에 같은 cid 가 다시 오면 다시 넣지 않고 첫 결과를 돌려줌 (성공한 것만 기억).
"""
import itertools
import json
import logging
import re
import secrets
import threading
from pathlib import Path

from .agents.runner import one_line
from .config import write_atomic

log = logging.getLogger("hermes.outbox")

TEXT_N, SHOW_N, KEEP_N, SIDS_N = 40, 5, 20, 200
GOT_S, SENT_S, CID_S, CID_N = 120, 1800, 600, 500
FAIL_S, FAIL_N = 86400, 200
RESTARTED = "PC 의 Hermes 가 다시 켜져서 못 넣었어요"
CID_RE = re.compile(r"^[\x21-\x7e]{1,40}$")      # 보이는 ASCII 40 자까지


def ok_cid(c):
    return isinstance(c, str) and bool(CID_RE.match(c))


class Outbox:
    def __init__(self, clock, file=None):
        self.clock, self.file = clock, Path(file) if file else None
        self._lk = threading.Lock()
        self._box = {}                                 # 뇌 세션 id → [말]
        self._cid = {}                                 # cid → (시각, 결과 dict) · None = 처리 중
        self._cv = threading.Condition(self._lk)
        self._tag = secrets.token_hex(2)
        self._n = itertools.count(1)
        self._kept = "{}"
        if self.file:
            with self._lk:
                self._load()

    def _mid(self):
        return "%s%d" % (self._tag, next(self._n))

    def _load(self):
        now = float(self.clock())
        try:
            d = json.loads(self.file.read_text(encoding="utf-8"))
            for sid, ms in list(d.items())[-SIDS_N:]:
                self._box[str(sid)] = [
                    {"mid": self._mid(), "text": one_line(m["full"], TEXT_N), "full": str(m["full"]), "at": float(m["at"]), "st": "fail",
                     "via": None, "t": float(m["t"]) if m["st"] == "fail" else now, "why": str(m.get("why") or RESTARTED)} for m in ms[-KEEP_N:]]
        except FileNotFoundError:
            return
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            log.warning("못 넣은 말 기록을 못 읽었어요")
        self._save()

    def _save(self):                                   # _lk 안에서만. 안 들어간 말이 바뀔 때만 씀
        if not self.file:
            return
        s = json.dumps({sid: ms for sid, ms in ((sid, [{k: m.get(k) for k in ("full", "at", "t", "st", "why")} for m in box
                                                          if m["st"] in ("queued", "fail")]) for sid, box in self._box.items()) if ms},
                       ensure_ascii=False)
        if s == self._kept:
            return
        try:
            write_atomic(self.file, s)
            self._kept = s
        except OSError:
            log.warning("못 넣은 말 기록을 못 썼어요")

    def new(self, sid, text, st="sent"):
        mid = self._mid()
        with self._lk:
            box = self._box.setdefault(sid, [])
            box.append({"mid": mid, "text": one_line(text, TEXT_N), "full": str(text), "at": float(self.clock()),
                        "st": st, "via": None, "t": float(self.clock())})
            del box[:-KEEP_N]
            while len(self._box) > SIDS_N:
                self._box.pop(next(iter(self._box)))
        return mid

    def mark(self, sid, mid, st, via=None, why=None):
        with self._lk:
            for m in self._box.get(sid, ()):
                if m["mid"] == mid:
                    if st == "drop":
                        self._box[sid].remove(m)
                    elif not (m["st"] == "got" and st != "got"):   # got 뒤로 되돌리지 않음
                        m["st"], m["t"] = st, float(self.clock())
                        if via:
                            m["via"] = via
                        if st == "fail":
                            m["why"] = one_line(why or "못 넣었어요", FAIL_N)
                    self._save()
                    return True
        return False

    def get(self, sid, mid):
        with self._lk:
            m = next((m for m in self._box.get(sid, ()) if m["mid"] == mid), None)
            return dict(m) if m else None

    def waiting(self, sid):
        """기록을 볼 말들 (via app · sent) → [(mid, 원문, at)]."""
        with self._lk:
            return [(m["mid"], m["full"], m["at"]) for m in self._box.get(sid, ()) if m["st"] == "sent" and m["via"] == "app"]

    def rows(self, sid):
        """세션 줄의 outbox (오래된 것 정리 뒤 최근 5 개) · 없으면 []."""
        now = self.clock()
        with self._lk:
            box = self._box.get(sid)
            if not box:
                return []
            box[:] = [m for m in box if not (m["st"] == "got" and now - m["t"] > GOT_S)
                      and not (m["st"] == "sent" and now - m["t"] > SENT_S) and not (m["st"] == "fail" and now - m["t"] > FAIL_S)]
            self._save()
            return [dict({"mid": m["mid"], "text": m["text"], "at": m["at"], "st": m["st"]},
                         **({"text": one_line(m["full"], FAIL_N), "why": m["why"]} if m["st"] == "fail" else {})) for m in box[-SHOW_N:]]

    # ── cid (같은 말 두 번 안 넣기) ──
    def claim(self, cid, wait_s=30):
        """처음 온 cid = None (처리하고 done 부름). 이미 처리된 cid = 그 결과. 처리 중이면 끝날 때까지 기다림."""
        with self._cv:
            now = self.clock()
            for k in [k for k, v in self._cid.items() if v is not None and now - v[0] > CID_S]:
                del self._cid[k]
            if cid in self._cid and self._cid[cid] is None:
                self._cv.wait_for(lambda: self._cid.get(cid) is not None, wait_s)
            v = self._cid.get(cid)
            if v is not None:
                return dict(v[1], dup=True)
            self._cid[cid] = None
            while len(self._cid) > CID_N:
                self._cid.pop(next(iter(self._cid)))
            return None

    def done(self, cid, res):
        """처리 끝. 성공만 기억 (실패는 아무것도 안 넣었으니 다시 보내면 다시 해 봄)."""
        with self._cv:
            if res.get("ok"):
                self._cid[cid] = (self.clock(), dict(res))
            else:
                self._cid.pop(cid, None)
            self._cv.notify_all()
