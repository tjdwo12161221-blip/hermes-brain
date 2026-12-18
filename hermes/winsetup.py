"""윈도우 PC 설정: 방화벽 · 네트워크 종류 · 자동 시작 · 절전.

OS 를 부르는 것은 모두 run(args) -> (종료 코드, 출력) 주입 (시험은 가짜 run 만 씀).
기본 run = call: 창 없는 subprocess.run. PowerShell 결과는 ConvertTo-Json 으로 받음 (한국어 윈도우 문구에 기대지 않음).
레지스트리 (winreg) 는 안 씀.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

RULE = "Hermes brain gate"
PYTHONW = Path(sys.executable).with_name("pythonw.exe")
SYS32 = Path(os.environ.get("SystemRoot") or r"C:\Windows") / "System32"
POWERSHELL = SYS32 / "WindowsPowerShell" / "v1.0" / "powershell.exe"
POWERCFG = SYS32 / "powercfg.exe"
TIMEOUT_S = 300                             # UAC 창을 사람이 누를 때까지 기다림


def call(args, timeout=TIMEOUT_S):
    """창 없이 실행 → (종료 코드, 표준 출력). 못 돌리면 (-1, "")."""
    try:
        p = subprocess.run([str(a) for a in args], stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return -1, ""
    return p.returncode, (p.stdout or b"").decode("utf-8", "replace")


def ps_args(script):
    """PowerShell 한 줄 실행 인자. 출력은 UTF-8 로 (이더넷 같은 한글 이름이 안 깨지게)."""
    return [str(POWERSHELL), "-NoProfile", "-NonInteractive", "-Command",
            "[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + script]


QUOTES = "'\u2018\u2019\u201a\u201b"                # PowerShell 은 ‘ ’ ‚ ‛ 도 작은따옴표로 봄


def q(s):
    """PowerShell 작은따옴표 글 (안의 작은따옴표는 종류마다 두 번)."""
    s = str(s)
    for c in QUOTES:
        s = s.replace(c, c * 2)
    return "'" + s + "'"


def _json(out):
    try:
        return json.loads(out)
    except ValueError:
        return None


def _list(v):
    return v if isinstance(v, list) else [v] if v is not None else []


# ---- 방화벽 ----

FW_QUERY = ("$r = @(Get-NetFirewallRule -DisplayName %s -ErrorAction SilentlyContinue | ForEach-Object { "
            "$f = $_ | Get-NetFirewallPortFilter; [pscustomobject]@{Enabled=[string]$_.Enabled; "
            "Direction=[string]$_.Direction; Action=[string]$_.Action; "
            "LocalPort=@($f.LocalPort | ForEach-Object { [string]$_ })} }); "
            "ConvertTo-Json -InputObject $r -Compress")


def firewall_ok(port, run=call) -> bool:
    """이름이 RULE 인 규칙 중 하나라도 켜짐 · 들어옴 · 허용 · 그 포트면 참."""
    code, out = run(ps_args(FW_QUERY % q(RULE)))
    if code != 0:
        return False
    for r in _list(_json(out)):
        if not isinstance(r, dict):
            continue
        if (r.get("Enabled") == "True" and r.get("Direction") == "Inbound" and r.get("Action") == "Allow"
                and str(port) in [str(x) for x in _list(r.get("LocalPort"))]):
            return True
    return False


def firewall_add(port, run=call) -> bool:
    """관리자 창 한 번 (UAC) 으로 규칙을 만들고, 끝나면 firewall_ok 로 확인.
    프로필 = 개인 · 도메인 (network_private 가 OK 로 보는 것과 같게). 관리자 창은 전체 경로로 부름."""
    inner = ("-NoProfile -Command New-NetFirewallRule -DisplayName %s -Direction Inbound -Action Allow "
             "-Protocol TCP -LocalPort %d -Profile Private,Domain" % (q(RULE), int(port)))
    run(ps_args("Start-Process %s -Verb RunAs -Wait -WindowStyle Hidden -ArgumentList %s"
                % (q(POWERSHELL), q(inner))))
    return firewall_ok(port, run=run)


# ---- 네트워크 종류 ----

# 기기가 붙는 쪽 = 기본 경로 인터페이스 (gate.lan_ip 와 같은 방법: 192.0.2.1 로 가는 길)
NET_QUERY = ("$i = @(Find-NetRoute -RemoteIPAddress 192.0.2.1 -ErrorAction SilentlyContinue)[0].InterfaceIndex; "
             "$p = @(Get-NetConnectionProfile -ErrorAction SilentlyContinue | ForEach-Object { "
             "[pscustomobject]@{Index=$_.InterfaceIndex; Category=[string]$_.NetworkCategory} }); "
             "ConvertTo-Json -InputObject ([pscustomobject]@{Lan=$i; Profiles=$p}) -Compress -Depth 3")


def network_private(run=call) -> bool | None:
    """기본 경로 쪽 네트워크가 개인 (Private · DomainAuthenticated) 이면 참, 공용 (Public) 이면 거짓, 못 보면 None.
    기본 경로를 못 찾으면 모든 프로필로 봄 (하나라도 Public 이면 거짓)."""
    code, out = run(ps_args(NET_QUERY))
    d = _json(out) if code == 0 else None
    if not isinstance(d, dict):
        return None
    ps = [p for p in _list(d.get("Profiles")) if isinstance(p, dict)]
    lan = [p for p in ps if d.get("Lan") is not None and p.get("Index") == d.get("Lan")]
    cats = [p.get("Category") for p in (lan or ps)]
    if not cats:
        return None
    if "Public" in cats:
        return False
    if all(c in ("Private", "DomainAuthenticated") for c in cats):
        return True
    return None


# ---- 자동 시작 (시작 프로그램 바로 가기) ----

def startup_lnk() -> Path:
    base = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming"))
    return base / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "Hermes brain.lnk"


def autostart_ok() -> bool:
    return startup_lnk().exists()


def autostart_add(pythonw: Path, workdir: Path, run=call) -> bool:
    """WScript.Shell 바로 가기: pythonw -I -m hermes run (창 없이 뇌 켜기).
    -I = 격리 모드 (현재 폴더 · PYTHONPATH 를 import 경로에서 뺌, editable 설치된 hermes 는 그대로)."""
    lnk = startup_lnk()
    lnk.parent.mkdir(parents=True, exist_ok=True)
    run(ps_args("$l = (New-Object -ComObject WScript.Shell).CreateShortcut(%s); $l.TargetPath = %s; "
                "$l.Arguments = %s; $l.WorkingDirectory = %s; $l.Save()"
                % (q(lnk), q(pythonw), q("-I -m hermes run"), q(workdir))))
    return autostart_ok()


def autostart_remove() -> None:
    startup_lnk().unlink(missing_ok=True)


# ---- 절전 ----

def sleep_ok(run=call) -> bool | None:
    """powercfg 의 마지막 두 0x 값 = AC · DC 절전까지 초. AC 가 0 (절전 안 함) 이면 참, 못 읽으면 None."""
    code, out = run([str(POWERCFG), "/query", "SCHEME_CURRENT", "SUB_SLEEP", "STANDBYIDLE"])
    if code != 0:
        return None
    vals = re.findall(r"0x([0-9a-fA-F]+)", out)
    if len(vals) < 2:
        return None
    return int(vals[-2], 16) == 0
