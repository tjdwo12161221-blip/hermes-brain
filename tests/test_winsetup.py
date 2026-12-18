import subprocess

from hermes import winsetup

OK_RULE = '[{"Enabled":"True","Direction":"Inbound","Action":"Allow","LocalPort":["47620"]}]'

# 한국어 윈도우 powercfg 출력 그대로 (이 PC 12/18, 숫자만 봄)
POWERCFG = """전원 구성표 GUID: 8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c  (고성능)
  GUID 별칭: SCHEME_MIN
  하위 그룹 GUID: 238c9fa8-0aad-41ed-83f4-97be242c8f20  (절전)
    GUID 별칭: SUB_SLEEP
    전원 설정 GUID: 29f6c1db-86da-48c5-9fdb-f2b67b1f44da  (다음 시간 후 절전 모드로 전환)
      GUID 별칭: STANDBYIDLE
      가능한 최소 설정: 0x00000000
      가능한 최대 설정: 0xffffffff
      가능한 설정 증가: 0x00000001
      가능한 설정 단위: 초
    현재 AC 전원 설정 색인: %s
    현재 DC 전원 설정 색인: %s
"""


class FakeRun:
    """가짜 실행기: 받은 명령을 모으고 정해 둔 답을 차례로 돌려줌 (다 쓰면 (0, ""))."""

    def __init__(self, *outs, on_call=None):
        self.outs, self.calls, self.on_call = list(outs), [], on_call

    def __call__(self, args):
        self.calls.append(list(args))
        if self.on_call:
            self.on_call(args)
        return self.outs.pop(0) if self.outs else (0, "")


def cmd(args):
    return " ".join(args)


# ---- 방화벽 ----

def test_firewall_ok_true():
    r = FakeRun((0, OK_RULE))
    assert winsetup.firewall_ok(47620, run=r) is True
    c = cmd(r.calls[0])
    assert r.calls[0][0].lower().endswith("powershell.exe")
    assert "Get-NetFirewallRule" in c and "Hermes brain gate" in c and "Get-NetFirewallPortFilter" in c
    assert "ConvertTo-Json" in c


def test_firewall_ok_single_object_too():
    # 규칙이 하나면 배열이 아니라 객체로 올 수도 있음
    assert winsetup.firewall_ok(47620, run=FakeRun((0, OK_RULE[1:-1]))) is True


def test_firewall_ok_false_cases():
    bad = [
        (0, "[]"),                                                                              # 규칙 없음
        (0, '[{"Enabled":"False","Direction":"Inbound","Action":"Allow","LocalPort":["47620"]}]'),   # 꺼짐
        (0, '[{"Enabled":"True","Direction":"Inbound","Action":"Allow","LocalPort":["8000"]}]'),     # 다른 포트
        (0, '[{"Enabled":"True","Direction":"Outbound","Action":"Allow","LocalPort":["47620"]}]'),   # 나가는 쪽
        (0, '[{"Enabled":"True","Direction":"Inbound","Action":"Block","LocalPort":["47620"]}]'),    # 막음
        (1, OK_RULE),                                                                           # 실패
        (0, "깨진 글"),
        (-1, ""),
    ]
    for out in bad:
        assert winsetup.firewall_ok(47620, run=FakeRun(out)) is False, out


def test_firewall_ok_any_matching_rule():
    two = ('[{"Enabled":"False","Direction":"Inbound","Action":"Allow","LocalPort":["47620"]},'
           '{"Enabled":"True","Direction":"Inbound","Action":"Allow","LocalPort":"47620"}]')
    assert winsetup.firewall_ok(47620, run=FakeRun((0, two))) is True


def test_firewall_add_runas_then_checks():
    r = FakeRun((0, ""), (0, OK_RULE))
    assert winsetup.firewall_add(47620, run=r) is True
    assert len(r.calls) == 2
    c = cmd(r.calls[0])
    for s in ("Start-Process", "-Verb RunAs", "-Wait", "New-NetFirewallRule", "Hermes brain gate",
              "-Direction Inbound", "-Action Allow", "-Protocol TCP", "-LocalPort 47620", "-Profile Private,Domain"):
        assert s in c, s
    # 관리자 창은 이름 대신 전체 경로로 (현재 폴더 · PATH 의 가짜 powershell 이 안 뜨게)
    assert "Start-Process %s -Verb RunAs" % winsetup.q(winsetup.POWERSHELL) in c
    assert "Start-Process powershell " not in c
    assert "Get-NetFirewallRule" in cmd(r.calls[1])                    # 끝나면 확인


def test_firewall_add_fails_when_rule_missing_after():
    # UAC 에서 아니요 → 규칙 없음 → 거짓
    assert winsetup.firewall_add(47620, run=FakeRun((1, ""), (0, "[]"))) is False


# ---- 네트워크 ----

def net(lan, *profiles):
    import json
    return 0, json.dumps({"Lan": lan, "Profiles": [{"Index": i, "Category": c} for i, c in profiles]})


def test_network_private_three_cases():
    assert winsetup.network_private(run=FakeRun(net(5, (5, "Private")))) is True
    assert winsetup.network_private(run=FakeRun(net(5, (5, "DomainAuthenticated")))) is True
    assert winsetup.network_private(run=FakeRun(net(5, (5, "Public")))) is False
    for out in [(1, ""), (0, ""), (0, "깨진 글"), net(None)]:
        assert winsetup.network_private(run=FakeRun(out)) is None, out


def test_network_private_looks_at_lan_interface_only():
    # 이 PC 12/18: 이더넷 (5) Public · Tailscale (2) Private → 기기가 붙는 쪽은 이더넷
    assert winsetup.network_private(run=FakeRun(net(5, (5, "Public"), (2, "Private")))) is False
    # 와이파이 Private · 가상 어댑터 Public → 참
    assert winsetup.network_private(run=FakeRun(net(7, (7, "Private"), (30, "Public")))) is True


def test_network_private_without_lan_index_uses_all():
    assert winsetup.network_private(run=FakeRun(net(None, (5, "Public"), (2, "Private")))) is False
    assert winsetup.network_private(run=FakeRun(net(None, (5, "Private")))) is True


def test_network_private_command():
    r = FakeRun(net(5, (5, "Private")))
    winsetup.network_private(run=r)
    c = cmd(r.calls[0])
    assert "Get-NetConnectionProfile" in c and "NetworkCategory" in c and "ConvertTo-Json" in c


# ---- 절전 ----

def test_sleep_ok_parse():
    r = FakeRun((0, POWERCFG % ("0x00000000", "0x00000384")))
    assert winsetup.sleep_ok(run=r) is True                             # AC 0 = 절전 안 함
    assert r.calls[0][0].lower().endswith("powercfg.exe")
    assert r.calls[0][1:] == ["/query", "SCHEME_CURRENT", "SUB_SLEEP", "STANDBYIDLE"]
    assert winsetup.sleep_ok(run=FakeRun((0, POWERCFG % ("0x00000708", "0x00000000")))) is False
    for out in [(1, ""), (0, "0x00000000"), (0, "글만")]:
        assert winsetup.sleep_ok(run=FakeRun(out)) is None, out


# ---- 자동 시작 ----

def test_startup_lnk_under_appdata(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert winsetup.startup_lnk() == (tmp_path / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
                                      / "Hermes brain.lnk")


def test_autostart_add_and_remove(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    lnk = winsetup.startup_lnk()
    r = FakeRun(on_call=lambda a: lnk.write_bytes(b"lnk"))             # 진짜 WScript.Shell 대신 파일만 만듦
    assert winsetup.autostart_ok() is False
    pyw, work = tmp_path / "venv" / "pythonw.exe", tmp_path / "it's"
    assert winsetup.autostart_add(pyw, work, run=r) is True
    assert winsetup.autostart_ok() is True
    c = cmd(r.calls[0])
    assert "WScript.Shell" in c and "CreateShortcut" in c and ".Save()" in c
    assert str(lnk) in c and str(pyw) in c
    assert "'-I -m hermes run'" in c                                 # 격리 모드 (현재 폴더 · PYTHONPATH 무시)
    assert "'%s'" % str(work).replace("'", "''") in c                 # 작은따옴표는 두 번
    winsetup.autostart_remove()
    assert winsetup.autostart_ok() is False
    winsetup.autostart_remove()                                         # 없어도 괜찮음


def test_autostart_add_false_when_no_file(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert winsetup.autostart_add(tmp_path / "pythonw.exe", tmp_path, run=FakeRun((1, ""))) is False


def test_pythonw_next_to_python():
    assert winsetup.PYTHONW.name.lower() == "pythonw.exe"


# ---- 기본 실행기 ----

def test_call_no_window_and_utf8(monkeypatch):
    seen = {}

    class P:
        returncode, stdout = 0, '[{"a":"이더넷"}]'.encode("utf-8")

    def fake(args, **kw):
        seen["args"], seen["kw"] = args, kw
        return P()

    monkeypatch.setattr(winsetup.subprocess, "run", fake)
    assert winsetup.call(["x"]) == (0, '[{"a":"이더넷"}]')
    assert seen["kw"]["creationflags"] & getattr(subprocess, "CREATE_NO_WINDOW", 0) == \
        getattr(subprocess, "CREATE_NO_WINDOW", 0)
    assert seen["kw"]["stdin"] is subprocess.DEVNULL


def test_call_failure_is_minus_one(monkeypatch):
    def boom(args, **kw):
        raise OSError("없음")

    monkeypatch.setattr(winsetup.subprocess, "run", boom)
    assert winsetup.call(["x"]) == (-1, "")


def test_ps_args_shape():
    a = winsetup.ps_args("Get-Date")
    assert a[0].lower().endswith("powershell.exe")
    assert "-NoProfile" in a and "-Command" in a
    assert a[-1].endswith("Get-Date") and "UTF8" in a[-1]              # 출력은 UTF-8 로


def test_q_doubles_all_single_quotes():
    # PowerShell 은 ' 말고 ‘ ’ ‚ ‛ 도 작은따옴표로 봄 → 모두 두 번
    assert winsetup.q("a'b") == "'a''b'"
    assert winsetup.q("a\u2019b\u2018c") == "'a\u2019\u2019b\u2018\u2018c'"
    assert winsetup.q("\u201a\u201b") == "'\u201a\u201a\u201b\u201b'"
    assert winsetup.q(r"C:\x y") == r"'C:\x y'"
