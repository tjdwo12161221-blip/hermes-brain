"""1.6.8: PC 주소가 바뀌면 기기 문이 따라감 · 공용 네트워크 표시."""
import json
import ssl
import types
import urllib.request

from hermes import gate, webapp
from hermes.config import Config
from tests.test_gate import FakeBrain


def _ping(port, ip):
    ctx = ssl.create_default_context()
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
    try:
        urllib.request.urlopen("https://%s:%d/nope" % (ip, port), context=ctx, timeout=3)
    except urllib.error.HTTPError as e:
        return e.code
    except OSError:
        return None
    return 200


def test_rebind_moves_listener(tmp_path):
    gate.ensure_keys(tmp_path / "g")
    s = gate.serve(FakeBrain(), tmp_path / "g", "127.0.0.1", 0)
    try:
        port = s.server_address[1]
        assert _ping(port, "127.0.0.1") is not None
        s.rebind("127.0.0.2")
        assert s.server_address == ("127.0.0.2", port)
        assert _ping(port, "127.0.0.2") is not None            # 새 주소에서 받음
        assert _ping(port, "127.0.0.1") is None                # 옛 주소는 닫힘
        s.rebind("127.0.0.2")                                  # 같은 주소 = 아무 일 없음
        assert _ping(port, "127.0.0.2") is not None
    finally:
        s.shutdown()
        s.server_close()


def test_rebind_failure_keeps_old(tmp_path):
    gate.ensure_keys(tmp_path / "g")
    s = gate.serve(FakeBrain(), tmp_path / "g", "127.0.0.1", 0)
    try:
        port = s.server_address[1]
        try:
            s.rebind("192.0.2.77")                             # 이 PC 에 없는 주소
            assert False
        except OSError:
            pass
        assert s.server_address == ("127.0.0.1", port) and _ping(port, "127.0.0.1") is not None
    finally:
        s.shutdown()
        s.server_close()


def test_lan_step_needs_two_same_reads():
    moves, told = [], []
    srv = types.SimpleNamespace(server_address=("10.0.0.5", 1))
    srv.rebind = lambda ip: (moves.append(ip), setattr(srv, "server_address", (ip, 1)))
    step = lambda seen, ip: gate.lan_step(srv, seen, ip, told.append)
    assert step(None, "10.0.0.5") is None and not moves       # 그대로
    assert step(None, "127.0.0.1") is None and not moves      # 와이파이 끊김 = 기다림
    assert step(None, "10.0.0.9") == "10.0.0.9" and not moves  # 처음 본 새 주소 = 한 번 더 봄
    assert step("10.0.0.9", "10.0.0.8") == "10.0.0.8" and not moves
    assert step("10.0.0.8", "10.0.0.8") is None
    assert moves == ["10.0.0.8"] and told == ["10.0.0.8"]


def test_lan_step_bind_error_retries():
    srv = types.SimpleNamespace(server_address=("10.0.0.5", 1))

    def bad(ip):
        raise OSError("안 됨")
    srv.rebind = bad
    assert gate.lan_step(srv, "10.0.0.8", "10.0.0.8") == "10.0.0.8"   # 다음에 다시


def _web(tmp_path, net):
    cfg = Config(tmp_path / "c.json")
    brain = types.SimpleNamespace(agents={}, sessions=lambda: [])
    w = webapp.Web(brain, cfg, tmp_path / "g", types.SimpleNamespace(net=lambda: net), spawn=lambda f: f())
    w._run_doctor()
    return w


def test_net_flag_and_open(tmp_path):
    assert _web(tmp_path, False)._net is False                 # 공용
    assert _web(tmp_path, True)._net is True
    assert _web(tmp_path, None)._net is None                   # 못 읽음 = 경고 안 띄움
    w = _web(tmp_path, False)
    got = []
    w.opener = got.append
    assert w.net_open({}) == (200, {"ok": True}) and got == ["ms-settings:network"]
    w.opener = None
    assert w.net_open({})[0] == 409
    assert "net_open" in webapp.POSTS
