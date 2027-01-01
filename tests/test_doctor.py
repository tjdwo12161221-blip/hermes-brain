import socket
from pathlib import Path

from hermes import pair, setup
from hermes.agents.base import Agent
from hermes.config import Config, cmd


class A(Agent):
    def __init__(self, key, st, hi=(True, "안녕")):
        self.key, self.label, self._st, self._hi = key, key, st, hi
        self.hello_calls = 0

    def status(self):
        return self._st

    def hello(self):
        self.hello_calls += 1
        return self._hi


def texts(lines):
    return [t for _, t in lines]


def test_report_lines(tmp_path):
    c = Config(tmp_path / "config.json")
    c.set_agent("aa", on=True)
    c.set_agent("bb", on=True)
    c.set_agent("cc", on=False)
    agents = [A("aa", ("ready", "")), A("bb", ("logged_out", "PC 터미널에서 agy login")), A("cc", ("ready", ""))]
    lines = setup.doctor(c, agents, gdir=tmp_path / "gate", data=tmp_path, port_check=lambda h, p: True)
    t = texts(lines)
    assert any("짝 맞춘 기기 없음" in x and "실물 기기" in x for x in t)
    assert (True, "aa: 준비됨") in lines
    assert (False, "bb: PC 터미널에서 agy login") in lines
    assert not any(x.startswith("cc") for x in t)                     # 꺼 둔 AI 는 안 봄
    assert agents[0].hello_calls == 0                                 # --hello 없으면 구독 안 씀


def test_hello_only_ready_ones(tmp_path):
    c = Config(tmp_path / "config.json")
    c.set_agent("aa", on=True)
    c.set_agent("bb", on=True)
    a, b = A("aa", ("ready", "")), A("bb", ("missing", "없음"))
    pair.add(tmp_path / "gate", "폰")
    lines = setup.doctor(c, [a, b], hello=True, gdir=tmp_path / "gate", data=tmp_path, port_check=lambda h, p: True)
    assert a.hello_calls == 1 and b.hello_calls == 0
    assert (True, "aa: 안녕 시험 → 안녕") in lines
    assert (True, "짝 맞춘 기기 1 대") in lines


def test_port_busy_line(tmp_path):
    c = Config(tmp_path / "config.json")
    lines = setup.doctor(c, [], gdir=tmp_path / "g", data=tmp_path, port_check=lambda h, p: False)
    assert any("47620" in t and "쓰는 중" in t for _, t in lines)


class Ws:
    """가짜 winsetup: 상태값을 정해 두고 부른 것을 모음 (진짜 PowerShell 안 부름)."""
    PYTHONW = Path("C:/venv/Scripts/pythonw.exe")

    def __init__(self, fw=True, net=True, auto=True, sleep=True):
        self.fw, self.net, self.auto, self.sleep = fw, net, auto, sleep
        self.calls = []

    def firewall_ok(self, port):
        self.calls.append(("firewall_ok", port))
        return self.fw

    def firewall_add(self, port):
        self.calls.append(("firewall_add", port))
        self.fw = True
        return True

    def network_private(self):
        return self.net

    def autostart_ok(self):
        return self.auto

    def autostart_add(self, pythonw, workdir):
        self.calls.append(("autostart_add", pythonw, workdir))
        self.auto = True
        return True

    def sleep_ok(self):
        return self.sleep


FW_BAD = "방화벽 규칙 없음 → PowerShell 에서 " + cmd("setup")
NET_BAD = "공용 네트워크라 기기 문이 막혀요 → 윈도우 설정 · 네트워크 · 연결된 네트워크 속성에서 「개인 네트워크」 로"
AUTO_BAD = "로그온 때 자동으로 안 켜짐 → PowerShell 에서 " + cmd("setup")
SLEEP_BAD = "전원 연결 중 절전으로 들어감 → 전원 설정에서 절전 안 함"
LAN_BAD = "같은 와이파이에서 기기 문이 안 열려요 (Collo 가 켜져 있나요?)"
FREE = lambda h, p: True                                              # 진짜 포트 안 잡음


def doc(tmp_path, **kw):
    c = Config(tmp_path / "config.json")
    return setup.doctor(c, [], gdir=tmp_path / "g", data=tmp_path, port_check=lambda h, p: True, **kw)


def test_pc_lines_bad(tmp_path):
    ws = Ws(fw=False, net=False, auto=False, sleep=False)
    lines = doc(tmp_path, ws=ws)
    for t in (FW_BAD, NET_BAD, AUTO_BAD, SLEEP_BAD):
        assert (False, t) in lines, t
    assert ("firewall_ok", 47620) in ws.calls                         # 기기 문 포트로 봄


def test_pc_lines_good(tmp_path):
    lines = doc(tmp_path, ws=Ws())
    t = texts(lines)
    assert not any(x in t for x in (FW_BAD, NET_BAD, AUTO_BAD, SLEEP_BAD))
    assert all(ok for ok, _ in lines[2:])                             # 짝 줄 다음은 다 OK
    assert len(lines) >= 6                                            # 자료 · 짝 + PC 4 줄


def test_pc_lines_unknown(tmp_path):
    lines = doc(tmp_path, ws=Ws(net=None, sleep=None))
    assert (False, "네트워크 종류를 못 읽었어요") in lines
    assert (False, "절전 설정을 못 읽었어요") in lines


def test_no_ws_no_pc_lines(tmp_path):
    t = texts(doc(tmp_path))
    assert not any("방화벽" in x or "네트워크" in x or "자동" in x or "절전" in x for x in t)


def test_lan_open_and_closed(tmp_path):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(1)
    port = s.getsockname()[1]
    try:
        lines = doc(tmp_path, lan=("127.0.0.1", port))
        assert (True, "기기 문 열림 127.0.0.1:%s" % port) in lines
    finally:
        s.close()
    lines = doc(tmp_path, lan=("127.0.0.1", port))                   # 닫힌 뒤
    assert (False, LAN_BAD) in lines


def test_setup_adds_only_missing(tmp_path):
    c = Config(tmp_path / "config.json")
    ws = Ws(fw=False, auto=False)
    lines = setup.setup(c, [], tmp_path / "g", tmp_path, ws=ws, port_check=FREE)
    assert ("firewall_add", 47620) in ws.calls
    assert ("autostart_add", Ws.PYTHONW, tmp_path) in ws.calls
    t = texts(lines)
    assert FW_BAD not in t and AUTO_BAD not in t                      # 끝에 doctor 결과

    ws = Ws(fw=True, auto=False)
    setup.setup(c, [], tmp_path / "g", tmp_path, ws=ws, port_check=FREE)
    assert not any(x[0] == "firewall_add" for x in ws.calls)
    assert any(x[0] == "autostart_add" for x in ws.calls)

    ws = Ws()
    setup.setup(c, [], tmp_path / "g", tmp_path, ws=ws, port_check=FREE)
    assert not any(x[0].endswith("_add") for x in ws.calls)


def test_setup_default_ws_is_winsetup():
    import inspect
    from hermes import winsetup
    assert inspect.signature(setup.setup).parameters["ws"].default is winsetup
    assert inspect.signature(setup.doctor).parameters["ws"].default is None


def test_port_free_real():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(1)
    port = s.getsockname()[1]
    try:
        assert setup.port_free("127.0.0.1", port) is False
    finally:
        s.close()
    assert setup.port_free("127.0.0.1", port) is True


BUSY = lambda h, p: False                                             # 포트를 누가 씀


def lan_stub(monkeypatch, opened):
    seen = []

    def fake(ip, port, timeout=3):
        seen.append((ip, port))
        return opened

    monkeypatch.setattr(setup, "lan_open", fake)
    return seen


def test_brain_on_port_line_ok(tmp_path, monkeypatch):
    # 뇌가 켜짐 = 포트 씀 + 기기 문 열림 → 포트 줄도 OK, doctor 전체 OK (종료 코드 0)
    seen = lan_stub(monkeypatch, True)
    pair.add(tmp_path / "g", "폰")
    c = Config(tmp_path / "config.json")
    lines = setup.doctor(c, [], gdir=tmp_path / "g", data=tmp_path, port_check=BUSY, ws=Ws(),
                         lan=("192.0.2.5", 47620))
    assert (True, "Collo 켜져 있음 (포트 47620)") in lines
    assert (True, "기기 문 열림 192.0.2.5:47620") in lines
    assert not any("쓰는 중" in t for t in texts(lines))
    assert all(ok for ok, _ in lines)
    assert seen == [("192.0.2.5", 47620)]                             # 접속 시험은 한 번만


def test_port_busy_but_gate_closed(tmp_path, monkeypatch):
    # 다른 것이 포트를 씀 (기기 문은 안 열림) → 지금처럼 !!
    lan_stub(monkeypatch, False)
    c = Config(tmp_path / "config.json")
    lines = setup.doctor(c, [], gdir=tmp_path / "g", data=tmp_path, port_check=BUSY, lan=("192.0.2.5", 47620))
    assert (False, "포트 47620 를 쓰는 중 (Collo 가 켜져 있으면 정상)") in lines
    assert (False, LAN_BAD) in lines
    assert not any("Collo 켜져 있음" in t for t in texts(lines))


def test_brain_off_no_port_line(tmp_path, monkeypatch):
    # 뇌 꺼짐 = 포트 비어 있음 → 포트 줄 없음, lan 줄은 실패
    lan_stub(monkeypatch, False)
    c = Config(tmp_path / "config.json")
    lines = setup.doctor(c, [], gdir=tmp_path / "g", data=tmp_path, port_check=FREE, lan=("192.0.2.5", 47620))
    assert not any("포트" in t for t in texts(lines))
    assert (False, LAN_BAD) in lines


def test_doctor_broken_gate_json_not_moved(tmp_path):
    # doctor 는 확인만: 깨진 gate.json 을 옮기지 않고 깨졌다고 알림
    g = tmp_path / "g"
    g.mkdir()
    (g / "gate.json").write_text("{broken", encoding="utf-8")
    lines = doc(tmp_path)
    assert any(not ok and "gate.json 이 깨졌어요" in t for ok, t in lines)
    assert (g / "gate.json").read_text(encoding="utf-8") == "{broken"
    assert not list(g.glob("gate.json.bad-*"))
