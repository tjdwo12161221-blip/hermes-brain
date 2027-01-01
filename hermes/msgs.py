"""받은 말 (1.6.0): 텔레그램 · 메일에서 온 말을 기기에 보이고, 고른 세션에 넘기고, 클로드가 쓴 답장을 기기에서 보냄.

뇌는 전달만 (요약 · 분석은 세션이). 연결 (tg.py · mail.py) 은 add() 로 받은 말을 넣고, reply() · fetch() 로 답장 · 첨부.
받은 말 하나 = {id, src ("tg" · "mail"), chat, from, subject?, text (앞 4000 자), at, new, files [{name, size}]}
  + 뇌만 아는 칸 ref (텔레 = 방 · 글 번호, 메일 = uid · Message-ID · 보낸 주소 · References) · sid (넘긴 세션).
최근 200 개 메모리 + 자료 폴더 msgs.jsonl (켤 때 다시 읽음, 커지면 200 개만 남겨 다시 씀).
id: 텔레 = "tg.<방>.<글>", 메일 = "mail.<uidvalidity>.<uid>" (같은 말이 두 번 와도 하나).
넘기기 (hand) = /api/tell 과 같은 길 (brain.send · cid 두 번 막기 · how 그대로). 첨부는 넘길 때 inbox_files\\ 에 받음.
답장 준비 (draft) = MCP 도구 reply_draft → drafts (drafts.json) · 보내기 (send_draft) 는 기기 문 · 가상 기기 화면에서만.
비밀 (api_hash · 메일 비밀번호 · tg.session) 은 연결 쪽 파일에만, 여기 · 로그 · 응답엔 없음. 받은 글은 로그에 안 남김.
"""
import collections
import datetime
import hashlib
import json
import logging
import re
import threading
import time
from pathlib import Path

from . import config
from .config import clean_text, write_atomic

log = logging.getLogger("hermes.msgs")
SRCS = ("tg", "mail")
KEEP_N, TEXT_N, IDS_N, SAY_N, LIST_N = 200, 4000, 20, 2000, 50
HAND_N = 12000                     # 세션에 넣는 글 상한 (넘으면 전문을 파일로 · 명령 줄 길이)
DRAFT_N, DRAFT_KEEP = 4000, 30
FILES_N = 10
ID_RE = re.compile(r"^(tg|mail)\.-?[0-9]{1,20}\.[0-9]{1,20}$")
DRAFT_RE = re.compile(r"^d[0-9a-f]{4}[0-9]{1,6}$")
NAME = {"tg": "텔레", "mail": "메일"}
REPLY_HINT = "(답장 = hermes 도구 reply_draft 로 src · id · text)"
WAIT = "기기에서 보내기를 기다려요 (아직 안 보냄)"
PUB = ("id", "src", "chat", "from", "subject", "text", "at", "new", "files")
DRAFT_PUB = ("id", "src", "to_label", "subject", "text", "sid", "at")
CID_S = 600


def ok_id(s):
    return isinstance(s, str) and bool(ID_RE.match(s))


def _at(t):
    """시각 (초) → "12-21 10:00"."""
    try:
        return datetime.datetime.fromtimestamp(float(t)).strftime("%m-%d %H:%M")
    except (TypeError, ValueError, OSError, OverflowError):
        return ""


def _one(s, n):
    return " ".join(str(s or "").split())[:n]


def safe_name(s):
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", str(s or "")).strip(" .")
    return s[:120] or "file"


class Msgs:
    def __init__(self, brain=None, data=None, clock=time.time):
        self.brain = brain                             # brain.send(sid, text, cid=) 로 넘김
        self.data = data or config.data_dir
        self.clock = clock
        self.links = {}                                # src → 연결 (tg.Tg · mail.Mail): on() · reply(ref, text, item) · fetch(ref, item, dir)
        self._lk = threading.Lock()
        self._items = collections.OrderedDict()        # id → 받은 말 (오래된 것 먼저)
        self._drafts = []
        self._v = 0
        self._cid = {}                                 # 보내기 cid → (시각, 결과)
        self._sending = set()
        self._tag = hashlib.sha1(str(clock()).encode()).hexdigest()[:4]
        self._n = 0
        self._load()

    # ---- 파일 ----

    def _path(self, name):
        return Path(self.data()) / name

    def _load(self):
        try:
            lines = self._path("msgs.jsonl").read_text(encoding="utf-8").splitlines()
        except OSError:
            lines = []
        for ln in lines[-KEEP_N:]:
            try:
                m = json.loads(ln)
            except ValueError:
                continue
            if isinstance(m, dict) and ok_id(m.get("id")):
                self._items[m["id"]] = m
                self._items.move_to_end(m["id"])
        while len(self._items) > KEEP_N:
            self._items.popitem(last=False)
        try:
            d = json.loads(self._path("drafts.json").read_text(encoding="utf-8"))
            self._drafts = [x for x in d if isinstance(x, dict) and DRAFT_RE.match(str(x.get("id")))] if isinstance(d, list) else []
        except (OSError, ValueError):
            self._drafts = []

    def _append(self, m):
        p = self._path("msgs.jsonl")
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, "a", encoding="utf-8", errors="replace", newline="\n") as f:
                f.write(json.dumps(m, ensure_ascii=False) + "\n")
            if p.stat().st_size > 4 * 1024 * 1024:     # 커지면 지금 들고 있는 것만 남김
                self._rewrite()
        except OSError:
            log.warning("받은 말을 파일에 못 썼어요")

    def _rewrite(self):
        write_atomic(self._path("msgs.jsonl"), "".join(json.dumps(m, ensure_ascii=False) + "\n" for m in self._items.values()))

    def _save_drafts(self):
        try:
            write_atomic(self._path("drafts.json"), json.dumps(self._drafts, ensure_ascii=False))
        except OSError:
            log.warning("답장 준비를 파일에 못 썼어요")

    # ---- 받기 ----

    def on(self):
        """붙은 연결 ["tg", "mail"] (붙인 것만)."""
        out = []
        for s in SRCS:
            ln = self.links.get(s)
            try:
                if ln is not None and ln.on():
                    out.append(s)
            except Exception:
                log.exception("연결 상태 읽기 실패 %s", s)
        return out

    def add(self, item):
        """연결이 받은 말 하나 → 참 (새것) · 거짓 (이미 있음 · 모양 이상)."""
        item = clean_text(dict(item))
        if not ok_id(item.get("id")) or item.get("src") not in SRCS or not item["id"].startswith(item["src"] + "."):
            return False
        files = [{"name": _one(f.get("name"), 120), "size": int(f.get("size") or 0)}
                 for f in item.get("files") or () if isinstance(f, dict)][:FILES_N]
        m = {"id": item["id"], "src": item["src"], "chat": _one(item.get("chat"), 80), "from": _one(item.get("from"), 80),
             "text": str(item.get("text") or "")[:TEXT_N], "at": float(item.get("at") or self.clock()), "new": True,
             "files": files, "ref": item.get("ref") if isinstance(item.get("ref"), dict) else {}, "sid": ""}
        if item["src"] == "mail":
            m["subject"] = _one(item.get("subject"), 200)
        with self._lk:
            if m["id"] in self._items:
                return False
            self._items[m["id"]] = m
            while len(self._items) > KEEP_N:
                self._items.popitem(last=False)
            self._v += 1
            self._append(m)
        log.info("받은 말 %s", m["src"])               # 글 · 보낸 사람은 안 남김
        return True

    def get(self, mid):
        with self._lk:
            m = self._items.get(mid)
            return json.loads(json.dumps(m)) if m else None

    def _pub(self, m):
        return {k: m[k] for k in PUB if k in m}

    def listing(self, src, n=30):
        if src not in SRCS:
            raise ValueError("src")
        n = max(1, min(int(n or 30), LIST_N))
        with self._lk:
            got = [self._pub(m) for m in reversed(self._items.values()) if m["src"] == src][:n]
        return json.loads(json.dumps(got))

    def seen(self, ids):
        ids = self._ids(ids)
        with self._lk:
            k = 0
            for i in ids:
                m = self._items.get(i)
                if m and m["new"]:
                    m["new"] = False
                    k += 1
            if k:
                self._v += 1
        return {"ok": True, "error": None}

    def state(self):
        """/api/state 의 msgs · drafts."""
        on = self.on()
        with self._lk:
            new = {s: sum(1 for m in self._items.values() if m["src"] == s and m["new"]) for s in on}
            drafts = [{k: d.get(k) for k in DRAFT_PUB if k in d} for d in self._drafts]
            v = hashlib.sha1(json.dumps([on, self._v, [d["id"] for d in self._drafts]]).encode()).hexdigest()[:8]
        return {"on": on, "new": new, "v": v}, drafts

    # ---- 넘기기 ----

    @staticmethod
    def _ids(ids):
        if not isinstance(ids, list) or not 0 < len(ids) <= IDS_N or not all(ok_id(i) for i in ids):
            raise ValueError("ids")
        return list(dict.fromkeys(ids))

    def _files(self, m):
        """첨부를 inbox_files\\<id>\\ 에 받음 → 줄들."""
        if not m["files"]:
            return []
        ln = self.links.get(m["src"])
        d = self._path("inbox_files") / m["id"].replace(".", "_")
        try:
            got = ln.fetch(m["ref"], m, d) if ln is not None else None
        except Exception as e:
            log.warning("첨부 받기 실패 %s (%s)", m["src"], type(e).__name__)
            got = None
        if not got:
            return ["(첨부 못 받음: %s)" % ", ".join(f["name"] for f in m["files"])]
        return ["(첨부: %s)" % Path(p).resolve() for p in got]

    def _block(self, m):
        if m["src"] == "tg":
            head = "[받은 텔레 · %s · %s · %s · id %s]" % (m["chat"] or "?", m["from"] or "?", _at(m["at"]), m["id"])
        else:
            head = "[받은 메일 · %s · %s · %s · id %s]" % (m["from"] or "?", m.get("subject") or "(제목 없음)", _at(m["at"]), m["id"])
        return "\n".join([head, m["text"]] + self._files(m))

    def hand(self, ids, sid, text="", cid=None):
        """고른 받은 말들을 세션 sid 에 넘김 → (코드, {ok, how, mid, error})."""
        ids = self._ids(ids)
        say = str(text or "").strip()[:SAY_N]
        with self._lk:
            ms = [json.loads(json.dumps(self._items[i])) for i in ids if i in self._items]
        if len(ms) != len(ids):
            return 404, {"ok": False, "how": "error", "mid": None, "error": "없는 말이 있어요"}
        blocks = [self._block(m) for m in ms]
        body = "\n\n".join(blocks) + "\n" + REPLY_HINT
        if len(body) > HAND_N:                          # 길면 전문은 파일로 (세션엔 머리 줄 · 경로만)
            p = self._path("inbox_files") / ("hand_%s.txt" % datetime.datetime.now().strftime("%y%m%d_%H%M%S_%f"))
            write_atomic(p, "\n\n".join(blocks))
            heads = "\n".join(b.split("\n", 1)[0] for b in blocks)[:HAND_N // 2]
            body = "%s\n(받은 말 %d 개 · 길어서 전문은 파일: %s)\n%s" % (heads, len(ms), p.resolve(), REPLY_HINT)
        msg = (say + "\n\n" + body) if say else body
        code, res = self.brain.send(sid, msg, cid=cid)
        if res.get("ok"):
            with self._lk:
                for i in ids:
                    if i in self._items:
                        self._items[i]["sid"], self._items[i]["new"] = sid, False
                self._v += 1
            log.info("받은 말 %d 개 넘김 → %s", len(ids), res.get("how"))
        return code, res

    # ---- 답장 ----

    def draft(self, src, msg_id, text, sid=""):
        """클로드 MCP 도구 reply_draft → (오류 글 또는 None, 결과 글). sid = 부른 세션 (없으면 그 말을 넘긴 세션)."""
        text = str(text or "").strip()
        if src not in SRCS or not ok_id(msg_id) or not msg_id.startswith(src + "."):
            return "src · id 가 이상해요 (받은 말의 id 그대로)", None
        if not text:
            return "보낼 글이 비었어요", None
        if len(text) > DRAFT_N:
            return "답장은 %d 자까지예요" % DRAFT_N, None
        m = self.get(msg_id)
        if not m:
            return "없는 받은 말이에요 (PC 는 최근 %d 개만 들고 있어요)" % KEEP_N, None
        if src not in self.on():
            return "%s 연결이 꺼져 있어요" % NAME[src], None
        sid = sid or m.get("sid") or ""
        with self._lk:
            self._n += 1
            d = {"id": "d%s%d" % (self._tag, self._n), "src": src, "msg_id": msg_id, "text": clean_text(text),
                 "sid": sid, "at": float(self.clock()),
                 "to_label": m["chat"] if src == "tg" else m["from"]}
            if src == "mail":
                s = m.get("subject") or ""
                d["subject"] = s if s.lower().startswith("re:") else "Re: " + s
            self._drafts.append(d)
            del self._drafts[:-DRAFT_KEEP]
            self._save_drafts()
            self._v += 1
        log.info("답장 준비 %s %s", src, d["id"])
        return None, WAIT

    def drop_draft(self, did):
        with self._lk:
            n = len(self._drafts)
            self._drafts = [d for d in self._drafts if d["id"] != did]
            if len(self._drafts) == n:
                return 404, {"ok": False, "error": "없는 답장이에요"}
            self._save_drafts()
            self._v += 1
        return 200, {"ok": True, "error": None}

    def send_draft(self, did, cid=None):
        """기기에서 보내기 → (코드, {ok, error}). 같은 cid 두 번 = 한 번만 (첫 결과 + dup)."""
        now = self.clock()
        with self._lk:
            for k in [k for k, v in self._cid.items() if now - v[0] > CID_S]:
                del self._cid[k]
            if cid is not None and cid in self._cid:
                return 200, dict(self._cid[cid][1], dup=True)
            d = next((x for x in self._drafts if x["id"] == did), None)
            if d is None:
                return 404, {"ok": False, "error": "없는 답장이에요"}
            if did in self._sending:
                return 409, {"ok": False, "error": "보내는 중이에요"}
            self._sending.add(did)
        try:
            m = self.get(d["msg_id"])
            ln = self.links.get(d["src"])
            if not m:
                return 404, {"ok": False, "error": "원래 받은 말이 없어요"}
            if ln is None or not ln.on():
                return 409, {"ok": False, "error": "%s 연결이 꺼져 있어요" % NAME[d["src"]]}
            try:
                err = ln.reply(m["ref"], d, m)
            except Exception as e:
                log.warning("답장 보내기 실패 %s (%s)", d["src"], type(e).__name__)
                err = "보내기 실패 (%s)" % type(e).__name__
            if err:
                return 502, {"ok": False, "error": err}
            res = {"ok": True, "error": None}
            with self._lk:
                self._drafts = [x for x in self._drafts if x["id"] != did]
                self._save_drafts()
                self._v += 1
                if cid is not None:
                    self._cid[cid] = (now, dict(res))
            log.info("답장 보냄 %s %s", d["src"], did)
            return 200, res
        finally:
            with self._lk:
                self._sending.discard(did)
