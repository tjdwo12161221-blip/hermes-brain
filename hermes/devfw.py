"""기기 펌웨어 새 판 (/dev/fw) · 고장 기록 (/dev/crash). 관제탑 기기 입구 (left bridge/device_gate.py) 와 같은 계약 —
기기 펌웨어 (net.c 의 OTA · diag.c 의 고장 묶음) 는 안 고치므로 쿼리 이름 · 검사 · 답 코드 · 답 모양을 그대로 둠.

펌웨어 = <fw_dir>/hermes_v3.bin · hermes_v1.bin (ESP 앱 이미지 그대로, 칩 판마다).
고장 기록 = <crash_dir>/<묶음 번호 8 자리>/info.json · log.txt · core.bin (같은 칸이 다시 오면 덮어씀)
           + from.txt (보낸 기기 이름 한 줄, 처음 한 번. 펌웨어가 보낸 info.json 은 안 고침).
"""
import hashlib
import json
import os
import re
import struct
import threading
import urllib.parse
from pathlib import Path

CHIPS = ("v3", "v1")
FW = {"/dev/fw/info": {"chip": 2}, "/dev/fw/bin": {"chip": 2, "sha": 64, "off": 8, "n": 8}}   # 주소 → 쿼리 이름 · 값 길이
FW_MAX, FW_PIECE = 0x480000, 65536                       # 앱 칸 하나 · 한 번에 주는 조각
CRASH_Q = {"kind": 4, "id": 8, "chip": 2}
CRASH = {"info": 65536, "log": 262144, "core": 1 << 20}  # 고장 기록 칸 → 상한 (diag.c 계약)
CRASH_FILE = {"info": "info.json", "log": "log.txt", "core": "core.bin"}
CRASH_MAX = 100                                          # 묶음 폴더 수 — 넘으면 새 묶음은 안 받음 (507, 기기는 다음에 다시)
CRASH_ID = re.compile(r"[0-9]{8}")

_lk = threading.Lock()
_fwc = {}                                                # (폴더, 칩) → (표, 내용, 정보). 같은 내용에서 sha · 조각을 줘서 받는 중 바뀌어도 안 섞임


def query(qs, allowed):
    """/dev/* 쿼리 → dict. 정해 둔 이름 · 값 하나 · 길이만 (아니면 ValueError → 400)."""
    q = urllib.parse.parse_qs(qs, keep_blank_values=True, max_num_fields=8)
    if any(k not in allowed or len(v) != 1 or len(v[0]) > allowed[k] for k, v in q.items()):
        raise ValueError("쿼리")
    return {k: v[0] for k, v in q.items()}


def _cstr(b):
    return b.split(b"\0", 1)[0].decode("utf-8", "replace")


def fw_load(fw_dir, chip):
    """hermes_<chip>.bin → (표, 내용, 정보) · 없거나 이상하면 None.
    검사 = 머리 0xE9 · 앱 설명 (이미지 머리 24 + 첫 조각 머리 8 = 32 바이트 뒤) 매직 0xABCD5432 · 크기 256 ~ FW_MAX."""
    if chip not in CHIPS:
        return None
    path = os.path.join(fw_dir, "hermes_%s.bin" % chip)
    try:
        st = os.stat(path)
    except OSError:
        return None
    key, ck = (st.st_mtime_ns, st.st_size), (str(fw_dir), chip)
    with _lk:
        c = _fwc.get(ck)
        if c and c[0] == key:
            return c
    if not 256 <= st.st_size <= FW_MAX:
        return None
    try:
        with open(path, "rb") as f:
            data = f.read(FW_MAX + 1)
    except OSError:
        return None
    if len(data) != st.st_size or data[0] != 0xE9 or struct.unpack_from("<I", data, 32)[0] != 0xABCD5432:
        return None
    d = data[32:32 + 176]
    info = {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data), "ver": _cstr(d[16:48]),
            "proj": _cstr(d[48:80]), "time": _cstr(d[80:96]), "date": _cstr(d[96:112]),
            "idf": _cstr(d[112:144]), "elf": d[144:176].hex()}
    c = (key, data, info)
    with _lk:
        _fwc[ck] = c
    return c


def fw_summary(fw_dir):
    """웹앱 · doctor 표시용: {"v3": {"ver", "size", "sha256", "date"} | None, "v1": …}. date = 빌드 날짜 + 시각 (앱 설명 그대로)."""
    out = {}
    for chip in CHIPS:
        c = fw_load(fw_dir, chip)
        i = c[2] if c else None
        out[chip] = i and {"ver": i["ver"], "size": i["size"], "sha256": i["sha256"],
                           "date": ("%s %s" % (i["date"], i["time"])).strip()}
    return out


def crash_count(crash_dir):
    """고장 묶음 폴더 수 (없으면 0)."""
    try:
        return sum(1 for x in os.scandir(crash_dir) if x.is_dir())
    except OSError:
        return 0


def crash_save(crash_dir, kind, cid, chip, body, dev=None):
    """고장 기록 한 칸 저장 → "ok" · "full" (묶음 폴더가 CRASH_MAX 개 = 새 묶음 안 받음).
    잘못된 값 (칸 · 번호 · 칩 · 빈 몸통 · 상한 넘음 · info 가 JSON 객체 아님) = ValueError.
    dev = 보낸 기기 이름 → 같은 폴더 from.txt (처음 한 번)."""
    if kind not in CRASH or not isinstance(cid, str) or not CRASH_ID.fullmatch(cid) or chip not in CHIPS:
        raise ValueError("고장 기록 칸 · 번호 · 칩")
    if not body or len(body) > CRASH[kind]:
        raise ValueError("고장 기록 크기")
    if kind == "info":
        try:
            js = json.loads(body)
        except RecursionError:
            raise ValueError("info 모양") from None
        if not isinstance(js, dict):
            raise ValueError("info 모양")
    root = Path(crash_dir)
    d = root / cid
    with _lk:                                            # 판단 · 쓰기만 잠금 안에서 (답은 밖에서)
        if not d.is_dir():
            root.mkdir(parents=True, exist_ok=True)
            if crash_count(root) >= CRASH_MAX:
                return "full"
            d.mkdir(exist_ok=True)
        f = d / CRASH_FILE[kind]
        tmp = f.with_name(f.name + ".tmp")
        tmp.write_bytes(body)
        os.replace(tmp, f)
        who = d / "from.txt"
        if dev and not who.exists():
            who.write_text(" ".join(str(dev).splitlines()) + "\n", encoding="utf-8", errors="replace", newline="\n")
    return "ok"
