import http.client
import json
import threading

import pytest

from hermes import local
from hermes.permit import Permits
from tests.helpers import wait_until

KEY = "k-test-123"
SID = "claude:11111111-2222-3333-4444-555555555555"


@pytest.fixture
def srv():
    p = Permits()
    s = local.serve(p, "127.0.0.1", 0, KEY)
    port = s.server_address[1]

    def call(method, path, body=None, key=KEY, raw=None, timeout=10):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
        h = {"Content-Type": "application/json"}
        if key is not None:
            h["X-Hermes-Local"] = key
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        c.request(method, path, body=data, headers=h)
        r = c.getresponse()
        out = r.status, json.loads(r.read() or b"{}")
        c.close()
        return out

    yield p, call
    s.shutdown()
    s.server_close()


def test_permit_allow_roundtrip(srv):
    p, call = srv
    got = {}
    inp = {"command": "ls", "description": "목록"}
    th = threading.Thread(target=lambda: got.__setitem__("r", call(
        "POST", "/permit", {"id": SID, "tool_name": "Bash", "input": inp})), daemon=True)
    th.start()
    req = wait_until(lambda: p.pending(SID))
    assert req["desc"] == "ls"
    assert p.answer(SID, "allow") is None
    th.join(10)
    assert got["r"] == (200, {"behavior": "allow", "updatedInput": inp})


def test_wrong_key_403(srv):
    p, call = srv
    assert call("POST", "/permit", {"id": SID, "tool_name": "Bash", "input": {}}, key="nope")[0] == 403
    assert call("POST", "/permit", {"id": SID, "tool_name": "Bash", "input": {}}, key=None)[0] == 403
    assert p.pending(SID) is None


def test_bad_body_400(srv):
    p, call = srv
    assert call("POST", "/permit", raw=b"not json")[0] == 400
    assert call("POST", "/permit", raw=b"[1, 2]")[0] == 400
    assert call("POST", "/permit", {"id": "../x", "tool_name": "Bash", "input": {}})[0] == 400
    assert call("POST", "/permit", {"id": SID, "tool_name": "Bash", "input": "ls"})[0] == 400
    assert call("POST", "/permit", raw=b'{"id": "' + b"x" * (300 * 1024) + b'"}')[0] == 400
    assert p.pending(SID) is None


def test_cut_flag_passes_to_permits(srv):
    # permit_mcp 가 원본을 잘라 보냈다는 표시 (cut) → 단추 없음
    p, call = srv
    th = threading.Thread(target=lambda: call("POST", "/permit", {"id": SID, "tool_name": "Write",
                                                                  "input": {"file_path": "a.txt"}, "cut": True}),
                          daemon=True)
    th.start()
    req = wait_until(lambda: p.pending(SID))
    assert req["always"] == "" and req["tool"] == "Write"
    p.answer(SID, "deny")
    th.join(10)


def test_bad_cut_400(srv):
    p, call = srv
    assert call("POST", "/permit", {"id": SID, "tool_name": "Write", "input": {}, "cut": "yes"})[0] == 400
    assert p.pending(SID) is None


def test_unknown_path_404(srv):
    _, call = srv
    assert call("POST", "/nope", {"id": SID})[0] == 404
    assert call("GET", "/permit")[0] == 404


def test_no_web_paths_without_web(srv):
    # web 을 안 넘기면 웹앱 경로도 키를 보고 404 (예전 그대로)
    _, call = srv
    assert call("GET", "/")[0] == 404
    assert call("GET", "/api/web/state")[0] == 404
    assert call("GET", "/open?k=x")[0] == 404
    assert call("GET", "/", key=None)[0] == 403


def test_not_loopback_403(srv, monkeypatch):
    # 보낸 쪽이 127.0.0.1 · ::1 가 아니면 403 (시험은 「이 PC 안」 목록을 바꿔 흉내)
    p, call = srv
    monkeypatch.setattr(local, "LOOPBACK", ("10.9.9.9",))
    assert call("POST", "/permit", {"id": SID, "tool_name": "Bash", "input": {}})[0] == 403
    assert p.pending(SID) is None


def test_close_does_not_wait_for_open_question():
    # 답을 기다리는 요청이 있어도 server_close 가 5 분을 안 기다림
    import time
    p = Permits()
    s = local.serve(p, "127.0.0.1", 0, KEY)
    port = s.server_address[1]

    def go():
        try:
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            c.request("POST", "/permit", body=json.dumps({"id": SID, "tool_name": "Bash", "input": {}}),
                      headers={"X-Hermes-Local": KEY})
            c.getresponse().read()
        except OSError:
            pass

    threading.Thread(target=go, daemon=True).start()
    wait_until(lambda: p.pending(SID))
    t0 = time.monotonic()
    s.shutdown()
    s.server_close()
    assert time.monotonic() - t0 < 3
    p.answer(SID, "deny")
