"""폰 녹음 저절로 받기 (1.6.7): PC 폴더 하나를 지켜보다 새 소리 파일이 오면 사본을 떠서 녹음 카드로.

폰 → PC 는 이미 있는 것을 씀 (Syncthing · OneDrive · 구글 드라이브 등이 채우는 폴더). 여기는 그 폴더를 읽기만.
사본을 뜨는 까닭 = 폰에서 지우면 동기화가 PC 쪽도 지움 → recordings/ 의 사본은 남음.
설정 rec_watch {"on", "dir"}. 켠 때 있던 파일은 안 가져옴 = rec_watch.json 의 seen (크기-고친 때, 이름을 바꿔도 같은 파일).
꺼져 있던 뇌가 다시 켜지면 그동안 온 파일은 가져옴. 켜고 끄면 처음부터 (켠 뒤 것만).
파일이 두 번 연달아 같은 크기 · 시각이어야 다 온 것으로 봄. 이름 (통화 상대 등) 은 로그에 안 남김.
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
from pathlib import Path

from .config import write_atomic

log = logging.getLogger("hermes.recwatch")
EVERY_S = 20
FILES_MAX = 20000                      # 폴더 안 파일이 이보다 많으면 잘못 고른 것으로 봄
SPARE = 1_000_000_000                  # 디스크에 이만큼은 남김
CALL = re.compile(r"^(통화\s*녹음|통화|call\s*recording)(?=[\s_]|$)[\s_]*", re.I)
STAMP = re.compile(r"[_\s-]*(\d{6}|\d{8})[_\s-](\d{6})$")
BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def parse(rel):
    """폴더 안 자리 → (종류, 이름, 시각 또는 None). 「Call/통화 아무개_261222_140050.m4a」 → (통화, 아무개, 그 시각)."""
    p = Path(rel)
    stem, at = p.stem.strip(), None
    m = STAMP.search(stem)
    if m:
        try:
            at = datetime.datetime.strptime(m.group(1)[-6:] + m.group(2), "%y%m%d%H%M%S")
            stem = stem[:m.start()].strip()
        except ValueError:
            pass
    call = bool(CALL.match(stem)) or any(x.lower() in ("call", "calls", "통화") for x in p.parts[:-1])
    if call:
        stem = CALL.sub("", stem).strip()
    elif at and stem.lower() in ("음성", "voice", "recording"):
        stem = ""                                      # 녹음 앱이 붙인 이름 = 이름 없음 (화면은 날짜로)
    return ("통화" if call else "폰 녹음"), stem, at


def m4a_dur(path):
    """m4a · mp4 길이 (초): moov/mvhd 만 읽음. 못 읽으면 0."""
    try:
        with open(path, "rb") as f:
            end = os.fstat(f.fileno()).st_size
            want, pos = [b"moov", b"mvhd"], 0
            for _ in range(10000):
                if pos + 8 > end:
                    return 0
                f.seek(pos)
                h = f.read(16)
                n, kind, head = int.from_bytes(h[:4], "big"), h[4:8], 8
                if n == 1:
                    n, head = int.from_bytes(h[8:16], "big"), 16
                if n == 0:
                    n = end - pos
                if n < head:
                    return 0
                if kind != want[0]:
                    pos += n
                    continue
                want.pop(0)
                if want:
                    end, pos = min(end, pos + n), pos + head
                    continue
                f.seek(pos + head)
                b = f.read(32)
                wide = b[0] == 1
                scale = int.from_bytes(b[20:24] if wide else b[12:16], "big")
                length = int.from_bytes(b[24:32] if wide else b[16:20], "big")
                return min(length / scale, 10 ** 6 - 1) if scale else 0
    except (OSError, IndexError):
        pass
    return 0


class RecWatch:
    def __init__(self, apps, exts, size_max):
        self.apps, self.exts, self.size_max = apps, exts, size_max
        self._lk = threading.Lock()
        self._wait = {}                                # 지난번에 본 것: 자리 → 크기-고친 때 (같으면 다 온 것)
        self._started = False
        self.big = ""                                  # 너무 커서 못 가져온 마지막 것 (설정을 다시 저장할 때까지 보임)
        self.err, self.last = "", 0.0                  # 화면용: 마지막 문제 · 마지막으로 가져온 때

    # ---- 설정 ----

    def conf(self):
        c = self.apps.cfg.get("rec_watch") or {}
        on, d = c.get("on"), c.get("dir")
        return on is True and isinstance(d, str) and bool(d), d if isinstance(d, str) else ""

    def state(self):
        on, d = self.conf()
        return {"on": on, "dir": d, "err": (self.err or self.big) if on else "", "last": self.last or None,
                "to": str(self.apps.dir("recordings").resolve())}

    def check(self, d):
        """쓸 수 있는 폴더인가 → 문제 글 또는 ""."""
        p = Path(d)
        if d.startswith(("\\\\", "//")) or not p.is_absolute():
            return "이 PC 폴더를 C:\\ 처럼 처음부터 적어 주세요"
        try:
            if not p.is_dir():
                return "그 폴더가 없어요"
            p, data = p.resolve(), Path(self.apps.data()).resolve()
        except OSError:
            return "그 폴더를 못 열어요"
        if p == data or p in data.parents or data in p.parents:
            return "너무 넓은 폴더예요. 녹음만 들어오는 폴더를 골라 주세요"
        return ""

    def set(self, d):
        """제어 앱: {on, dir}. 켜면 지금 있는 파일은 넘기고 그 뒤 것부터."""
        on, path = d.get("on"), d.get("dir", "")
        if not isinstance(on, bool) or not isinstance(path, str) or len(path) > 400:
            raise ValueError("본문 모양")
        path = path.strip().strip('"').strip()
        if on:
            bad = self.check(path)
            if bad:
                return 400, {"ok": False, "error": bad}
        with self._lk:
            if (on, path) != self.conf():
                self._file().unlink(missing_ok=True)
                self._wait, self.err, self.big = {}, "", ""
                self.apps.cfg.set("rec_watch", {"on": on, "dir": path or self.conf()[1]})
                log.info("폰 녹음 저절로 받기 %s", "켬" if on else "끔")
        if on:
            self.scan()
            if self.err:
                return 409, {"ok": False, "error": self.err}
        return 200, {"ok": True}

    # ---- 지켜보기 ----

    def _file(self):
        return self.apps.dir("rec_watch.json")

    def _seen(self, d):
        """이 폴더의 이미 본 파일들. None = 처음 (또는 폴더가 바뀜)."""
        try:
            s = json.loads(self._file().read_text(encoding="utf-8"))
            return set(s["seen"]) if s["dir"] == d else None
        except FileNotFoundError:
            return None
        except (OSError, ValueError, KeyError, TypeError):
            log.warning("본 녹음 기록이 깨짐 → 지금부터 다시")
            return None

    def _keep(self, d, seen):
        write_atomic(self._file(), json.dumps({"dir": d, "seen": sorted(seen)}))

    def _list(self, d):
        """→ {자리: 크기-고친 때}. 동기화가 받는 중인 파일 (. · ~ 로 시작) 은 뺌."""
        out, n = {}, 0

        def fail(e):
            raise e                                    # 못 읽은 채 「파일 없음」 으로 넘어가지 않게
        for base, dirs, files in os.walk(d, onerror=fail):
            dirs[:] = [x for x in dirs if not x.startswith(".")]
            for f in files:
                n += 1
                if n > FILES_MAX:
                    raise ValueError("많음")
                if f.startswith((".", "~")) or f.rsplit(".", 1)[-1].lower() not in self.exts:
                    continue
                p = os.path.join(base, f)
                try:
                    st = os.stat(p)
                except OSError:
                    continue                           # 그 사이 사라짐
                out[os.path.relpath(p, d)] = "%d-%d" % (st.st_size, st.st_mtime_ns)
        return out

    def scan(self):
        """한 번 훑기 → 가져온 수."""
        with self._lk:
            on, d = self.conf()
            if not on:
                self._wait = {}
                self._file().unlink(missing_ok=True)   # 다시 켜면 그때부터
                return 0
            try:
                now = self._list(d)
            except ValueError:
                self.err = "폴더에 파일이 너무 많아요. 녹음만 들어오는 폴더를 골라 주세요"
                return 0
            except OSError:
                self.err = "폴더가 안 보여요"
                return 0
            seen = self._seen(d)
            if seen is None:
                self._keep(d, set(now.values()))
                self.err = ""
                return 0
            err, n, wait = "", 0, {}
            for rel, sig in sorted(now.items(), key=lambda x: int(x[1].split("-")[1])):
                if sig in seen:
                    continue
                if self._wait.get(rel) != sig or sig.startswith("0-"):
                    wait[rel] = sig
                    continue
                try:
                    if int(sig.split("-")[0]) <= self.size_max:
                        self._take(Path(d) / rel, rel, sig)
                        n += 1
                        self.last = time.time()
                    else:                              # 1.6.12: 전엔 말없이 건너뜀
                        self.big = "「%s」 는 너무 커서 못 가져왔어요 (한 개 %s MB 까지)" % (Path(rel).name[:60], format(self.size_max >> 20, ","))
                        log.warning("폰 녹음이 너무 커서 건너뜀")
                    seen.add(sig)
                    self._keep(d, seen)
                except OSError as e:
                    wait[rel] = sig                    # 다음에 다시
                    err = "PC 저장 공간이 모자라요" if e.args[:1] == ("가득",) else "녹음 하나를 아직 못 가져왔어요. 다시 해 볼게요"
                    log.warning("폰 녹음 사본 실패 %s", type(e).__name__)
            self._wait, self.err = wait, err
            if n:
                log.info("폰 녹음 %d 개 저절로 받음", n)
            return n

    def _take(self, src, rel, sig):
        size, ns = (int(x) for x in sig.split("-"))
        tmp = self.apps.dir("rec_in")
        tmp.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(tmp).free < size + SPARE:
            raise OSError("가득")
        part = tmp / (hashlib.sha256((rel + sig).encode("utf-8", "replace")).hexdigest()[:32] + ".part")
        shutil.copyfile(src, part)
        st = os.stat(src)
        if part.stat().st_size != size or "%d-%d" % (st.st_size, st.st_mtime_ns) != sig:
            part.unlink()
            raise OSError("바뀜")                       # 베끼는 사이 바뀜
        kind, name, at = parse(rel)
        self.apps.file_card(part, name, src.suffix[1:].lower(), at.timestamp() if at else ns / 1e9, m4a_dur(part), kind=kind, named=True)

    def start(self):
        if self._started:
            return
        self._started = True

        def loop():
            while True:
                try:
                    self.scan()
                except Exception:
                    log.exception("폰 녹음 폴더 보기 오류")
                time.sleep(EVERY_S)
        threading.Thread(target=loop, name="hermes-recwatch", daemon=True).start()
