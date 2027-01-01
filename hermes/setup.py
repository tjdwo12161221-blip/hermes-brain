"""hermes doctor: 확인 결과를 한 줄씩 (됐나, 글). hermes setup: 없는 PC 설정만 맞추고 doctor.

--hello 면 준비된 AI 에 「안녕」 을 한 번씩 보냄 (구독 사용량을 조금 씀 → 사람이 부를 때만).
확인: 자료 폴더 · 짝 맞춘 기기 · 포트 · (ws 가 있으면) 방화벽 · 네트워크 · 자동 시작 · 절전 · (lan 이 있으면) 기기 문 열림 · AI 별 상태.
ws = winsetup 모듈 (시험은 가짜). doctor 는 ws=None 이 기본 (PowerShell 안 부름), CLI 가 넘김.
"""
import socket
from pathlib import Path

from . import __version__, devfw, gate, pair, winsetup
from .config import cmd

START_ERR = "start_error.txt"            # 뇌가 못 켜진 까닭 (자료 폴더, cli.run 이 적고 켜지면 지움)


def port_free(host, port):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind((host, port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def lan_open(ip, port, timeout=3):
    """그 주소로 TCP 접속이 되나."""
    try:
        socket.create_connection((ip, port), timeout=timeout).close()
        return True
    except OSError:
        return False


def start_error(data):
    """지난번 뇌 켜기가 실패한 까닭 한 줄 · 없으면 ""."""
    try:
        return (Path(data) / START_ERR).read_text(encoding="utf-8").strip()[:300]
    except (OSError, TypeError):
        return ""


def pc_lines(cfg, ws):
    """윈도우 설정 네 줄 (방화벽 · 네트워크 · 자동 시작 · 절전)."""
    port = cfg.get("gate_port")
    lines = []
    if ws.firewall_ok(port):
        lines.append((True, "방화벽 규칙 있음 (포트 %s)" % port))
    else:
        lines.append((False, "방화벽 규칙 없음 → PowerShell 에서 " + cmd("setup")))
    net = ws.network_private()
    if net is None:
        lines.append((False, "네트워크 종류를 못 읽었어요"))
    elif net:
        lines.append((True, "네트워크: 개인"))
    else:
        lines.append((False, "공용 네트워크라 기기 문이 막혀요 → 윈도우 설정 · 네트워크 · 연결된 네트워크 속성에서 「개인 네트워크」 로"))
    if ws.autostart_ok():
        lines.append((True, "로그온 때 자동 시작"))
    else:
        lines.append((False, "로그온 때 자동으로 안 켜짐 → PowerShell 에서 " + cmd("setup")))
    slp = ws.sleep_ok()
    if slp is None:
        lines.append((False, "절전 설정을 못 읽었어요"))
    elif slp:
        lines.append((True, "전원 연결 중 절전 안 함"))
    else:
        lines.append((False, "전원 연결 중 절전으로 들어감 → 전원 설정에서 절전 안 함"))
    return lines


def doctor(cfg, agents, hello=False, gdir=None, data=None, port_check=port_free, ws=None, lan=None):
    lines = [(True, "판 %s" % __version__), (True, "자료 폴더 %s" % data)]
    try:
        n = len(pair.load(gdir))                        # 확인만 (devices 는 깨진 파일을 옮김)
    except ValueError:
        n = -1
    if n > 0:
        lines.append((True, "짝 맞춘 기기 %d 대" % n))
    elif n == 0:
        lines.append((True, "짝 맞춘 기기 없음 (실물 기기가 있으면 웹앱 「실물 기기」 → 더하기)"))   # 없어도 됨 (가상 기기)
    else:
        lines.append((False, "gate.json 이 깨졌어요 (모든 기기가 막힘) → 웹앱 「실물 기기」 에서 다시 더하기"))
    host, port = gate.bind_host(cfg.get("gate_host")), cfg.get("gate_port")   # "lan" → 사내망 주소
    opened = lan_open(*lan) if lan else None
    if not port_check(host, port):
        if opened:                                      # 포트 씀 + 기기 문 열림 = 뇌가 켜져 있음
            lines.append((True, "Collo 켜져 있음 (포트 %s)" % port))
        else:
            lines.append((False, "포트 %s 를 쓰는 중 (Collo 가 켜져 있으면 정상)" % port))
    why = start_error(data)
    if why and not opened:
        lines.append((False, "Collo 가 못 켜졌어요: " + why))
    if ws is not None:
        lines += pc_lines(cfg, ws)
    if lan:
        if opened:
            lines.append((True, "기기 문 열림 %s:%s" % tuple(lan)))
        else:
            lines.append((False, "같은 와이파이에서 기기 문이 안 열려요 (Collo 가 켜져 있나요?)"))
    if data is not None:
        fw = devfw.fw_summary(Path(data) / "fw")
        got = ["%s %s" % (c, v["ver"]) for c, v in fw.items() if v]
        lines.append((True, "기기 펌웨어 새 판: %s" % (" · ".join(got) if got else "없음 (업데이트할 때 받음)")))
        n = devfw.crash_count(Path(data) / "crash")
        if n >= devfw.CRASH_MAX:
            lines.append((False, "고장 기록이 꽉 찼어요 (%d 개) → 자료 폴더 crash 정리" % n))
        elif n:
            lines.append((True, "기기 고장 기록 %d 개 (자료 폴더 crash)" % n))
    for a in agents:
        if not cfg.agent(a.key).get("on"):
            continue
        try:
            st, fix = a.status()
        except Exception as e:
            st, fix = "missing", "상태 확인 실패: %s" % str(e)[:80]
        if st == "ready" and getattr(a, "login", None) and a.login() is False:      # 확실할 때만 (모르면 준비됨)
            lines.append((False, "%s: %s" % (a.key, a.login_fix())))
        elif st == "ready":
            lines.append((True, "%s: 준비됨" % a.key))
            if hello:
                ok, line = a.hello()
                lines.append((ok, "%s: 안녕 시험 → %s" % (a.key, line)))
        else:
            lines.append((False, "%s: %s" % (a.key, fix or st)))
    return lines


def setup(cfg, agents, gdir, data, ws=winsetup, port_check=port_free):
    """방화벽 · 자동 시작이 없을 때만 만듦 (방화벽 = UAC 창 한 번) → doctor 결과."""
    port = cfg.get("gate_port")
    if not ws.firewall_ok(port):
        ws.firewall_add(port)
    if not ws.autostart_ok():
        ws.autostart_add(ws.PYTHONW, data)
    return doctor(cfg, agents, gdir=gdir, data=data, port_check=port_check, ws=ws)
