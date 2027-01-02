"""가상 기기 앱 (1.3): 말하기 · 사진 · 회의 녹음 · 녹음 카드 · 게임 세이브. 웹앱 (webapp.py) 이 검사 뒤 부름.

POST /api/voice                    PCM16 16 kHz 모노 (90 초까지) → {"text"} 또는 {"error"} (stt.py)
POST /api/photo?sid=&note=         JPEG → photos/YYMMDD_HHMMSS(_n).jpg + 그 세션에 tell (/api/tell 과 같은 길) → {"ok", "how", "error", "id"}
                                   sid 없음 (1.6.0) = 저장만 → {"ok", "id" (= 파일 이름 줄기)}, 나중에 /api/gal/hand 로 여러 장
                                   note (찍은 때 · 메모) 는 옆 같은 이름 .txt. 디스크에 다 쓴 뒤 대답 (1.6.22, 기기가 이 답을 보고 카드에서 지움)
POST /api/gal/hand {ids, sid, text?, cid?}   사진 여러 장 → 세션에 「[사진 N 장]」 + 경로들 (+ 한마디) (1.6.0)
POST /api/recs/hand {ids, sid, text?, cid?}  녹음 여러 개 → 세션에 「[녹음 · 시각 · 길이] 경로」 (+ 한마디) (1.6.0)
POST /api/meet/start · chunk?id=&seq= · stop {"id"}   ·   GET /api/meet/live?id=&n= (1.4.23 실시간 자막)
     자막 = 조각이 붙을 때 새 소리가 LIVE_MIN_S 넘고 앞 자막이 안 돌면 뒤에서 stt.live (한국어, 다른 말은 번역) →
     메모리 줄 {"n", "t" (녹음 초), "x"}. 밀리면 (LIVE_MAX_S 넘게) 앞을 건너뜀 · 실패 = LIVE_WAIT_S 쉬고 다시 (소리는 안 버림).
     조각 = meet_parts/<id>.pcm 에 이어 붙임 (다시 온 조각 무시 · 빠진 칸은 gaps 로 세기만).
     끝 (또는 10 분 조각 없음) → 뒤 스레드: 1 초 미만 = 버림, 아니면 recordings/회의 녹음_<id>.wav + 카드 (ready).
     1.6.3 안 잃기: 조각에 &t= (녹음 시작 뒤 초) 가 있으면 빠진 곳을 miss [{"at", "s"}] 로 적음 · 마무리된 뒤 늦게 온 조각 =
     그 녹음을 다시 열어 이어 붙임 · 쓰다 만 조각은 적어 둔 크기까지 잘라 냄 · 소리가 STALL_S 안 오면 stalled() (폰 알림).
     1.6.0: 끝난 뒤 받아쓰기 · 요약은 안 함 (뇌는 전달만) → 소리 파일 경로를 세션에 넘기면 받아쓰기는 그 세션이.
GET  /api/rec?id=  · POST /api/rec {"id", "act": send|done|retry, "sid"} (send = /api/recs/hand 한 개, retry = 파일 다시 보기)
     카드 = recordings/<id>.json (옛 판 전문 = recordings/<id>.txt 가 있으면 lines). /api/state 의 recs = 처리 중 · 볼 것 · 실패 · 보낼 대기 (7 일 · 최신 10)
     act "name" + "title" = 이름 바꾸기 (1.6.6)
GET  /api/recs · /api/rec/sound?id=   제어 앱만 (1.6.6): 지금까지의 녹음 전부 (보낸 것 · 치운 것도) · 소리 (Range 조각)
POST /api/callhide {"name", "on"}  통화 상대 숨기기 · 다시 보이기 (1.6.26) → {"ok", "how", "error"}. 설정 hidden_calls = 이름 목록 (HIDE_N 명까지),
     /api/state 에도 hidden_calls. 숨긴 사람 통화는 recs 에서만 빠짐 (카드 · 소리 · /api/recs 는 그대로 → 풀면 돌아옴)
GET  /api/games · /api/games/rom?name= · GET·POST /api/games/file?name=&slot=&kind=
     롬 = games/*.gba, 세이브 칸 = games/saves/<롬 이름>/<n>.sav|.state (잠금 하나 · .bak 하나 · .tmp 바꿔치기)
route() 는 (코드, JSON 값 또는 바이트) 를 돌려줌. 이진 본문은 read(종류, 상한) 로 받음 (상한 · 종류 검사는 웹앱).
받아 적은 글 · 사진 · 키는 로그에 안 남김.
"""
import datetime
import hashlib
import json
import logging
import os
import re
import shutil
import threading
import time
import urllib.parse
import wave
from pathlib import Path

from . import config, gate, outbox, recwatch, stt
from .config import write_atomic

log = logging.getLogger("hermes.apps")
GET_PATHS = frozenset(("/api/rec", "/api/games", "/api/games/rom", "/api/games/file", "/api/meet/live"))
POST_PATHS = frozenset(("/api/voice", "/api/photo", "/api/meet/start", "/api/meet/chunk", "/api/meet/stop",
                        "/api/rec", "/api/rec/file", "/api/games/file", "/api/recs/hand", "/api/gal/hand", "/api/callhide"))
SOUND = "/api/rec/sound"               # 1.6.6 제어 앱만 (기기 문엔 없음): 소리 듣기 (<audio> 라 머리말 없이 옴 · 조각으로)
WEB_GET = frozenset(("/api/recs", SOUND))
PATHS = GET_PATHS | POST_PATHS | WEB_GET
PCM = "application/octet-stream"
JPEG = "image/jpeg"
VOICE_MAX = 16000 * 2 * 90          # 90 초
PHOTO_MAX = 8_000_000
CHUNK_MAX = 2_000_000
FILE_MAX = 1_000_000_000               # 폰 녹음 파일 하나
FILE_PART = 4_000_000                  # 그 조각
FILE_EXT = frozenset(("m4a", "mp3", "wav", "aac", "ogg", "opus", "oga", "webm", "flac", "amr", "3gp", "3ga", "caf", "qta", "mp4", "mov", "wma"))
FILE_KEEP_S = 7 * 86400                # 올리다 만 파일은 이만큼 두었다 버림 (다시 고르면 이어서)
FILE_KEY = re.compile(r"^[0-9a-f]{16,64}$")
SAVE_MAX = {"sav": 2_000_000, "state": 8_000_000}
NOTE_N = 500
MEET_ID = re.compile(r"^[0-9]{6}_[0-9]{6}$")
SLOT = re.compile(r"^[0-9]{1,2}$")
MEET_MIN = 16000 * 2                # 1 초 미만 녹음은 버림
MEET_IDLE_S = 600                   # 조각이 10 분 안 오면 거기까지로 마무리
EMPTY_S = 86400                     # 소리가 한 번도 안 온 녹음은 하루 기다림 (폰에 쌓여 있을 수 있음)
WATCH_S = 30
MISS_S = 3                          # 시계와 소리 길이가 이보다 벌어지면 빠진 곳
STALL_S = 15                        # 소리가 이만큼 안 오면 폰 알림
LIVE_MIN_S = 6                      # 자막: 새 소리가 이만큼 쌓이면 받아 적기 (제미나이 1 분 10 번 안쪽)
LIVE_MAX_S = 30                     # 이보다 밀리면 앞을 건너뛰고
LIVE_BACK_S = 12                    #   끝에서 이만큼만
LIVE_WAIT_S = 30                    # 실패 (한도 · 끊김) 뒤 쉬는 시간
LIVE_KEEP, LIVE_SEND = 200, 30      # 들고 있는 줄 · 한 번에 주는 줄
REC_KEYS = ("id", "kind", "who", "at", "dur", "status", "step", "title", "gist", "todos", "decisions", "session",
            "sent_to", "err")
REC_SHOW = ("working", "ready", "failed", "queued")
REC_DAYS, REC_N, LINES_N = 7, 10, 3000
CALL_N = 5                             # 그 10 개 중 통화는 이만큼까지 (통화가 많아도 회의 녹음이 안 밀리게)
HIDE_N = 64                            # 숨긴 통화 상대 수 (기기 화면이 드는 만큼)
ALL_N, TITLE_N = 2000, 60              # 제어 앱 녹음 목록 수 · 이름 글자 수
SOUND_PART = 2_000_000                 # 듣기 한 번에 주는 크기 (브라우저가 이어서 또 물음)
SOUND_TYPE = {"m4a": "audio/mp4", "mp4": "audio/mp4", "mov": "audio/mp4", "qta": "audio/mp4", "mp3": "audio/mpeg",
              "wav": "audio/wav", "aac": "audio/aac", "ogg": "audio/ogg", "oga": "audio/ogg", "opus": "audio/ogg",
              "webm": "audio/webm", "flac": "audio/flac", "3gp": "audio/3gpp", "3ga": "audio/3gpp", "amr": "audio/amr",
              "caf": "audio/x-caf", "wma": "audio/x-ms-wma"}
RANGE = re.compile(r"^bytes=([0-9]{1,15})-([0-9]{0,15})$")
NO_GAME = "없는 게임 · 칸"
PHOTO_ID = re.compile(r"^[0-9]{6}_[0-9]{6}(_[0-9]{1,3})?$")
HAND_N, SAY_N = 20, 2000                # 한 번에 넘기는 수 · 한마디 글자 수


class BodyError(Exception):
    """이진 본문을 못 받음 (크기 · 종류) → 웹앱이 code 로 JSON 오류."""

    def __init__(self, code, msg):
        super().__init__(msg)
        self.code = code


def _daemon(f):
    threading.Thread(target=f, name="hermes-apps", daemon=True).start()


def query(qs):
    """쿼리 → {이름: 값} (값이 하나인 것만, 칸 8 개까지). 길이는 쓰는 쪽이 봄 (사진 메모는 200 자 넘을 수 있어서)."""
    q = urllib.parse.parse_qs(qs, keep_blank_values=True, max_num_fields=8)
    return {k: v[0] for k, v in q.items() if len(v) == 1}


def _title(s):
    """녹음 이름: 한 줄 · TITLE_N 글자 (세션에 보내는 줄에 들어가서 줄바꿈 · 못 쓰는 글자는 뺌)."""
    return " ".join("".join(c if c.isprintable() else " " for c in s).split())[:TITLE_N].strip()


def _replace(tmp, p):
    """tmp → p 바꿔치기. 윈도우는 누가 읽는 중이면 막혀서 1 초까지 다시."""
    for i in range(20):
        try:
            os.replace(tmp, p)
            return
        except PermissionError:
            if i == 19:
                raise
            time.sleep(0.05)


class Apps:
    def __init__(self, brain, cfg, data=None, spawn=None, clock=time.time, now=datetime.datetime.now, watch=True,
                 opener=None):
        self.brain, self.cfg = brain, cfg
        self.data = data or config.data_dir            # 자료 폴더 (부를 때마다 읽음, 시험은 바꿔 끼움)
        self.spawn = spawn or _daemon                  # 마무리 · 받아쓰기를 띄우는 법 (시험은 그 자리에서)
        self.clock, self.now = clock, now
        self.watch = watch                             # 거짓 = 10 분 감시 스레드 안 띄움 (시험은 sweep() 을 직접)
        self.opener = opener or getattr(os, "startfile", None)   # 탐색기로 폴더 열기 (윈도우)
        self._mlk = threading.Lock()                   # 회의 조각
        self._clk = threading.Lock()                   # 카드
        self._flk = threading.Lock()                   # 폰 녹음 파일 받기
        self._glk = threading.Lock()                   # 게임 세이브 (15 초 저장 · 메뉴 저장이 같은 .tmp 를 쓰지 않게)
        self._hlk = threading.Lock()                   # 숨긴 통화 상대 (설정을 읽고 고쳐 쓰는 사이)
        self._wlk = threading.Lock()
        self._watching = False
        self._llk = threading.Lock()                   # 자막
        self.phone = recwatch.RecWatch(self, FILE_EXT, FILE_MAX)   # 폰 녹음 저절로 받기 (1.6.7)
        self._live = {}                                # 녹음 id → {"cur" 바이트, "lines", "n", "busy", "err", "until"}

    # ---- 폴더 ----

    def dir(self, name):
        return Path(self.data()) / name

    def boot(self):
        """뇌가 켤 때: 처리 중에 꺼진 카드 = 실패 (다시 받아 적기 가능) · 남은 회의 조각 = 감시 시작."""
        for c in self._cards():
            if c.get("status") == "working":
                self._mark(c["id"], status="failed", step="", err="PC 의 Collo 가 처리 중에 꺼졌어요")
        if any(self.dir("meet_parts").glob("*.json")):
            self._watch()
        if self.watch:
            self.phone.start()

    # ---- 길 나누기 ----

    def route(self, method, path, qs, read, body):
        """read(종류, 상한) = 이진 본문 · body() = JSON 본문 (dict). → (코드, dict 또는 bytes)."""
        q = query(qs)
        if method == "GET":
            if path == "/api/rec":
                return self.rec_get(q)
            if path == "/api/recs":
                return 200, {"recs": self.recs_all()}
            if path == "/api/games":
                return 200, {"games": self.games()}
            if path == "/api/games/rom":
                return self.rom(q)
            if path == "/api/games/file":
                return self.save_get(q)
            if path == "/api/meet/live":
                return self.live_get(q)
            return 404, {}
        if path == "/api/voice":
            return self.voice(read(PCM, VOICE_MAX))
        if path == "/api/photo":
            return self.photo(q, read)
        if path == "/api/meet/start":
            return 200, {"ok": True, "id": self.meet_start()}
        if path == "/api/meet/chunk":
            return self.meet_chunk(q, read)
        if path == "/api/meet/stop":
            return self.meet_stop(body())
        if path == "/api/rec":
            return self.rec_post(body())
        if path == "/api/rec/file":
            return self.file_put(q, read)
        if path == "/api/games/file":
            return self.save_post(q, read)
        if path == "/api/recs/hand":
            return self.recs_hand(body())
        if path == "/api/gal/hand":
            return self.gal_hand(body())
        if path == "/api/callhide":
            return self.callhide(body())
        return 404, {}

    # ---- 말하기 · 사진 ----

    def voice(self, pcm):
        try:
            return 200, {"text": stt.voice(pcm, self.cfg)}
        except stt.SttError as e:
            log.warning("말하기 받아쓰기 실패: %s", e)
            return e.code, {"error": str(e)}

    def _tell(self, sid, text, cid=None):
        """/api/tell 과 같은 길 (물음 · 대기열 규칙 · cid 그대로) → (코드, {"ok", "how", "error"})."""
        d = {"sid": sid, "text": text}
        if cid is not None:
            d["cid"] = cid
        return gate.api_post(self.brain, "/api/tell", d)

    @staticmethod
    def _hand_args(d, pat):
        """넘기기 본문 {ids, sid, text?, cid?} → (ids, sid, 한마디, cid). 모양이 이상하면 ValueError (400)."""
        ids, sid, cid = d.get("ids"), d.get("sid"), d.get("cid")
        if not isinstance(ids, list) or not 0 < len(ids) <= HAND_N or not all(isinstance(i, str) and pat.match(i) for i in ids):
            raise ValueError("ids")
        if not gate.ok_id(sid) or (cid is not None and not outbox.ok_cid(cid)):
            raise ValueError("sid · cid")
        return list(dict.fromkeys(ids)), sid, str(d.get("text") or "").strip()[:SAY_N], cid

    def gal_hand(self, d):
        """사진 여러 장 (photos/ 에 받아 둔 것) → 세션에 「[사진 N 장]」 + 경로들."""
        ids, sid, say, cid = self._hand_args(d, PHOTO_ID)
        ps = [(self.dir("photos") / ("%s.jpg" % i)) for i in ids]
        if not all(p.is_file() for p in ps):
            return 404, {"ok": False, "how": "error", "mid": None, "error": "없는 사진이 있어요"}
        body = "[사진 %d 장] 기기에서 찍은 사진이에요. 먼저 열어 보세요:\n%s" % (len(ps), "\n".join(str(p.resolve()) for p in ps))
        code, obj = self._tell(sid, (say + "\n\n" + body) if say else body, cid)
        log.info("사진 %d 장 넘김 → %s", len(ps), obj.get("how") or code)
        return code, obj

    def photo(self, q, read):
        sid = q.get("sid", "")
        if sid and not gate.ok_id(sid):
            raise ValueError("sid")                    # 본문은 안 읽고 400
        data = read(JPEG, PHOTO_MAX)
        if not data.startswith(b"\xff\xd8"):
            return 400, {"ok": False, "how": "", "error": "사진 형식이 아니에요"}
        note = " ".join(q.get("note", "").split())[:NOTE_N]
        p = self._save_photo(data, "" if sid else note)
        if not sid:                                    # 저장만 (1.6.0): 여러 장 모아 /api/gal/hand
            log.info("사진 받음 %s %d 바이트 (저장만)", p.name, len(data))
            return 200, {"ok": True, "how": "", "error": None, "id": p.stem}
        text = (note + "\n\n[Hermes 사진] %s — 기기에서 찍은 사진, 먼저 열어 보세요" % p) if note \
            else "[Hermes 사진] 기기에서 찍은 사진이에요. 먼저 열어 보세요: %s" % p
        code, obj = self._tell(sid, text)
        log.info("사진 받음 %s %d 바이트 → %s", p.name, len(data), obj.get("how") or code)
        return code, dict(obj, id=p.stem)

    def _save_photo(self, data, note=""):
        d = self.dir("photos")
        d.mkdir(parents=True, exist_ok=True)
        base = self.now().strftime("%y%m%d_%H%M%S")
        for k in range(1000):
            p = d / ("%s%s.jpg" % (base, "_%d" % k if k else ""))
            try:
                f = open(p, "xb")                      # 겹치면 다음 번호 (같은 초에 두 장)
            except FileExistsError:
                continue
            try:
                with f:
                    f.write(data)
                    f.flush()
                    os.fsync(f.fileno())
                if note:
                    with open(p.with_suffix(".txt"), "w", encoding="utf-8") as g:
                        g.write(note)
                        g.flush()
                        os.fsync(g.fileno())
            except OSError:                            # 못 다 씀 (디스크 꽉 참) = 쓰다 만 사진을 안 남김 · 기기엔 오류
                p.unlink(missing_ok=True)
                raise
            return p.resolve()
        raise OSError("사진 이름이 모자라요")

    # ---- 회의 녹음 ----

    def _meta(self, mid):
        try:
            m = json.loads((self.dir("meet_parts") / ("%s.json" % mid)).read_text(encoding="utf-8"))
            return m if isinstance(m, dict) else None
        except (OSError, ValueError):
            return None

    def _new_id(self):
        """안 쓴 녹음 id (지금 시각). 같은 초에 또 = 1 초 뒤 이름. _mlk 안에서 부름."""
        t = self.now()
        while True:
            mid = t.strftime("%y%m%d_%H%M%S")
            if not (self.dir("meet_parts") / ("%s.json" % mid)).exists() and not self._card_path(mid).exists():
                return mid
            t += datetime.timedelta(seconds=1)

    def meet_start(self):
        d = self.dir("meet_parts")
        d.mkdir(parents=True, exist_ok=True)
        with self._mlk:
            mid = self._new_id()
            (d / ("%s.pcm" % mid)).write_bytes(b"")
            write_atomic(d / ("%s.json" % mid), json.dumps({"seq": 0, "at": self.clock(), "gaps": 0, "size": 0, "miss": []}))
        log.info("회의 녹음 시작 %s", mid)
        self._watch()
        return mid

    def meet_chunk(self, q, read):
        mid = q.get("id", "")
        try:
            seq = int(q.get("seq", ""))
        except ValueError:
            raise ValueError("seq")
        try:
            t = float(q["t"]) if "t" in q else None    # 이 조각이 시작된 때 (녹음 시작 뒤 초)
        except ValueError:
            raise ValueError("t")
        if t is not None and not 0 <= t < 10 ** 6:
            raise ValueError("t")
        if not MEET_ID.match(mid) or not 0 <= seq < 10 ** 7:
            raise ValueError("조각 번호")             # 본문은 안 읽고 400
        data = read(PCM, CHUNK_MAX, empty=True)
        d = self.dir("meet_parts")
        with self._mlk:
            m = self._meta(mid)
            if m is None:
                c = self._load(mid)
                if c and isinstance(c.get("seq"), int) and seq < c["seq"]:
                    return 200, {"ok": True, "error": None}        # 마무리에 이미 들어간 조각
                m = self._reopen(mid, c)
            if m is None:
                return 409, {"ok": False, "error": "없는 녹음이에요"}
            if seq < m["seq"]:                         # 다시 온 조각 = 이미 붙임
                return 200, {"ok": True, "error": None}
            m["gaps"] = int(m.get("gaps") or 0) + seq - m["seq"]   # 빠진 칸은 세기만 (무음 채우기 없음)
            p = d / ("%s.pcm" % mid)
            real = p.stat().st_size if p.exists() else 0
            size = min(int(m.get("size", real)), real)  # 쓰다 만 꼬리 (디스크 꽉 참 · 꺼짐) 는 잘라 내고 다시 온 조각을 붙임
            data = data[:len(data) - len(data) % 2]
            miss = m.get("miss") or []
            lost = 0 if t is None else t - size / stt.BPS - sum(x["s"] for x in miss)
            if lost > MISS_S and data:
                miss.append({"at": round(size / stt.BPS, 1), "s": round(lost, 1)})
            with open(p, "r+b" if real else "wb") as f:
                f.truncate(size)
                f.seek(size)
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            m.update(seq=seq + 1, at=self.clock(), size=size + len(data), miss=miss)
            write_atomic(d / ("%s.json" % mid), json.dumps(m))
        self.live_kick(mid)
        return 200, {"ok": True, "error": None}

    def _reopen(self, mid, card):
        """마무리된 녹음에 늦은 조각 (폰에 쌓였던 것) → wav 를 조각 파일로 되돌리고 다시 엶. _mlk 안에서."""
        wav, d = self._wav(mid), self.dir("meet_parts")
        if not card or not isinstance(card.get("seq"), int) or not wav.is_file():
            return None
        d.mkdir(parents=True, exist_ok=True)
        with wave.open(str(wav), "rb") as w, open(d / ("%s.pcm" % mid), "wb") as f:
            while True:
                b = w.readframes(1 << 19)
                if not b:
                    break
                f.write(b)
            size = f.tell()
        m = {"seq": card["seq"], "at": self.clock(), "gaps": 0, "size": size, "miss": card.get("miss") or []}
        write_atomic(d / ("%s.json" % mid), json.dumps(m))
        self._card_path(mid).unlink(missing_ok=True)   # 다시 마무리되면 새 카드 (wav 는 그때까지 그대로 둠)
        log.info("회의 녹음 다시 엶 %s (늦게 온 소리)", mid)
        self._watch()
        return m

    def stalled(self):
        """소리가 STALL_S 넘게 안 오는 열린 녹음 [(id, 멈춘 때)]. 10 분 넘은 것은 뺌."""
        out, now = [], self.clock()
        for f in self.dir("meet_parts").glob("*.json"):
            m = self._meta(f.stem) if MEET_ID.match(f.stem) else None
            if m and STALL_S < now - float(m.get("at") or 0) < MEET_IDLE_S:
                out.append((f.stem, m["at"]))
        return out

    # ---- 실시간 자막 (1.4.23) ----

    def live_kick(self, mid):
        """새 소리가 LIVE_MIN_S 넘고 앞 자막이 안 돌면 뒤에서 받아 적기."""
        try:
            size = (self.dir("meet_parts") / ("%s.pcm" % mid)).stat().st_size
        except OSError:
            return
        with self._llk:
            L = self._live.setdefault(mid, {"cur": 0, "lines": [], "n": 0, "busy": False, "err": "", "until": 0.0})
            if L["busy"] or self.clock() < L["until"] or size - L["cur"] < LIVE_MIN_S * stt.BPS:
                return
            L["busy"] = True
        self.spawn(lambda: self._live_run(mid, L))

    def _live_run(self, mid, L):
        data, cur, err, lines = b"", L["cur"], "", []
        try:
            with self._mlk:                            # 마무리 (파일 지움) 와 안 겹치게 읽는 동안만
                with open(self.dir("meet_parts") / ("%s.pcm" % mid), "rb") as f:
                    size = f.seek(0, 2)
                    size -= size % 2
                    if size - cur > LIVE_MAX_S * stt.BPS:          # 밀림 = 끝 몇 초만
                        cur = size - LIVE_BACK_S * stt.BPS
                    f.seek(cur)
                    data = f.read(size - cur)
            lines = stt.live(data, self.cfg, [x["x"] for x in L["lines"][-2:]])
        except stt.SttError as e:
            err = str(e)
        except OSError:                                # 녹음이 끝나 조각 파일이 없어짐
            data = b""
        except Exception:
            log.exception("자막 실패 %s", mid)
            err = "자막을 못 만들었어요"
        with self._llk:
            L["busy"] = False
            if err:
                L["err"], L["until"] = err, self.clock() + (600 if err == stt.NO_KEY else LIVE_WAIT_S)
                return
            L["err"], L["cur"] = "", cur + len(data)
            for x in lines:
                L["n"] += 1
                L["lines"].append({"n": L["n"], "t": round(cur / stt.BPS, 1), "x": x})
            del L["lines"][:-LIVE_KEEP]
        if data:
            self.live_kick(mid)                        # 그새 더 쌓였으면 이어서

    def live_get(self, q):
        mid = q.get("id", "")
        if not MEET_ID.match(mid):
            raise ValueError("id")
        try:
            n = int(q.get("n") or 0)
        except ValueError:
            raise ValueError("n")
        try:
            size = (self.dir("meet_parts") / ("%s.pcm" % mid)).stat().st_size
        except OSError:
            size = 0
        with self._llk:
            L = self._live.get(mid) or {"cur": 0, "lines": [], "n": 0, "err": ""}
            new = [x for x in L["lines"] if x["n"] > n][-LIVE_SEND:]
            return 200, {"ok": True, "lines": new, "n": L["n"], "err": L["err"],
                         "lag": round(max(0, size - L["cur"]) / stt.BPS, 1) if size else 0}

    def meet_stop(self, d):
        mid = d.get("id")
        if not isinstance(mid, str) or not MEET_ID.match(mid):
            raise ValueError("id")
        self.spawn(lambda: self.meet_finish(mid))      # 마무리는 뒤에서 (wav 쓰기 · 받아쓰기)
        return 200, {"ok": True}

    def meet_finish(self, mid):
        """조각 → recordings/회의 녹음_<id>.wav + 카드 → 받아쓰기. 1 초 미만 = 버림. 이미 마무리됨 = 그대로."""
        d, out = self.dir("meet_parts"), None
        with self._mlk:
            pcm, meta = d / ("%s.pcm" % mid), d / ("%s.json" % mid)
            if not meta.exists():
                return None
            m = self._meta(mid) or {}
            size = pcm.stat().st_size if pcm.exists() else 0
            size = min(size, int(m.get("size", size)))
            size -= size % 2
            if size >= MEET_MIN:
                r = self.dir("recordings")
                r.mkdir(parents=True, exist_ok=True)
                out = r / ("회의 녹음_%s.wav" % mid)
                tmp = out.with_name(out.name + ".tmp")
                with open(pcm, "rb") as src, wave.open(str(tmp), "wb") as w:
                    w.setnchannels(1)
                    w.setsampwidth(2)
                    w.setframerate(stt.RATE)
                    left = size
                    while left:
                        b = src.read(min(left, 1 << 20))
                        if not b:
                            break
                        w.writeframes(b)
                        left -= len(b)
                _replace(tmp, out)
                self._save(self._new_card(mid, size, m))   # 카드 먼저, 조각은 그다음 지움 (사이에 꺼져도 안 잃음)
            pcm.unlink(missing_ok=True)
            meta.unlink(missing_ok=True)
        with self._llk:
            self._live.pop(mid, None)
        log.info("회의 녹음 끝 %s %d 초%s", mid, size // MEET_MIN, "" if out else " (버림)")
        return out

    # ---- 폰 녹음 파일 받기 (1.6.5) ----

    def file_put(self, q, read):
        """다른 앱으로 녹음한 소리 파일을 조각으로 받음 → 녹음 카드. 소리는 안 바꿈 (받은 그대로).
        key = 파일마다 같은 값 (같은 파일을 다시 고르면 이어서), off = 이 조각 자리, size = 전체.
        빈 조각 = 어디까지 왔나 묻기. → {ok, have, id (다 오면)}."""
        key, name = q.get("key", ""), q.get("name", "")
        try:
            off, size, at = int(q.get("off", "")), int(q.get("size", "")), float(q.get("at") or 0)
            dur = float(q.get("dur") or 0)
        except ValueError:
            raise ValueError("숫자")
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if not FILE_KEY.match(key) or not 0 <= off <= size or not 0 <= dur < 10 ** 6 or not 0 <= at < 10 ** 11:
            raise ValueError("파일")
        if ext not in FILE_EXT:
            return 415, {"ok": False, "error": "소리 파일이 아니에요 (m4a · mp3 · wav 등)"}
        if not 0 < size <= FILE_MAX:
            return 413, {"ok": False, "error": "비었거나 너무 커요 (1 GB 까지)"}
        data = read(PCM, FILE_PART, empty=True)
        d = self.dir("rec_in")
        d.mkdir(parents=True, exist_ok=True)
        part, done = d / (key + ".part"), d / (key + ".json")
        with self._flk:
            try:                                       # 다 받은 파일의 마지막 답이 사라져 또 온 것 = 같은 카드
                mid = json.loads(done.read_text(encoding="utf-8"))["id"]
                if self._load(mid):
                    return 200, {"ok": True, "error": None, "have": size, "id": mid}
            except (OSError, ValueError, KeyError, TypeError):
                pass
            have = part.stat().st_size if part.exists() else 0
            if have > size:                            # 있을 수 없는 꼬리 = 처음부터
                part.unlink()
                have = 0
            if off + len(data) > size:
                raise ValueError("조각이 파일보다 큼")
            if data and off == have:
                with open(part, "ab") as f:
                    f.write(data)
                    f.flush()
                    os.fsync(f.fileno())
                have += len(data)
            if have < size:
                return 200, {"ok": True, "error": None, "have": have, "id": ""}
            mid = self.file_card(part, name.rsplit(".", 1)[0], ext, at, dur)
            write_atomic(done, json.dumps({"id": mid}))
        self._file_clean()
        log.info("폰 녹음 받음 %s (%d 바이트)", mid, size)
        return 200, {"ok": True, "error": None, "have": size, "id": mid}

    def file_card(self, part, name, ext, at, dur, kind="폰 녹음", named=False):
        """다 받은 소리 파일 → recordings/ 로 옮기고 카드. named = 파일 이름에 녹음 이름도 (폴더에서 찾기 쉽게)."""
        now = self.now()
        try:
            t = datetime.datetime.fromtimestamp(at) if at else now
        except (OSError, OverflowError, ValueError):
            t = now
        title = _title(name)
        self.dir("recordings").mkdir(parents=True, exist_ok=True)
        with self._mlk:
            mid = self._new_id()
            more = recwatch.BAD.sub(" ", title)[:40].strip(" .") if named else ""
            f = "%s_%s%s.%s" % ("통화 녹음" if kind == "통화" else "폰 녹음", mid, "_" + more if more else "", ext)
            _replace(part, self.dir("recordings") / f)
            self._save({"id": mid, "kind": kind, "who": title if kind == "통화" else "", "at": min(t, now).isoformat(timespec="seconds"),
                        "dur": round(dur), "status": "ready", "step": "", "title": title, "gist": [], "todos": [],
                        "decisions": [], "session": "", "sent_to": "", "err": "", "file": f,
                        "added": now.isoformat(timespec="seconds")})
        return mid

    def _file_clean(self):
        for f in self.dir("rec_in").glob("*"):
            try:
                if self.clock() - f.stat().st_mtime > FILE_KEEP_S:
                    f.unlink()
            except OSError:
                pass

    def _new_card(self, mid, size, m):
        at = datetime.datetime.strptime("20" + mid, "%Y%m%d_%H%M%S")
        return {"id": mid, "kind": "회의", "who": "", "at": at.isoformat(timespec="seconds"),
                "dur": round(size / MEET_MIN), "status": "ready", "step": "", "title": "", "gist": [],
                "todos": [], "decisions": [], "session": "", "sent_to": "", "err": "",
                "seq": int(m.get("seq") or 0), "miss": m.get("miss") or [],
                "added": self.now().isoformat(timespec="seconds")}

    def sweep(self):
        """끝 신호 없이 10 분 조각이 안 온 녹음 = 거기까지로 마무리. → 남은 녹음 수."""
        left = 0
        for f in sorted(self.dir("meet_parts").glob("*.json")):
            m = self._meta(f.stem)
            idle = EMPTY_S if m and m.get("size", MEET_MIN) < MEET_MIN else MEET_IDLE_S
            if MEET_ID.match(f.stem) and (m is None or self.clock() - float(m.get("at") or 0) > idle):
                try:
                    self.meet_finish(f.stem)
                except Exception:
                    log.exception("회의 녹음 마무리 실패 %s", f.stem)
                    left += 1                          # 조각은 그대로 있음 → 감시가 다시 해 봄
            else:
                left += 1
        return left

    def _watch(self):
        """감시 스레드 (하나만): 남은 녹음이 없으면 끝남."""
        if not self.watch:
            return
        with self._wlk:
            if self._watching:
                return
            self._watching = True

        def loop():
            try:
                while True:
                    time.sleep(WATCH_S)
                    if not self.sweep():
                        return
            except Exception:
                log.exception("회의 녹음 감시 오류")
            finally:
                with self._wlk:
                    self._watching = False
        _daemon(loop)

    # ---- 카드 ----

    def _card_path(self, cid):
        return self.dir("recordings") / ("%s.json" % cid)

    def _load(self, cid):
        if not MEET_ID.match(str(cid or "")):
            return None
        try:
            c = json.loads(self._card_path(cid).read_text(encoding="utf-8"))
            return c if isinstance(c, dict) else None
        except (OSError, ValueError):
            return None

    def _save(self, card):
        with self._clk:
            write_atomic(self._card_path(card["id"]), json.dumps(card, ensure_ascii=False, indent=1))

    def _mark(self, cid, **kw):
        with self._clk:
            c = self._load(cid)
            if c is not None:
                c.update(kw)
                write_atomic(self._card_path(cid), json.dumps(c, ensure_ascii=False, indent=1))
            return c

    def _cards(self, since=""):
        """새것 먼저. since = 이 id (시각) 뒤 것만 읽음 (몇 초마다 묻는 길이 몇 천 개를 다 안 읽게)."""
        out = []
        for f in self.dir("recordings").glob("*.json"):
            if f.stem < since:
                continue
            c = self._load(f.stem)
            if c:
                out.append(c)
        return sorted(out, key=lambda c: (str(c.get("added") or c.get("at") or ""), c["id"]), reverse=True)

    @staticmethod
    def _pub(c):
        """밖에 주는 카드 (빠진 곳은 있을 때만)."""
        out = {k: c.get(k) for k in REC_KEYS}
        if c.get("miss"):
            out["miss"] = c["miss"]
        return out

    def _sound(self, c):
        """카드의 소리 파일: 폰에서 받은 것 = 카드에 적힌 이름, 기기 녹음 = 정해진 이름."""
        f = c.get("file")
        if isinstance(f, str) and f.startswith(("폰 녹음_", "통화 녹음_")) and Path(f).name == f:
            return self.dir("recordings") / f
        return self._wav(c["id"])

    def _wav(self, cid):
        return self.dir("recordings") / ("회의 녹음_%s.wav" % cid)

    def process(self, cid):
        """카드 하나 (옛 판 실패 카드 · retry): 소리 파일이 있으면 ready, 없으면 failed. 받아쓰기는 안 함 (1.6.0)."""
        c = self._load(cid)
        if c is None:
            return None
        if self._sound(c).is_file():
            return self._mark(cid, status="ready", step="", err="")
        return self._mark(cid, status="failed", step="", err="녹음 파일이 없어요")

    def hidden_calls(self):
        """숨긴 통화 상대 이름 (숨긴 차례)."""
        v = self.cfg.get("hidden_calls")
        return list(dict.fromkeys(x for x in v if isinstance(x, str) and x))[:HIDE_N] if isinstance(v, list) else []

    def callhide(self, d):
        """통화 상대 숨기기 · 다시 보이기. 이름은 카드의 상대 (who) 와 같은 규칙으로 다듬음. 로그에 이름은 안 남김."""
        name, on = d.get("name"), d.get("on")
        if not isinstance(name, str) or not isinstance(on, bool):
            raise ValueError("본문 모양")
        name = _title(name)
        if not name:
            return 400, {"ok": False, "how": "", "error": "이름이 없어요"}
        with self._hlk:
            cur = self.hidden_calls()
            if on and name not in cur:
                if len(cur) >= HIDE_N:                 # 오래된 사람을 말없이 풀지 않음
                    return 409, {"ok": False, "how": "", "error": "숨긴 사람은 %d명까지예요" % HIDE_N}
                self.cfg.set("hidden_calls", cur + [name])
            elif not on and name in cur:
                self.cfg.set("hidden_calls", [x for x in cur if x != name])
        log.info("통화 상대 %s", "숨김" if on else "다시 보임")
        return 200, {"ok": True, "how": "", "error": None}

    def recs(self, sessions=(), hidden=()):
        """/api/state 의 recs (hidden = 숨긴 통화 상대는 뺌). 보낼 대기 카드는 그 세션이 일을 마쳤으면 (대기 글이 들어감) sent 로."""
        busy = {r.get("id") for r in sessions or () if isinstance(r, dict) and r.get("state") == "working"}
        cut = (self.now() - datetime.timedelta(days=REC_DAYS)).isoformat(timespec="seconds")
        out, calls = [], 0
        for c in self._cards((self.now() - datetime.timedelta(days=REC_DAYS + 2)).strftime("%y%m%d")):
            if c.get("status") == "queued" and c.get("sent_to") not in busy:
                c = self._mark(c["id"], status="sent") or c
            if c.get("kind") == "통화" and c.get("who") in hidden:      # 수를 세기 전에 뺌 → 다른 통화가 그 자리에
                continue
            if c.get("status") in REC_SHOW and str(c.get("added") or c.get("at") or "") >= cut:
                calls += c.get("kind") == "통화"
                if c.get("kind") != "통화" or calls <= CALL_N:
                    out.append(self._pub(c))
        return out[:REC_N]

    def with_recs(self, st):
        """GET /api/state 에 recs · hidden_calls 를 더함. 카드나 숨긴 사람이 있으면 v 도 같이 바뀌게."""
        st = dict(st)
        st["hidden_calls"] = hidden = self.hidden_calls()
        try:
            recs = self.recs(st.get("sessions") or (), hidden)
        except Exception:
            log.exception("녹음 카드 읽기 실패")
            recs = []
        st["recs"] = recs
        if (recs or hidden) and isinstance(st.get("v"), str):
            sig = json.dumps([st["v"], recs] + ([hidden] if hidden else []), ensure_ascii=False, sort_keys=True)
            st["v"] = hashlib.sha1(sig.encode("utf-8")).hexdigest()[:12]
        return st

    def rec_get(self, q):
        c = self._load(q.get("id", ""))
        if c is None:
            return 404, {}
        try:
            lines = (self.dir("recordings") / ("%s.txt" % c["id"])).read_text(encoding="utf-8").splitlines()
        except OSError:
            lines = []
        return 200, {"card": self._pub(c), "lines": lines[:LINES_N]}

    def recs_all(self):
        """제어 앱 녹음 목록: 새것 먼저, 보낸 것 · 치운 것까지. size 0 = 소리 파일이 없음."""
        out = []
        for c in self._cards()[:ALL_N]:
            try:
                n = self._sound(c).stat().st_size
            except OSError:
                n = 0
            out.append(dict(self._pub(c), size=n))
        return out

    def sound(self, q, rng):
        """듣기 조각 → (코드, 바이트, 종류, 덧붙일 머리말). Range 가 없거나 이상하면 처음부터."""
        c = self._load(q.get("id", ""))
        try:
            p = self._sound(c) if c else None
            size = p.stat().st_size if p else 0
        except OSError:
            size = 0
        if not size:
            return 404, b"", "text/plain", ()
        m = RANGE.match((rng or "").strip())
        a = int(m.group(1)) if m else 0
        if a >= size:
            return 416, b"", "text/plain", (("Content-Range", "bytes */%d" % size),)
        b = min(int(m.group(2)) if m and m.group(2) else size - 1, size - 1, a + SOUND_PART - 1)
        with open(p, "rb") as f:
            f.seek(a)
            data = f.read(max(0, b - a + 1))
        kind = SOUND_TYPE.get(p.suffix[1:].lower(), "application/octet-stream")
        head = (("Accept-Ranges", "bytes"),)
        if not m and len(data) == size:
            return 200, data, kind, head
        return 206, data, kind, head + (("Content-Range", "bytes %d-%d/%d" % (a, a + len(data) - 1, size)),)

    def recs_open(self):
        d = self.dir("recordings")
        d.mkdir(parents=True, exist_ok=True)
        if self.opener is None:
            return 409, {"ok": False, "error": "탐색기를 열 수 없어요 (윈도우만)"}
        self.opener(str(d.resolve()))
        return 200, {"ok": True}

    def message(self, c):
        """세션에 보낼 녹음 줄: 「[녹음 · 이름 · 시각 · 길이] 경로」 (받아쓰기는 그 세션이)."""
        at = str(c.get("at") or "")[5:16].replace("T", " ")
        miss = ", ".join("%s 뒤 %d초" % (stt.fmt_ts(x["at"]), round(x["s"])) for x in (c.get("miss") or [])[:10])
        head = ["통화 녹음" if c.get("kind") == "통화" else "폰 녹음" if c.get("file") else "녹음", str(c.get("title") or ""), at, stt.fmt_ts(c["dur"]) if c.get("dur") or not c.get("file") else ""]
        return "[%s%s] %s" % (" · ".join(x for x in head if x), " · 빠진 곳: " + miss if miss else "",
                              self._sound(c).resolve())

    def recs_hand(self, d):
        """녹음 여러 개 → 세션에 경로 줄들 (+ 한마디). 카드 = sent · queued."""
        ids, sid, say, cid = self._hand_args(d, MEET_ID)
        cards = [self._load(i) for i in ids]
        if not all(cards) or not all(self._sound(c).is_file() for c in cards):
            return 404, {"ok": False, "how": "error", "mid": None, "error": "없는 녹음이 있어요"}
        body = "\n".join(self.message(c) for c in cards)
        if len(cards) > 1 or say:
            body += "\n(소리 파일 · 받아쓰기는 이 세션에서)"
        code, obj = self._tell(sid, (say + "\n\n" + body) if say else body, cid)
        if obj.get("ok"):
            for c in cards:
                self._mark(c["id"], status="sent" if obj.get("how") != "queued" else "queued", sent_to=sid)
            log.info("녹음 %d 개 넘김 → %s", len(cards), obj.get("how"))
        return code, obj

    def rec_post(self, d):
        cid, act = d.get("id"), d.get("act")
        c = self._load(cid)
        if c is None:
            return 404, {"ok": False, "error": "없는 녹음이에요", "how": ""}
        if act == "done":
            self._mark(cid, status="done")
        elif act == "name":
            if not isinstance(d.get("title"), str):
                raise ValueError("title")
            self._mark(cid, title=_title(d["title"]))
        elif act == "retry":
            if c.get("status") != "failed":
                return 409, {"ok": False, "error": "실패한 것만 다시 해요", "how": ""}
            self.process(cid)
        elif act == "send":
            sid = d.get("sid")
            if c.get("status") != "ready" or not gate.ok_id(sid):
                return 409, {"ok": False, "error": "아직 보낼 수 없어요", "how": ""}
            code, obj = self._tell(sid, self.message(c))
            if not obj.get("ok"):
                return code, {"ok": False, "error": obj.get("error"), "how": obj.get("how") or ""}
            self._mark(cid, status="sent" if obj.get("how") != "queued" else "queued", sent_to=sid)
            log.info("녹음 보냄 %s → %s", cid, obj.get("how"))
            return 200, {"ok": True, "error": None, "how": obj.get("how")}
        else:
            raise ValueError("act")
        log.info("녹음 %s %s", act, cid)
        return 200, {"ok": True, "error": None, "how": ""}

    # ---- 게임 ----

    def _roms(self):
        d = self.dir("games")
        try:
            return sorted(p.name for p in d.iterdir() if p.name.lower().endswith(".gba") and p.is_file())
        except OSError:
            return []

    def _rom(self, name):
        """롬 이름 → 경로. 폴더에 실제로 있는 이름만 (경로 · 다른 이름은 None)."""
        return self.dir("games") / name if isinstance(name, str) and name in self._roms() else None

    def _save_path(self, q):
        """세이브 칸 파일 (롬 · 칸 1~99 · 종류가 맞을 때만, 아니면 None) → (경로, 종류)."""
        rom, slot, kind = self._rom(q.get("name")), q.get("slot", ""), q.get("kind")
        if rom is None or kind not in SAVE_MAX or not SLOT.match(slot) or not 1 <= int(slot) <= 99:
            return None, kind
        return self.dir("games") / "saves" / rom.name[:-4] / ("%d.%s" % (int(slot), kind)), kind

    def _slots(self, name):
        d, slots = self.dir("games") / "saves" / name[:-4], {}
        try:
            files = list(d.iterdir())
        except OSError:
            return []
        for f in files:
            stem, _, kind = f.name.partition(".")
            if SLOT.match(stem) and kind in SAVE_MAX and 1 <= int(stem) <= 99 and f.is_file():
                n = int(stem)
                e = slots.setdefault(n, {"n": n, "sav": False, "state": False, "at": 0})
                e[kind] = True
                e["at"] = max(e["at"], int(f.stat().st_mtime))
        return [slots[n] for n in sorted(slots)]

    def games(self):
        d = self.dir("games")
        return [{"name": n, "size": (d / n).stat().st_size, "slots": self._slots(n)} for n in self._roms()]

    def games_state(self):
        """웹앱 화면용 롬 폴더 · 롬 수."""
        return {"dir": str(self.dir("games").resolve()), "n": len(self._roms())}

    def games_open(self):
        d = self.dir("games")
        (d / "saves").mkdir(parents=True, exist_ok=True)
        if self.opener is None:
            return 409, {"ok": False, "error": "탐색기를 열 수 없어요 (윈도우만)"}
        self.opener(str(d.resolve()))
        return 200, {"ok": True}

    def rom(self, q):
        p = self._rom(q.get("name"))
        try:
            return (200, p.read_bytes()) if p else (404, {})
        except OSError:
            return 404, {}

    def save_get(self, q):
        p, _ = self._save_path(q)
        try:
            return (200, p.read_bytes()) if p else (404, {})
        except OSError:
            return 404, {}

    def save_post(self, q, read):
        p, kind = self._save_path(q)
        if p is None:
            return 409, {"ok": False, "error": NO_GAME}    # 본문은 안 읽고 연결을 닫음
        data = read(PCM, SAVE_MAX[kind])
        with self._glk:
            p.parent.mkdir(parents=True, exist_ok=True)
            if p.is_file():
                if p.read_bytes() == data:
                    return 200, {"ok": True, "error": None}   # 그대로면 안 씀
                shutil.copy2(p, p.with_name(p.name + ".bak"))  # 바로 앞 것 하나
            tmp = p.with_name(p.name + ".tmp")
            tmp.write_bytes(data)
            _replace(tmp, p)
        log.info("게임 저장 %s %s %s %d", q.get("name", "")[:40], q.get("slot"), kind, len(data))
        return 200, {"ok": True, "error": None}
