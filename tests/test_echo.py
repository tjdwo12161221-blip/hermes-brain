from hermes.agents.echo import EchoAgent
from tests.helpers import wait_until


def test_echo_roundtrip(tmp_path):
    a = EchoAgent(tmp_path / "s.json")
    assert a.status() == ("ready", "")
    sid, err = a.tell(None, "안녕", files=["C:/x/사진.jpg"])
    assert err is None
    wait_until(lambda: a.sessions()[0]["state"] == "done")
    assert a.sessions()[0]["text"] == "따라 말하기: 안녕\n[첨부] 사진.jpg"
    assert a.detail(sid)["feed"][0]["me"] == "안녕"


def test_echo_delay_can_stop(tmp_path):
    a = EchoAgent(tmp_path / "s.json", delay=5)
    sid, _ = a.tell(None, "길게")
    wait_until(lambda: a.sessions()[0]["state"] == "working")
    assert a.stop(sid) is None
    wait_until(lambda: a.sessions()[0]["state"] == "stalled")
