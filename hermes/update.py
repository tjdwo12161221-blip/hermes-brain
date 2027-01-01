"""hermes update: 새 판 (깃허브 태그) 으로 바꾸기 + 기기 펌웨어 받기.

저장소 주소는 여기 REPO 한 곳에만 (비면 update 가 멈춤). 판은 태그 단위로만 바꿈 (웹으로 업데이트시키는 길 없음).
바깥 호출은 주입 (시험은 가짜): get(url, limit) -> bytes (limit 보다 크면 ValueError) · spawn(스크립트 경로) · uv 경로.

바꾸기 순서: 새 판 확인 → 돌고 있는 뇌 끄기 (brain.pid 가 그 프로세스가 맞을 때만) → 임시 PowerShell 스크립트를 숨은 창으로
띄우고 hermes update 는 바로 끝남 (도는 hermes.exe 가 도구 폴더를 잡고 있어서) → 스크립트: 부모가 끝나길 기다림 →
uv tool install --force → hermes fw-fetch → 뇌 다시 켜기 (끈 뇌만 · 로그온 바로 가기가 있으면) → 자료 폴더 update.log → 스스로 지움.
스크립트를 못 띄우면 끈 뇌를 바로 다시 켬. 뇌가 띄운 AI 세션 안 (HERMES_IN_BRAIN) 에선 update 안 함 (fw-fetch 는 됨).
받는 주소는 https + 깃허브 호스트만 (리다이렉트 끝 주소도).
"""
import ctypes
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

from . import __version__, config, winsetup

REPO = "tjdwo12161221-blip/hermes-brain"    # 공개 저장소 「주인/이름」. 비면 update 가 멈춤
API = "https://api.github.com"
WEB = "https://github.com"
TAG_RE = re.compile(r"^v?\d+(\.\d+){1,3}$")
CHIPS = ("v3", "v1")
FW_MAX = 0x480000                           # 기기 앱 칸 하나
JSON_MAX = 1 << 20
DAY = 86400
QUERY, TERMINATE, SYNC = 0x1000, 0x0001, 0x00100000     # PROCESS_QUERY_LIMITED_INFORMATION · TERMINATE · SYNCHRONIZE
BREAKAWAY = 0x01000000                      # CREATE_BREAKAWAY_FROM_JOB: 터미널 작업 묶음이 닫혀도 스크립트는 계속
# 받는 곳: api (릴리스 답) · 태그 zip · 릴리스 파일 (github.com → *.githubusercontent.com 로 넘김)
HOSTS = ("api.github.com", "github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com")
IN_BRAIN = "HERMES_IN_BRAIN"                # 뇌가 띄운 AI (claude · agy) 에 넣는 표시


class NoRepo(Exception):
    pass


def ok_url(url):
    """https + 깃허브 호스트 (기본 포트) 만."""
    try:
        u = urllib.parse.urlsplit(str(url))
        return u.scheme == "https" and u.hostname in HOSTS and u.port in (None, 443)
    except ValueError:
        return False


def http_get(url, limit):
    if not ok_url(url):
        raise ValueError("깃허브 주소가 아니에요: %s" % url)
    req = urllib.request.Request(url, headers={"User-Agent": "hermes-brain"})
    with urllib.request.urlopen(req, timeout=30) as r:
        if not ok_url(r.geturl()):                       # 넘겨 준 (리다이렉트) 끝 주소도
            raise ValueError("깃허브 밖으로 넘겨졌어요: %s" % r.geturl())
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError("너무 커요: %s" % url)
    return data


def parse_ver(s):
    """「v1.2.0」 · 「0.9.0」 → (1, 2, 0). 모양이 다르면 None."""
    if not isinstance(s, str) or not TAG_RE.match(s):
        return None
    return tuple(int(x) for x in s.lstrip("v").split("."))


def newer(tag, version):
    """tag 가 version 보다 새 판인가 (숫자로 비교, 모양이 이상하면 거짓)."""
    a, b = parse_ver(tag), parse_ver(version)
    if a is None or b is None:
        return False
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) > b + (0,) * (n - len(b))


def latest(get=http_get):
    """깃허브 최신 릴리스 → {"tag", "assets": {이름: 주소}}."""
    if not REPO:
        raise NoRepo("저장소 주소가 아직 없어요")
    d = json.loads(get("%s/repos/%s/releases/latest" % (API, REPO), JSON_MAX))
    if not isinstance(d, dict) or parse_ver(d.get("tag_name")) is None:
        raise ValueError("릴리스 답이 이상해요")
    assets = {}
    for a in d.get("assets") or []:
        if isinstance(a, dict) and isinstance(a.get("name"), str) and isinstance(a.get("browser_download_url"), str):
            assets[a["name"]] = a["browser_download_url"]
    return {"tag": d["tag_name"], "assets": assets}


def _replace(tmp, dst):
    """바꿔치기. 기기 문이 그 파일을 잠깐 읽는 중이면 막히니 1 초까지 다시."""
    for i in range(20):
        try:
            os.replace(tmp, dst)
            return
        except PermissionError:
            if i == 19:
                raise
            time.sleep(0.05)


def fetch_firmware(fw_dir, assets, get=http_get):
    """firmware.json 대로 칩별 bin 받기 → [(됐나, 글)]. 크기 · sha256 이 맞는 것만 바꿔치기 (틀리면 그 파일은 안 씀)."""
    if "firmware.json" not in assets:
        return [(True, "이 판엔 기기 펌웨어가 없어요")]
    try:
        meta = json.loads(get(assets["firmware.json"], JSON_MAX))
    except Exception as e:
        return [(False, "firmware.json 을 못 받았어요: %s" % e)]
    fw_dir = Path(fw_dir)
    fw_dir.mkdir(parents=True, exist_ok=True)
    lines = []
    for chip in CHIPS:
        m = meta.get(chip) if isinstance(meta, dict) else None
        if m is None:
            continue
        name = "hermes_%s.bin" % chip
        size = m.get("size") if isinstance(m, dict) else None
        sha = str(m.get("sha256") or "").lower() if isinstance(m, dict) else ""
        if (not isinstance(m, dict) or m.get("file") != name or not isinstance(size, int) or not 0 < size <= FW_MAX
                or not re.fullmatch("[0-9a-f]{64}", sha) or name not in assets):
            lines.append((False, "펌웨어 %s: firmware.json 이 이상해요 (안 씀)" % chip))
            continue
        ver = m.get("ver") or sha[:12]
        dst = fw_dir / name
        if dst.exists() and dst.stat().st_size == size and hashlib.sha256(dst.read_bytes()).hexdigest() == sha:
            lines.append((True, "펌웨어 %s: 이미 이 판 (%s)" % (chip, ver)))
            continue
        try:
            data = get(assets[name], FW_MAX)
        except Exception as e:
            lines.append((False, "펌웨어 %s: 못 받았어요 (%s)" % (chip, e)))
            continue
        if len(data) != size or hashlib.sha256(data).hexdigest() != sha:
            lines.append((False, "펌웨어 %s: 크기 · sha256 이 안 맞아요 (안 씀)" % chip))
            continue
        tmp = fw_dir / (name + ".tmp")
        tmp.write_bytes(data)
        _replace(tmp, dst)
        lines.append((True, "펌웨어 %s: 받음 (%s)" % (chip, ver)))
    return lines or [(False, "firmware.json 에 칩이 없어요")]


def fw_fetch(get=http_get, data=None):
    """hermes fw-fetch: 최신 릴리스의 펌웨어를 자료 폴더 fw 에 → [(됐나, 글)]."""
    try:
        new = latest(get)
    except Exception as e:
        return [(False, "펌웨어를 못 봤어요: %s" % e)]
    return fetch_firmware(Path(data or config.data_dir()) / "fw", new["assets"], get)


def check(get=http_get, data=None, now=time.time):
    """웹앱 표시용 {"current", "latest", "newer"}. 깃허브에 실제로 묻는 건 하루에 한 번 (자료 폴더 update_check.json)."""
    p = Path(data or config.data_dir()) / "update_check.json"
    try:
        c = json.loads(p.read_text(encoding="utf-8"))
        if not (0 <= now() - c["at"] < DAY and c.get("ver") == __version__):
            c = None
    except (OSError, ValueError, KeyError, TypeError):
        c = None
    if c is None:
        try:
            tag = latest(get)["tag"]
        except Exception:
            tag = None                              # 못 물어도 하루 동안 다시 안 물음
        c = {"at": now(), "ver": __version__, "latest": tag}
        config.write_atomic(p, json.dumps(c))
    return {"current": __version__, "latest": c.get("latest"), "newer": newer(c.get("latest"), __version__)}


# ---- 뇌 프로세스 (brain.pid = {"pid", "created"}, created = 프로세스 만든 시각 → 번호 재사용 막기) ----

def _k32():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = ctypes.c_void_p
    k.OpenProcess.argtypes = (ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32)
    k.GetProcessTimes.argtypes = (ctypes.c_void_p,) + (ctypes.POINTER(ctypes.c_uint64),) * 4
    k.TerminateProcess.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
    k.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
    k.CloseHandle.argtypes = (ctypes.c_void_p,)
    return k


def _created(k, h):
    t = [ctypes.c_uint64() for _ in range(4)]
    if not k.GetProcessTimes(h, *[ctypes.byref(x) for x in t]):
        return None
    return t[0].value


def proc_created(pid):
    """그 프로세스를 만든 시각 (FILETIME 수). 없으면 None."""
    k = _k32()
    h = k.OpenProcess(QUERY, False, int(pid))
    if not h:
        return None
    try:
        return _created(k, h)
    finally:
        k.CloseHandle(h)


def write_pid(data=None):
    """hermes run 이 켤 때 부름: 자료 폴더 brain.pid."""
    pid = os.getpid()
    config.write_atomic(Path(data or config.data_dir()) / "brain.pid",
                        json.dumps({"pid": pid, "created": proc_created(pid)}))


def stop_brain(data=None, wait_s=15):
    """brain.pid 의 프로세스가 그 뇌가 맞을 때만 (만든 시각이 같음) 끄고 끝날 때까지 기다림 → 껐나."""
    try:
        d = json.loads((Path(data or config.data_dir()) / "brain.pid").read_text(encoding="utf-8"))
        pid, created = int(d["pid"]), int(d["created"])
    except (OSError, ValueError, KeyError, TypeError):
        return False
    if pid == os.getpid():
        return False
    k = _k32()
    h = k.OpenProcess(QUERY | TERMINATE | SYNC, False, pid)
    if not h:
        return False
    try:
        if _created(k, h) != created or k.WaitForSingleObject(h, 0) == 0:     # 다른 프로세스 · 이미 끝남
            return False
        k.TerminateProcess(h, 1)
        k.WaitForSingleObject(h, int(wait_s * 1000))
        return True
    finally:
        k.CloseHandle(h)


def start_brain():
    """로그온 바로 가기로 뇌 켜기 (스크립트의 다시 켜기와 같은 길) → 켰나."""
    lnk = winsetup.startup_lnk()
    if not lnk.exists():
        return False
    try:
        os.startfile(str(lnk))
        return True
    except OSError:
        return False


# ---- 바꾸기 ----

def bin_dir():
    return Path.home() / "hermes-brain" / "bin"


def find_uv():
    p = bin_dir() / "uv.exe"
    return str(p) if p.exists() else shutil.which("uv")


def script_text(src, uv, pids, data, restart=True):
    """바꾸기 스크립트 (PowerShell). 출력 · 결과는 data/update.log."""
    q = winsetup.q
    lnk = winsetup.startup_lnk()
    py = "%d.%d" % sys.version_info[:2]                 # 지금 판과 같은 파이썬
    lines = [
        "$ErrorActionPreference = 'Continue'",
        "[Console]::OutputEncoding = [Text.Encoding]::UTF8",
        "$env:PYTHONIOENCODING = 'utf-8'",                 # hermes fw-fetch 출력도 UTF-8 로 (기록이 안 깨지게)
        "$log = %s" % q(Path(data) / "update.log"),
        "function Say($m) { Add-Content -LiteralPath $log -Encoding UTF8 -Value ((Get-Date -Format s) + ' ' + $m) }",
        "try {",
        "  Set-Content -LiteralPath $log -Encoding UTF8 -Value ((Get-Date -Format s) + ' start pid ' + $PID + ' ' + %s)"
        % q(src),
        "  foreach ($p in @(%s)) { Wait-Process -Id $p -Timeout 60 -ErrorAction SilentlyContinue }"
        % ",".join(str(int(p)) for p in pids),
        "  $env:UV_TOOL_BIN_DIR = %s" % q(bin_dir()),
        "  $ok = $false",
        "  for ($i = 0; $i -lt 5 -and -not $ok; $i++) {",
        "    if ($i) { Start-Sleep -Seconds 3 }",
        "    Say (& %s tool install --force --managed-python --python %s %s 2>&1 | ForEach-Object { \"$_\" } | Out-String)"
        % (q(uv), py, q(src)),
        "    $ok = $LASTEXITCODE -eq 0",
        "  }",
        "  Say ('install ' + $(if ($ok) { 'ok' } else { 'FAILED' }))",
        "  if ($ok) {",
        "    Say (& %s fw-fetch 2>&1 | ForEach-Object { \"$_\" } | Out-String)" % q(bin_dir() / "hermes.exe"),
        "    Say ('fw-fetch exit ' + $LASTEXITCODE)",
        "  }",
    ]
    if restart:
        lines.append("  if (Test-Path -LiteralPath %s) { Start-Process -FilePath %s; Say 'brain started' }" % (q(lnk), q(lnk)))
    lines += [
        "} finally {",
        "  Say 'done'",
        "  Remove-Item -LiteralPath $PSCommandPath -Force -ErrorAction SilentlyContinue",
        "}",
    ]
    return "\r\n".join(lines) + "\r\n"


def launch(script):
    """숨은 PowerShell 로 스크립트를 띄우고 바로 돌아옴."""
    args = [str(winsetup.POWERSHELL), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(script)]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    for extra in (BREAKAWAY, 0):                        # 작업 묶음이 떼어 내기를 막으면 그냥 띄움
        try:
            return subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, close_fds=True, creationflags=flags | extra)
        except OSError:
            if not extra:
                raise


def run(get=http_get, spawn=launch, uv=None, prefix=sys.prefix, restart=True, data=None):
    """hermes update 본체 → [(됐나, 글)]."""
    if os.environ.get(IN_BRAIN):                         # 뇌를 끄면 뇌의 작업 묶음과 같이 이 update 도 죽음
        return [(False, "Collo 가 연 AI 세션에서는 업데이트를 못 해요 · PowerShell 에서 " + config.cmd("update"))]
    data = Path(data or config.data_dir())
    if not REPO:
        return [(False, "저장소 주소가 아직 없어요 (update 를 못 해요)")]
    if not (Path(prefix) / "uv-receipt.toml").exists():
        return [(False, "INSTALL.md 로 (uv 로) 깐 hermes 가 아니라 update 를 못 해요")]
    try:
        new = latest(get)
    except Exception as e:
        return [(False, "새 판을 못 봤어요: %s" % e)]
    if not newer(new["tag"], __version__):
        return [(True, "이미 최신 (%s)" % __version__)] + fetch_firmware(data / "fw", new["assets"], get)
    uv = uv or find_uv()
    if not uv:
        return [(False, "uv 를 못 찾았어요 (%s)" % (bin_dir() / "uv.exe"))]
    src = "%s/%s/archive/refs/tags/%s.zip" % (WEB, REPO, new["tag"])
    if not ok_url(src):
        return [(False, "깃허브 주소가 아니에요: %s" % src)]
    stopped = stop_brain(data)
    lines = [(True, "Collo 를 껐어요")] if stopped else []
    restart = restart and stopped                       # 원래 켜져 있던 뇌만 다시 켬
    fd, script = tempfile.mkstemp(prefix="hermes-update-", suffix=".ps1")
    with os.fdopen(fd, "w", encoding="utf-8-sig", newline="") as f:      # BOM: 윈도우 PowerShell 5.1 이 UTF-8 로 읽게
        f.write(script_text(src, uv, [os.getpid(), os.getppid()], data, restart))
    try:
        spawn(script)
    except OSError as e:
        Path(script).unlink(missing_ok=True)
        lines.append((False, "업데이트를 못 띄웠어요: %s" % e))
        if restart:                                     # 방금 끈 뇌를 되살림
            lines.append((True, "Collo 를 다시 켰어요") if start_brain() else (False, "Collo 를 다시 못 켰어요 · PowerShell 에서 " + config.cmd("open")))
        return lines
    return lines + [(True, "업데이트 중 (%s → %s) · 1 분 뒤 확인 = %s (기록: %s)"
                     % (__version__, new["tag"], config.cmd("doctor"), data / "update.log"))]
