import socket

from hermes import mdns


def test_host_name(monkeypatch):
    monkeypatch.setattr(mdns.socket, "gethostname", lambda: "My_PC.Local-01")
    assert mdns.host_name() == "hermes-mypclocal-01"
    monkeypatch.setattr(mdns.socket, "gethostname", lambda: "A" * 80)
    assert mdns.host_name() == "hermes-" + "a" * 33              # 40 자
    monkeypatch.setattr(mdns.socket, "gethostname", lambda: "내컴")
    assert mdns.host_name() == "hermes"                         # 남는 게 없으면 끝 - 를 뗌


class FakeZC:
    made = []

    def __init__(self, interfaces=None):
        self.interfaces = interfaces
        self.calls = []
        FakeZC.made.append(self)

    def register_service(self, info):
        self.calls.append(("register", info))

    def unregister_service(self, info):
        self.calls.append(("unregister", info))

    def close(self):
        self.calls.append(("close",))


def test_advertise_and_stop():
    FakeZC.made.clear()
    h = mdns.advertise("hermes-pc", "192.0.2.10", 47620, "FP43", zc_cls=FakeZC)
    zc = FakeZC.made[0]
    assert zc.interfaces == ["192.0.2.10"]
    kind, info = zc.calls[0]
    assert kind == "register"
    assert info.type == "_hermes._tcp.local."
    assert info.name == "hermes-pc._hermes._tcp.local."
    assert info.addresses == [socket.inet_aton("192.0.2.10")]
    assert info.port == 47620
    assert info.properties == {b"v": b"1", b"fp": b"FP43"}
    assert info.server == "hermes-pc.local."
    mdns.stop(h)
    assert zc.calls[1:] == [("unregister", info), ("close",)]
