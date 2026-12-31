"""짝: 기기별 토큰 · 기기 굽기 파일 · QR 글자.

gate.json = {"devices": [{"name", "sha256", "added", "until"?}]}. 토큰 원문은 저장하지 않고 해시만.
until = QR 짝의 첫 연결 마감 (time.time() 초). 그 전에 한 번 붙으면 기기 문이 confirm 으로 지움 (확정),
지나면 그 토큰은 안 먹고 add · devices 때 지워짐 (prune). USB 굽기 짝은 until 없음.
옛 1 차 모양 {"token_sha256": ...} 도 읽음 (이름 「기기」 하나). 쓸 때는 새 모양으로.
깨진 gate.json: 관리 동작 (add · remove · devices) 은 gate.json.bad-<시각> 으로 옮기고 빈 목록으로 (모든 기기 다시 짝).
인증 쪽 (gate) 은 load 를 써서 옮기지 않고 모두 막음.
QR 글자 형식은 펌웨어와 약속한 것 (바꾸면 hermes-app 세션에 먼저 알림).
"""
import hashlib
import json
import locale
import logging
import os
import re
import secrets
import subprocess
import threading
import time
from pathlib import Path

from .config import write_atomic

log = logging.getLogger("hermes.pair")
OLD_NAME = "기기"
QR_WAIT_S = 600              # QR 로 만든 짝 키: 이 안에 첫 연결이 없으면 무효 (사진 · 녹화로 나중에 붙지 않게)
SHA_RE = re.compile(r"[0-9a-f]{64}")
_lk = threading.Lock()


def load(gdir) -> list[dict]:
    """gate.json → 기기 목록 (해시 포함). 파일 없음 = []. 깨진 파일 = ValueError."""
    p = Path(gdir) / "gate.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    if isinstance(d, dict) and "token_sha256" in d:
        devs = [{"name": OLD_NAME, "sha256": d["token_sha256"], "added": int(p.stat().st_mtime)}]
    elif isinstance(d, dict) and isinstance(d.get("devices"), list):
        devs = d["devices"]
    else:
        raise ValueError("gate.json 모양")
    # 손 편집으로 이상해진 줄은 건너뜀 (해시는 소문자 16 진 64 자만 · until 은 보통 숫자만, NaN · Infinity 아님)
    return [x for x in devs if isinstance(x, dict) and isinstance(x.get("name"), str)
            and isinstance(x.get("sha256"), str) and SHA_RE.fullmatch(x["sha256"])
            and isinstance(x.get("until", 0), (int, float)) and abs(x.get("until", 0)) < 1e15]


def expired(until, now) -> bool:
    """첫 연결 마감이 있고 지났으면 참. 확정된 기기 (until 없음 = None) 는 늘 거짓."""
    return until is not None and not now < until


def _load_fix(gdir) -> list[dict]:
    """관리 동작용 load (_lk 안에서): 깨졌으면 gate.json.bad-<시각> 으로 옮기고 [] (경고)."""
    try:
        return load(gdir)
    except ValueError:                                     # JSONDecodeError · UnicodeDecodeError 도 ValueError
        p = Path(gdir) / "gate.json"
        stamp = time.strftime("%Y%m%d-%H%M%S")
        bad, i = p.with_name("gate.json.bad-" + stamp), 1
        while bad.exists():                                # 같은 초에 또 깨져도 덮어쓰지 않음
            bad, i = p.with_name("gate.json.bad-%s-%d" % (stamp, i)), i + 1
        os.replace(p, bad)
        log.warning("gate.json 이 깨져서 %s 로 옮기고 새로 시작해요 (모든 기기를 다시 짝 맞춰야 함)", bad.name)
        return []


def _save(gdir, devs):
    write_atomic(Path(gdir) / "gate.json", json.dumps({"devices": devs}, ensure_ascii=False, indent=1))


def _prune(gdir, now):
    """(_lk 안에서) 첫 연결 마감이 지난 미확정 기기를 지우고 저장 → (남은 목록, 지운 이름들)."""
    devs = _load_fix(gdir)
    gone = [d["name"] for d in devs if expired(d.get("until"), now)]
    if gone:
        devs = [d for d in devs if not expired(d.get("until"), now)]
        _save(gdir, devs)
        log.info("첫 연결 마감이 지나 지웠어요: %s", ", ".join(gone))
    return devs, gone


def add(gdir, name, wait_s=None, now=None) -> str:
    """새 기기 → 토큰 원문 (호출한 쪽은 화면에 찍지 말 것). 같은 이름 있으면 ValueError.
    wait_s = 첫 연결 마감까지 초 (QR 짝). 그 안에 한 번 붙어야 확정, 지나면 토큰이 안 먹음.
    None (USB 굽기) = 마감 없음. now = 시계 (시험용)."""
    if not isinstance(name, str) or not name.strip():
        raise ValueError("기기 이름이 비었어요")
    now = time.time() if now is None else now
    with _lk:
        devs, _ = _prune(gdir, now)                        # 마감 지난 같은 이름은 다시 짝 맞출 수 있게
        if wait_s is not None:                             # QR 만 띄우고 아직 못 붙은 같은 이름 = 새 QR 로 바꿈 (1.6.12)
            devs = [d for d in devs if not (d["name"] == name and "until" in d)]
        if any(d["name"] == name for d in devs):
            raise ValueError("같은 이름의 기기가 있어요: %s" % name)
        token = secrets.token_urlsafe(32)
        d = {"name": name, "sha256": hashlib.sha256(token.encode()).hexdigest(), "added": int(now)}
        if wait_s is not None:
            d["until"] = now + wait_s
        devs.append(d)
        _save(gdir, devs)
    return token


def confirm(gdir, name, sha=None) -> bool:
    """첫 연결 확정 = 그 기기 칸의 until 을 지움 (기기 문이 마감 전 첫 연결 때 부름). 지웠으면 참.
    sha 를 주면 그 해시일 때만 (그사이 같은 이름으로 다시 짝 맞춘 기기는 안 건드림).
    인증 쪽에서 부르니 깨진 gate.json 은 옮기지 않고 거짓."""
    with _lk:
        try:
            devs = load(gdir)
        except ValueError:
            return False
        for d in devs:
            if d["name"] == name and "until" in d and (sha is None or d["sha256"] == sha):
                del d["until"]
                _save(gdir, devs)
                return True
    return False


def prune(gdir, now=None) -> list[str]:
    """첫 연결 마감이 지난 미확정 기기를 지움 → 지운 이름들. add · devices 가 알아서 부름."""
    with _lk:
        return _prune(gdir, time.time() if now is None else now)[1]


def remove(gdir, name) -> bool:
    with _lk:
        devs = _load_fix(gdir)
        left = [d for d in devs if d["name"] != name]
        if len(left) == len(devs):
            return False
        _save(gdir, left)
    return True


def devices(gdir, now=None) -> list[dict]:
    """기기 목록 (해시 없이). 마감 지난 미확정 기기는 지우고, 아직 첫 연결 전이면 until 도 줌."""
    with _lk:
        devs, _ = _prune(gdir, time.time() if now is None else now)
    out = []
    for d in devs:
        x = {"name": d["name"], "added": int(d.get("added") or 0)}
        if "until" in d:
            x["until"] = int(d["until"])
        out.append(x)
    return out


def nvs_csv(gdir, token, url_host, port) -> Path:
    """USB 굽기용 device_nvs.csv (1 차와 같은 모양). flash.ps1 은 HERMES_GATE_DIR=<gdir> 로 찾음.
    토큰 원문이 들어 있으니 굽고 나면 지울 것 (nvs_cleanup)."""
    gdir = Path(gdir)
    p = gdir / "device_nvs.csv"
    write_atomic(p, "key,type,encoding,value\nhermes,namespace,,\ntoken,data,string,%s\ncert,file,string,%s\n"
                    "url,data,string,https://%s:%d\n" % (token, gdir / "cert.pem", url_host, port))
    return p


def nvs_cleanup(gdir) -> bool:
    """굽기 파일 device_nvs.csv 를 지움. 있었으면 참."""
    try:
        (Path(gdir) / "device_nvs.csv").unlink()
        return True
    except FileNotFoundError:
        return False


def _esc(v) -> str:
    s = str(v)
    for c in ("\\", ";", ",", ":"):                       # \ 먼저
        s = s.replace(c, "\\" + c)
    return s


def qr_text(name, ip, port, token, fp, ssid="", pw="") -> str:
    """HERMES:v=1;n=<mDNS 이름>;i=<IPv4>;p=<포트>;k=<토큰>;f=<지문>;s=<와이파이>;w=<비밀번호>;;"""
    kv = (("v", "1"), ("n", name), ("i", ip), ("p", port), ("k", token), ("f", fp), ("s", ssid), ("w", pw))
    return "HERMES:" + "".join("%s=%s;" % (k, _esc(v)) for k, v in kv) + ";"


def qr_png(text, path) -> Path:
    import segno
    path = Path(path)
    # 한글 와이파이 이름도 펌웨어가 UTF-8 로 읽게 인코딩을 못 박음
    segno.make_qr(text, encoding="utf-8").save(str(path), kind="png", scale=10, border=4)
    return path


def _run(args):
    """창 없이 실행 → (코드, 글). 없는 명령 = (1, "")."""
    try:
        p = subprocess.run(args, capture_output=True, timeout=15,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return 1, ""
    try:
        out = p.stdout.decode("utf-8")
    except UnicodeDecodeError:
        out = p.stdout.decode(locale.getpreferredencoding(False), "replace")
    return p.returncode, out


def current_ssid(run=_run) -> str:
    """지금 붙은 와이파이 이름 (netsh). 못 찾으면 ""."""
    code, out = run(["netsh", "wlan", "show", "interfaces"])
    if code != 0:
        return ""
    for line in (out or "").splitlines():
        k, sep, v = line.partition(":")
        if sep and k.strip() == "SSID":                    # BSSID · AP BSSID 줄은 제외
            return v.strip()
    return ""
