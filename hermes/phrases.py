"""자주 쓰는 말 (1.4.25): 기기 세션 화면 맨 아래 「자주 쓰는 말 ›」 목록.

내가 넣은 말 (config phrases.mine, 웹 · 기기에서 더하고 뺌) 먼저, 그다음 추천 = 클로드 계정마다 최근 세션 기록에서
서로 다른 날 두 번 넘게 보낸 짧은 말 (뇌 작업 폴더 · 임시 · 시험 폴더 세션 · 자동 실행 · 기기 답 · 숫자만 · 한 글자 빼고).
뺀 추천은 phrases.hide 에 남겨 다시 안 나옴. 기록 읽기는 몇 초 걸려서 처음 부를 때 스레드로 → 30 분 묶어 둠.

GET  /api/phrases                     → {"ok", "items": [{"t", "mine"}], "busy"}
POST /api/phrases {"add": 글} | {"del": 글} → 같은 모양 (오류 = {"ok": false, "error"})
"""
import logging
import re
import threading
import time
from pathlib import Path

from .agents import claude_history

log = logging.getLogger("hermes.phrases")

ITEMS_MAX, MINE_MAX, HIDE_MAX = 12, 20, 200
TEXT_N, AUTO_MIN_N, AUTO_MAX_N = 80, 2, 40      # 넣는 말 최대 글자 · 추천 말 글자 범위
AUTO_HITS = 2                                   # 서로 다른 날 몇 번 넘게 보낸 말만 추천 (같은 날 다시 보냄 · 포크로 복사된 기록은 한 번)
SKIP_DIR = ("-temp-", "sandbox")                 # 시험 · 임시 폴더에서 연 세션 (폴더 이름 안 글자, 작은 글자로)
AUTO_TTL_S = 30 * 60
SCAN_DAYS, SCAN_FILES, SCAN_PROMPTS, SCAN_BYTES = 45, 400, 300, 8 * 1024 * 1024
ENTRY = ("claude-desktop", "cli", "remote-control")   # 사람이 친 말 (sdk-cli = 뇌 · 자동 실행)
SKIP_HEAD = ("↳", "/", "[", "(", "<")
DIGITS = re.compile(r"^[\d\s.,:/-]+$")


def _norm(t):
    return " ".join(str(t or "").split())


def mine_counts(claude_dirs, skip_cwds=(), now=None):
    """계정 폴더들의 최근 세션에서 내가 보낸 짧은 말 → {말: 그 말을 보낸 날 수}."""
    now = time.time() if now is None else now
    skip = {claude_history._key(c) for c in skip_cwds if c}
    files = []
    for d in claude_dirs:
        for f in (Path(d) / "projects").glob("*/*.jsonl"):
            if f.parent.name in skip or any(w in f.parent.name.lower() for w in SKIP_DIR):
                continue
            try:
                m = f.stat().st_mtime
            except OSError:
                continue
            if m > now - SCAN_DAYS * 86400:
                files.append((m, f))
    files.sort(key=lambda x: x[0], reverse=True)
    out = {}
    for _, f in files[:SCAN_FILES]:
        try:
            recs, _n, _pos = claude_history._back(f, SCAN_PROMPTS, SCAN_BYTES)
        except OSError:
            continue
        for r in recs:
            if r.get("entrypoint") not in ENTRY:
                continue
            p = claude_history._prompt(r)
            if not p or "\n" in p.strip() or p.startswith(SKIP_HEAD):
                continue
            p = _norm(p)
            if AUTO_MIN_N <= len(p) <= AUTO_MAX_N and not DIGITS.match(p):
                out.setdefault(p, set()).add(str(r.get("timestamp") or "")[:10])
    return {p: len(days) for p, days in out.items()}


class Phrases:
    """cfg = config.Config · dirs() = [(계정 폴더, 뇌 작업 폴더)] (부를 때마다 지금 계정)."""

    def __init__(self, cfg, dirs, clock=time.time, count=mine_counts):
        self.cfg, self.dirs, self.clock, self.count = cfg, dirs, clock, count
        self._lk = threading.Lock()
        self._auto, self._at, self._busy = [], 0.0, False

    def _store(self):
        d = self.cfg.get("phrases") or {}
        mine = [t for t in d.get("mine") or [] if isinstance(t, str)]
        hide = [t for t in d.get("hide") or [] if isinstance(t, str)]
        return mine, hide

    def _save(self, mine, hide):
        self.cfg.set("phrases", {"mine": mine[:MINE_MAX], "hide": hide[-HIDE_MAX:]})

    def _scan(self):
        try:
            pairs = list(self.dirs())
            c = self.count([p[0] for p in pairs], [p[1] for p in pairs])
            auto = [t for t, n in sorted(c.items(), key=lambda x: (-x[1], x[0])) if n >= AUTO_HITS]
        except Exception:                               # 기록 모양이 바뀌어도 뇌는 계속
            log.exception("자주 쓰는 말 추천을 못 읽었어요")
            auto = []
        with self._lk:
            self._auto, self._at, self._busy = auto[:ITEMS_MAX * 3], self.clock(), False

    def _kick(self):
        with self._lk:
            if self._busy or (self._at and self.clock() - self._at < AUTO_TTL_S):
                return
            self._busy = True
        threading.Thread(target=self._scan, name="hermes-phrases", daemon=True).start()

    def get(self):
        self._kick()
        mine, hide = self._store()
        with self._lk:
            auto, busy = list(self._auto), self._busy
        seen, items = set(), []
        for t in mine:
            if t not in seen:
                seen.add(t); items.append({"t": t, "mine": True})
        for t in auto:
            if len(items) >= ITEMS_MAX:
                break
            if t not in seen and t not in hide:
                seen.add(t); items.append({"t": t, "mine": False})
        return {"ok": True, "items": items[:max(ITEMS_MAX, len(mine))], "busy": busy}

    def edit(self, d):
        """{"add": 글} = 내 말 맨 앞에 (숨김에서도 뺌) · {"del": 글} = 내 말이면 지우고 추천이면 숨김. 오류 = 글."""
        add, drop = d.get("add"), d.get("del")
        t = _norm(add if add is not None else drop)
        if not t or len(t) > TEXT_N or (add is None and drop is None):
            return "말은 1 ~ %d 자예요" % TEXT_N
        mine, hide = self._store()
        if add is not None:
            if t not in mine and len(mine) >= MINE_MAX:
                return "내 말은 %d 개까지예요" % MINE_MAX
            mine = [t] + [x for x in mine if x != t]
            hide = [x for x in hide if x != t]
        elif t in mine:
            mine = [x for x in mine if x != t]
        elif t not in hide:
            hide.append(t)
        self._save(mine, hide)
        return None
