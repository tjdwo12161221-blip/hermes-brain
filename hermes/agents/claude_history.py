"""PC 클로드 대화 기록 읽기 (읽기만). 3 차: PC 에서 연 세션 (데스크톱 앱 · 터미널) 을 골라 기기에 보이기.

기록 = <claude_dir>/projects/<폴더키>/<sid>.jsonl, 한 줄 = JSON 하나. 하위 폴더 (<sid>/subagents/…) 는 안 봄.
보는 줄:
  user        사람 말 (글 · 글 묶음) / 도구 결과 (tool_result = 차례 중)
  assistant   답 글 (text) · 도구 부름 (tool_use = 차례 중) · stop_reason end_turn = 차례 끝
  system      stop_hook_summary · turn_duration = 차례 끝
  custom-title (사용자가 붙인 이름) · summary (옛 판 제목) · agent-name · last-prompt (마지막 말 사본)
건너뜀: isSidechain (하위 에이전트) · isMeta · isCompactSummary (압축 요약) · 명령 · 알림 · 훅이 이어 쓰게 한 말.
폴더 (cwd) = 폴더키가 기록 폴더 이름과 맞는 cwd (세션 중 cd 한 하위 폴더면 --resume 이 못 찾음), 없으면 첫 cwd.
파일이 수백 MB 일 수 있음 → 끝에서 거꾸로 조각씩 읽고, 큰 줄은 사람 말일 수 있는 user 줄만 풂 (캡처 든 도구 결과 건너뜀).
"""
import json
import os
import re
import threading
import time
from datetime import datetime
from pathlib import Path

from ..config import clean_text
from .errs import ko
from .runner import next_opts, one_line

ID_RE = re.compile(r"^[A-Za-z0-9-]{1,80}$")
TITLE_N, TEXT_N, ASK_N = 60, 8000, 400   # 긴 답도 끝까지 (목록 아래쪽 줄은 sessions 가 다시 줄임)
WORKING_S = 600             # 차례가 안 끝났어도 이만큼 조용하면 끝난 것으로 봄 (창을 닫음 등)
CHUNK = 1_000_000
HEAD_BYTES = 256_000        # 앞에서 읽을 양 (제목 · 첫 말 · 폴더)
INFO_BYTES = 4_000_000      # 목록 줄 하나에 끝에서 읽을 최대
FEED_MAX = 200                # 세션 화면이 한 번에 받는 차례 수 최대 (웹 「이전 대화 더 보기」)
FEED_BYTES = 40_000_000     # 세션 화면에 끝에서 읽을 최대 (처음 화면)
FEED_TURN_BYTES = 10_000_000  # 차례를 하나 더 달라면 (위로 더 올리면) 이만큼 더 거슬러 읽음 · 200 차례 = 2 GB
BIG_LINE = 200_000
USER_HEAD = re.compile(rb'"type"\s*:\s*"user"')
SKIP_PROMPT = ("<command-name>", "<command-message>", "<local-command", "<task-notification>", "Caveat:")
NO_TITLE = ("New session", "새 세션")
NOT_SAID = ("↳ 자동 알림", "↳ 다른 세션 소식", "↳ 이전 대화 요약")   # 차례는 시작되지만 사람이 말을 건 것은 아님 (+ 「… 세션이 보낸 말」)
END_SUB = ("stop_hook_summary", "turn_duration")
ASK_TOOL = "AskUserQuestion"
SEND_TOOL = "SendUserFile"      # 1.4.20 데스크톱 앱이 사용자에게 보낸 파일 (그림 · PDF …) = 그 차례 파일 줄
APP_ENTRY = "claude-desktop"   # PC 클로드 데스크톱 앱에서 쓴 줄 (앱 질문 창 = 기기에서 대신 누를 수 있음)

_lk = threading.Lock()
_cache = {}                 # (종류, 경로, n) -> ((크기, 시각), 결과)
_where = {}                 # sid -> 경로


def _norm(p):
    return os.path.normcase(os.path.normpath(str(p)))


def _key(cwd):
    """클로드가 쓰는 폴더키 (글자 · 숫자 말고는 -). 긴 경로는 클로드가 줄여서 안 맞을 수 있음 → 그땐 읽어서 거름."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(cwd))


def _load(raw):
    raw = raw.strip()
    if not raw:
        return None
    if len(raw) > BIG_LINE:
        head = raw[:4000]
        if not USER_HEAD.search(head) or b'"tool_result"' in head or b'"tool_use_id"' in head:
            return None
    try:
        r = json.loads(raw.decode("utf-8", "replace"))
    except ValueError:
        return None
    return r if isinstance(r, dict) else None


def _text(content):
    """content → (글, 도구 결과 있나)."""
    if isinstance(content, str):
        return content, False
    out, res = [], False
    for b in content if isinstance(content, list) else ():
        if isinstance(b, dict):
            if b.get("type") == "tool_result":
                res = True
            elif b.get("type") == "text":
                out.append(str(b.get("text") or ""))
    return "\n".join(out), res


def _msg(r):
    m = r.get("message")
    return m if isinstance(m, dict) else {}


SR_RE = re.compile(r"<system-reminder>.*?(?:</system-reminder>|\Z)", re.S)
TAG_RE = re.compile(r"</?[A-Za-z][\w-]*(?:\s[^<>]*)?>")
SUM_RE = re.compile(r"<summary>(.*?)</summary>", re.S)
ANS_RE = re.compile(r'"[^"\n]*"\s*=\s*"([^"\n]*)"')


def _picked(content, asks):
    """AskUserQuestion 에 온 답 (도구 결과) → 「↳ 고른 답 · A · B」 한 줄. 그 질문의 답이 아니면 ""."""
    for b in content if isinstance(content, list) else ():
        if not (isinstance(b, dict) and b.get("type") == "tool_result" and b.get("tool_use_id") in asks):
            continue
        c = b.get("content")
        t = c if isinstance(c, str) else "\n".join(str(x.get("text") or "") for x in c if isinstance(x, dict)) if isinstance(c, list) else ""
        got = [a.strip() for a in ANS_RE.findall(t) if a.strip()]
        return "↳ 고른 답 · " + (" · ".join(got) if got else _line1(t) or "답함")
    return ""


DEV_RE = re.compile(r"\[Hermes 기기\][^:\n：]*[:：][ \t]*([^\n<]+)")
XS_RE = re.compile(r'<cross-session-message[^>]*?from-name="([^"]*)"[^>]*>(.*?)(?:</cross-session-message>|\Z)', re.S)
HUMAN_N = 70


def _line1(t):
    """태그 · 「…:」 머리 줄을 뺀 첫 내용 줄 (한 줄로)."""
    for ln in TAG_RE.sub(" ", t).split("\n"):
        ln = ln.strip()
        if ln and not ln.endswith((":", "：")):
            return one_line(ln, HUMAN_N)
    return ""


def _human(text, r):
    """사람 말 칸 글 다듬기 (1.4.16): 앱이 끼워 넣은 <system-reminder> 는 빼고, 사람이 안 쓴 말 = 「↳ …」 한 줄.
    기기 답 (Stop 훅) · 작업 알림 · 다른 세션이 보낸 말 · 세션을 연 세션의 지시 · 이어 쓰기 요약. 그 밖은 그대로."""
    raw = text or ""
    t = SR_RE.sub("", raw).strip()
    o = r.get("turnOrigin")
    d = DEV_RE.search(raw)
    if d and (not t or o == "task_notification"):
        return "↳ 기기에서 · " + one_line(d.group(1), HUMAN_N)
    if o == "task_notification" or (not t and "<task-notification>" in raw):
        m = SUM_RE.search(raw)
        return "↳ 자동 알림" + (" · " + one_line(m.group(1), HUMAN_N) if m else "")
    x = XS_RE.search(t)
    if x:
        return "↳ %s 세션이 보낸 말 · %s" % (one_line(x.group(1), 30), _line1(x.group(2)))
    if o == "host_synthetic":
        head = "↳ 다른 세션 소식" if t.startswith("<side-sessions-event>") else "↳ 넘겨받은 지시"
        body = _line1(t)
        return head + (" · " + body if body else "")
    if t.startswith("This session is being continued from a previous conversation"):
        return "↳ 이전 대화 요약 (이어서)"
    if not t and raw.strip():
        return "↳ 자동 알림"
    return t


def _prompt(r):
    """사람이 실제로 한 말이면 그 글, 아니면 None."""
    if r.get("type") != "user" or r.get("isMeta") or r.get("isSidechain") or r.get("isCompactSummary"):
        return None
    text, res = _text(_msg(r).get("content"))
    text = text.strip() if res else _human(text, r)
    if res or not text or text.startswith(SKIP_PROMPT) or text.startswith(("[Request interrupted", "Stop hook feedback")):
        return None
    return text


def _ts(r):
    t = r.get("timestamp")
    if not isinstance(t, str):
        return None
    try:
        return datetime.fromisoformat(t.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _back(path, stop_at, max_bytes):
    """끝에서 거꾸로 사람 말 stop_at 개가 나올 때까지 → (줄 (오래된 것 먼저), 찾은 사람 말 수, 안 읽은 앞 바이트)."""
    got, n, read = [], 0, 0
    with open(path, "rb") as f:
        pos = f.seek(0, 2)
        buf = b""
        while pos > 0 and read < max_bytes and n < stop_at:
            k = min(CHUNK, pos)
            pos -= k
            f.seek(pos)
            buf = f.read(k) + buf
            read += k
            parts = buf.split(b"\n")
            buf = parts[0]                                   # 잘린 앞 줄 = 다음 조각과 이어 붙임
            for raw in reversed(parts[1:]):
                r = _load(raw)
                if r is not None:
                    got.append(r)
                    n += _prompt(r) is not None
        if pos == 0 and buf:
            r = _load(buf)
            if r is not None:
                got.append(r)
                n += _prompt(r) is not None
    got.reverse()
    return got, n, pos


def _add_cwd(cwds, r):
    c = r.get("cwd")
    if isinstance(c, str) and c and c not in cwds:
        cwds.append(c)


def _pick_cwd(cwds, key):
    """기록 폴더 키와 맞는 cwd (세션 중 cd 한 하위 폴더 말고 세션을 연 폴더) → 없으면 None."""
    return next((c for c in cwds if _key(c).lower() == key.lower()), None)


def _head(path):
    """앞부분 → (사용자 제목, 옛 요약 제목, agent-name, 첫 말, 폴더들 (나온 순))."""
    with open(path, "rb") as f:
        data = f.read(HEAD_BYTES)
        whole = len(data) < HEAD_BYTES
    lines = data.split(b"\n")
    if not whole:
        lines = lines[:-1]                                   # 잘린 끝 줄
    ct = sm = an = first = None
    cwds = []
    for raw in lines:
        r = _load(raw)
        if r is None:
            continue
        t = r.get("type")
        if t == "custom-title":
            ct = r.get("customTitle") or ct
        elif t == "summary":
            sm = sm or r.get("summary")
        elif t == "agent-name":
            an = r.get("agentName") or an
        _add_cwd(cwds, r)
        first = first or _prompt(r)
    return ct, sm, an, first, cwds


class _Think(str):
    """일하는 중간 보고 = 모델이 도구 사이에 쓴 글의 요약 (기록엔 「생각」 칸 글로 남음, 진짜 생각은 빈 칸).
    아직 일하는 마지막 차례에만 남김 → 끝난 차례는 지금처럼 「글」 칸 답만."""


def _sent_files(turn, files, cwd):
    """SendUserFile 의 files (절대 또는 폴더 기준 경로) → 차례의 "files" (전체 경로, 겹침 없이)."""
    got = turn.setdefault("files", [])
    for f in files if isinstance(files, list) else ():
        f = str(f or "").strip() if isinstance(f, str) else ""
        if not f:
            continue
        if not os.path.isabs(f) and isinstance(cwd, str) and cwd:
            f = os.path.normpath(os.path.join(cwd, f))
        if f not in got:
            got.append(f)


def _scan(recs):
    """줄들 (오래된 것 먼저) → 차례 [{"me", "items": [글]}] · 차례 중인가 · 제목들 · 폴더들 (나온 순) · 마지막 말 사본."""
    turns, opened, start, said, cwds = [], False, None, None, []
    ct = an = lp = pend = None
    bad = None                                               # 마지막 차례가 오류로 끝났으면 그 까닭 (한도 · 로그인 · API 오류)
    asks = set()                                             # AskUserQuestion 도구 부름 id (답이 오면 「↳ 고른 답」 줄)
    for r in recs:
        t = r.get("type")
        if t == "custom-title":
            ct = r.get("customTitle") or ct
            continue
        if t == "agent-name":
            an = r.get("agentName") or an
            continue
        if t == "last-prompt":
            lp = r.get("lastPrompt") or lp
            continue
        _add_cwd(cwds, r)
        if r.get("isSidechain") or r.get("isCompactSummary") or r.get("isMeta"):
            continue
        m = _msg(r)
        if t == "user":
            text, res = _text(m.get("content"))
            text = text.strip() if res else _human(text, r)
            if pend and any(isinstance(b, dict) and b.get("type") == "tool_result" and b.get("tool_use_id") == pend["tid"]
                            for b in (m.get("content") if isinstance(m.get("content"), list) else ())):
                pend = None                                  # 질문에 답이 옴
            pk = _picked(m.get("content"), asks) if res and asks else ""
            if pk and turns:                                 # 질문에 고른 답 = 내 말 자리 한 줄 (뒤 답은 그 아래로)
                turns.append({"me": pk, "items": []})
                opened = True
            elif res or text.startswith("Stop hook feedback"):  # 도구 결과 · 훅이 이어 쓰게 함 = 같은 차례
                opened = True
            elif text.startswith("[Request interrupted"):
                opened, pend, bad = False, None, None
            elif text and not text.startswith(SKIP_PROMPT):
                turns.append({"me": text, "items": []})
                opened, start = True, _ts(r)
                if not (text.startswith(NOT_SAID) or (text.startswith("↳ ") and " 세션이 보낸 말" in text)):
                    said = start
            if opened:
                bad = None                                   # 그 뒤 다시 일함
        elif t == "assistant":
            if not turns:
                turns.append({"me": "", "items": []})           # 앞 말이 읽은 범위 밖
            if r.get("isApiErrorMessage"):
                bad = ko(_text(m.get("content"))[0].strip()) or "오류로 멈췄어요"
                turns[-1]["items"].append("[오류] " + bad)
                opened = False
                continue
            bad = None
            for b in m.get("content") if isinstance(m.get("content"), list) else ():
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "text" and str(b.get("text") or "").strip():
                    turns[-1]["items"].append(str(b["text"]))
                elif b.get("type") == "thinking" and str(b.get("thinking") or "").strip():
                    turns[-1]["items"].append(_Think(str(b["thinking"]).strip()))
                elif b.get("type") == "tool_use":
                    opened = True
                    if b.get("name") == ASK_TOOL and b.get("id"):
                        asks.add(str(b["id"]))
                    if b.get("name") == SEND_TOOL and isinstance(b.get("input"), dict):
                        _sent_files(turns[-1], b["input"].get("files"), r.get("cwd"))
                    if b.get("name") == ASK_TOOL and r.get("entrypoint") == APP_ENTRY and b.get("id"):
                        q = (b.get("input") or {}).get("questions") if isinstance(b.get("input"), dict) else None
                        pend = {"tid": str(b["id"]), "questions": q} if isinstance(q, list) and q else None
            if m.get("stop_reason") in ("end_turn", "stop_sequence"):
                opened = False
            elif m.get("stop_reason") == "tool_use":
                opened = True
        elif t == "system" and r.get("subtype") in END_SUB:
            opened, pend = False, None
    for i, tn in enumerate(turns):
        if not (opened and i == len(turns) - 1):
            tn["items"] = [x for x in tn["items"] if not isinstance(x, _Think)]
    return {"turns": turns, "open": opened, "start": start, "said": said, "ct": ct, "an": an, "cwds": cwds, "lp": lp, "bad": bad,
            "pend": pend if opened else None}


def _cached(k, st, make):
    sig = (st.st_size, st.st_mtime_ns)
    with _lk:
        hit = _cache.get(k)
    if hit and hit[0] == sig:
        return hit[1]
    v = make()
    with _lk:
        if len(_cache) > 300:
            _cache.pop(next(iter(_cache)), None)
        _cache[k] = (sig, v)
    return v


def _good(t):
    return t if isinstance(t, str) and t.strip() and t.strip() not in NO_TITLE else None


def _info(path):
    recs, _, _ = _back(path, 1, INFO_BYTES)
    sc = _scan(recs)
    key = path.parent.name                                   # projects/<폴더키>/ = claude 가 --resume 때 찾는 곳
    ct, an, cwd = _good(sc["ct"]), _good(sc["an"]), _pick_cwd(sc["cwds"], key)
    first = None
    if not ct or not cwd:
        hct, hsm, han, first, hcwds = _head(path)
        ct, an = ct or _good(hct) or _good(hsm), an or _good(han)
        # 키가 맞는 게 없으면 (긴 경로를 claude 가 줄임 등) 첫 cwd = 세션을 연 폴더
        cwd = cwd or _pick_cwd(hcwds, key) or next(iter(hcwds + sc["cwds"]), None)
    last = sc["turns"][-1] if sc["turns"] else None
    text = last["items"][-1] if last and last["items"] else ""
    ask = (last["me"] if last else "") or sc["lp"] or ""
    title = ct or an or first or (sc["turns"][0]["me"] if sc["turns"] else "") or ""
    out = clean_text({"title": one_line(title, TITLE_N), "cwd": cwd or "", "open": sc["open"],
                      "start": sc["start"], "said": sc["said"], "text": text[:TEXT_N], "ask": str(ask)[:ASK_N],
                      "bad": sc["bad"] or "", "next": next_opts(text)})
    out["pend"] = sc["pend"]                                 # 원문 그대로 (앱 화면 글과 맞춰 누름)
    return out


def info(path, now=None):
    """기록 하나 → {"id", "title", "cwd", "mtime", "state", "text" (마지막 답), "ask" (마지막 말), "start"}.
    state = "working" (끝나지 않은 차례 + 최근 바뀜) / "stalled" (오류로 끝남, 까닭 = bad) / "done". start = 일하는 중이면 차례 시작 시각.
    said = 사람이 마지막으로 말을 건 시각 (끝에서 읽은 범위 안, 모르면 None)."""
    path = Path(path)
    st = path.stat()
    d = _cached(("i", str(path)), st, lambda: _info(path))
    working = d["open"] and (now or time.time()) - st.st_mtime < WORKING_S
    return {"id": path.stem, "title": d["title"], "cwd": d["cwd"], "mtime": st.st_mtime,
            "state": "working" if working else "stalled" if d["bad"] else "done", "bad": d["bad"], "text": d["text"], "ask": d["ask"], "next": d.get("next") or [],
            "start": d["start"] if working else None, "said": d["said"], "pend": d.get("pend")}


_autorun = {}                                                # 경로 → 사람 없이 돌린 세션인가 (한 번 정해지면 안 바뀜)


def auto_run(path):
    """사람이 연 세션이 아니라 프로그램이 돌린 기록 (claude -p · SDK) 인가: 첫머리 entrypoint 가 sdk-…"""
    k = str(path)
    if k in _autorun:
        return _autorun[k]
    try:
        with open(path, "rb") as f:
            data = f.read(HEAD_BYTES)
    except OSError:
        return False
    for raw in data.split(b"\n"):
        r = _load(raw) if b'"entrypoint"' in raw else None
        if r is not None and r.get("entrypoint"):
            if len(_autorun) > 2000:
                _autorun.clear()
            _autorun[k] = str(r["entrypoint"]).startswith("sdk")
            return _autorun[k]
    return False


def used(claude_dir, since):
    """since (시각) 뒤에 바뀐 기록 경로들, 새것 먼저."""
    got = []
    for f in (Path(claude_dir) / "projects").glob("*/*.jsonl"):
        try:
            m = f.stat().st_mtime
        except OSError:
            continue
        if m >= since and ID_RE.match(f.stem):
            got.append((m, f))
    return [f for _, f in sorted(got, key=lambda x: x[0], reverse=True)]


def recent(claude_dir, limit=40, skip_cwds=(), skip_ids=()):
    """새것 먼저 [{"id", "title", "cwd", "mtime", "state"}]. skip_cwds 폴더에서 연 세션 · skip_ids · 말이 없는 기록은 뺌."""
    skip = {_norm(c) for c in skip_cwds if c}
    skip_ids = set(skip_ids)
    skip_keys = {_key(c) for c in skip_cwds if c}
    files = []
    for f in (Path(claude_dir) / "projects").glob("*/*.jsonl"):
        if f.parent.name in skip_keys or f.stem in skip_ids:
            continue
        try:
            files.append((f.stat().st_mtime, f))
        except OSError:
            continue
    files.sort(key=lambda x: x[0], reverse=True)
    out, now = [], time.time()
    for _, f in files:
        if len(out) >= limit:
            break
        try:
            d = info(f, now)
        except OSError:
            continue
        if not d["title"] or (d["cwd"] and _norm(d["cwd"]) in skip):
            continue
        out.append({k: d[k] for k in ("id", "title", "cwd", "mtime", "state")})
    return out


def find(claude_dir, sid):
    """sid 의 기록 경로 (여럿이면 새것) 또는 None."""
    sid = str(sid or "")
    if not ID_RE.match(sid):
        return None
    p = _where.get(sid)
    if p is not None and p.is_file() and Path(claude_dir) in p.parents:
        return p
    got = []
    for f in (Path(claude_dir) / "projects").glob("*/%s.jsonl" % sid):
        try:
            got.append((f.stat().st_mtime, f))
        except OSError:
            continue
    if not got:
        _where.pop(sid, None)
        return None
    p = max(got)[1]
    _where[sid] = p
    return p


def _chain(recs):
    """앱에서 말을 되돌려 고쳐 보내면 기록엔 옛 가지도 남음 (새 말은 뒤에 이어 붙고, 옛 말과 parentUuid 가 같음).
    → 부모가 같은 사람 말이 (사이에 압축 없이) 다시 나오면 앞의 말부터 새 말 바로 앞까지 (uuid 있는 줄) 뺌. 부모 줄이 기록에 없는 일이 잦아
    끝에서 거슬러 따라가지는 않음. uuid 없는 줄 (제목 등) · 하위 에이전트 줄은 그대로."""
    seen, cuts, gen = {}, [], 0
    for i, r in enumerate(recs):
        if r.get("subtype") == "compact_boundary":
            gen += 1                                     # 압축을 사이에 둔 같은 부모 = 되돌림 아님 (압축 무렵 옛 줄에 붙는 일이 있음)
            continue
        p = r.get("parentUuid")
        if p is None or r.get("isSidechain") or _prompt(r) is None:
            continue
        if p in seen and seen[p][1] == gen:
            cuts.append((seen[p][0], i))
        seen[p] = (i, gen)
    if not cuts:
        return recs
    drop = set()
    for a, b in cuts:
        drop.update(range(a, b))
    return [r for i, r in enumerate(recs) if i not in drop or not r.get("uuid") or r.get("isSidechain")]


def _feed(path, n):
    recs, found, pos = _back(path, n + 1, FEED_BYTES + n * FEED_TURN_BYTES)
    sc = _scan(_chain(recs))
    turns = sc["turns"][-n:]
    feed = []
    for i, t in enumerate(reversed(turns)):                  # 최근 차례가 맨 앞
        done = i > 0 or not sc["open"]
        k = len(t["items"])
        e = {"me": t["me"], "me_imgs": [], "items": [{"t": x, "final": done and j == k - 1} for j, x in enumerate(t["items"])]}
        if t.get("files"):                                   # 1.4.20 앱이 보낸 파일 (있을 때만 · 옛 모양 그대로)
            e["files"] = t["files"]
        feed.append(e)
    return clean_text({"id": path.stem, "feed": feed, "more": found > n or pos > 0})


def feed(path, n=1):
    """기기 세션 화면 (runner.detail 과 같은 모양) {"id", "feed": [{"me", "me_imgs", "items": [{"t", "final"}]}], "more"}.
    n = 뒤에서부터 차례 수. 사람 말 · 답 글만."""
    n = max(1, min(int(n or 1), FEED_MAX))
    path = Path(path)
    return _cached(("f", str(path), n), path.stat(), lambda: _feed(path, n))


SAID_N, SAID_SLACK = 60, 5          # 말 앞 60 자로 찾음 · 시각 여유 (초)


def _flat(t):
    return " ".join(str(t or "").split())


def _users(path):
    """끝쪽 사람 · 훅 말 줄들 [(시각, 한 줄로 편 원문)] (system-reminder 안 글 포함 = 훅이 넣은 말)."""
    recs, _, _ = _back(path, 8, INFO_BYTES)
    out = []
    for r in recs:
        if r.get("type") != "user" or r.get("isSidechain"):
            continue
        text, res = _text(_msg(r).get("content"))
        if text and not res:
            out.append((_ts(r), _flat(text)))
    return out


def said(path, items):
    """수신 확인 (1.5.0): [(mid, 보낸 말, 보낸 시각)] 중 그 시각 뒤 기록에 나타난 mid 들."""
    path = Path(path)
    us = _cached(("u", str(path)), path.stat(), lambda: _users(path))
    got = set()
    for mid, text, at in items:
        key = _flat(text)[:SAID_N]
        if key and any(ts is not None and ts >= at - SAID_SLACK and key in t for ts, t in us):
            got.add(mid)
    return got
