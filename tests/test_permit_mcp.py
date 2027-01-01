import http.server
import json
import os
import queue
import socket
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from hermes import local, permit_mcp

ROOT = Path(__file__).resolve().parent.parent
KEY = "k-mcp-test"
SID = "claude:11111111-2222-3333-4444-555555555555"


class FakePermits:
    def __init__(self, res):
        self.res, self.calls = res, []

    def ask(self, sid, tool, inp, cut=False):
        self.calls.append((sid, tool, inp, cut))
        return self.res


class Mcp:
    """python -m hermes.permit_mcp 를 진짜 하위 프로세스로. 한 줄 = 메시지 하나."""

    def __init__(self, url):
        env = dict(os.environ, HERMES_LOCAL_URL=url, HERMES_LOCAL_KEY=KEY, HERMES_SID=SID, PYTHONPATH=str(ROOT))
        env.pop("PYTHONIOENCODING", None)            # 콘솔 인코딩에 기대지 않는지
        self.p = subprocess.Popen([sys.executable, "-m", "hermes.permit_mcp"], cwd=str(ROOT), env=env,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.q = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.p.stdout:
            self.q.put(line)

    def send(self, msg):
        self.p.stdin.write((json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8"))
        self.p.stdin.flush()

    def recv(self, timeout=20):
        raw = self.q.get(timeout=timeout)
        return json.loads(raw.decode("utf-8"))      # UTF-8 로 써야 함

    def close(self):
        try:
            self.p.stdin.close()
            self.p.wait(10)
        except Exception:
            self.p.kill()


@pytest.fixture
def mcp_on():
    perms = FakePermits({"behavior": "allow", "updatedInput": {"command": "ls", "note": "한글"}})
    s = local.serve(perms, "127.0.0.1", 0, KEY)
    m = Mcp("http://127.0.0.1:%d" % s.server_address[1])
    yield perms, m
    m.close()
    s.shutdown()
    s.server_close()


def call_permit(m, i=3, inp=None, tool="Bash"):
    m.send({"jsonrpc": "2.0", "id": i, "method": "tools/call",
            "params": {"name": "permit", "arguments": {"tool_name": tool, "input": inp or {"command": "ls"},
                                                        "tool_use_id": "toolu_1"}}})
    return m.recv()


def test_initialize_list_call_allow(mcp_on):
    perms, m = mcp_on
    m.send({"jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}})
    r = m.recv()
    assert r["id"] == 1 and r["result"]["protocolVersion"] == "2025-03-26"
    assert r["result"]["capabilities"] == {"tools": {}}
    assert r["result"]["serverInfo"] == {"name": "hermes", "version": "2"}
    m.send({"jsonrpc": "2.0", "method": "notifications/initialized"})          # 답 없음
    m.send({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    r = m.recv()
    assert r["id"] == 2                                                          # 알림에는 답이 안 옴
    tool, rd = r["result"]["tools"]                                             # 1.6.0: 답장 준비 도구도
    assert rd["name"] == "reply_draft" and rd["inputSchema"]["required"] == ["src", "msg_id", "text"]
    assert tool["name"] == "permit" and tool["description"] == "Hermes 기기에 허락을 물음"
    sch = tool["inputSchema"]
    assert sch["properties"]["tool_name"]["type"] == "string" and sch["properties"]["input"]["type"] == "object"
    assert sch["properties"]["tool_use_id"]["type"] == "string"
    assert sch["required"] == ["tool_name", "input"]
    r = call_permit(m, 3, {"command": "ls", "description": "목록"})
    assert r["id"] == 3
    (c,) = r["result"]["content"]
    assert c["type"] == "text"
    # 허용 = 허락 도구가 가진 원본 입력을 그대로 돌려줌 (뇌가 준 updatedInput 이 아니라)
    assert json.loads(c["text"]) == {"behavior": "allow", "updatedInput": {"command": "ls", "description": "목록"}}
    assert perms.calls == [(SID, "Bash", {"command": "ls", "description": "목록"}, False)]


def test_initialize_default_version(mcp_on):
    _, m = mcp_on
    m.send({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert m.recv()["result"]["protocolVersion"] == "2025-06-18"


def test_brain_off_denies():
    with socket.socket() as s:                       # 비어 있는 포트를 잡았다 놓음 = 아무도 안 듣는 주소
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    m = Mcp("http://127.0.0.1:%d" % port)
    try:
        r = call_permit(m)
        d = json.loads(r["result"]["content"][0]["text"])
        assert d == {"behavior": "deny", "message": "PC 의 Collo 와 연결이 안 돼 거절했어요"}
    finally:
        m.close()


def test_wrong_key_denies(mcp_on, monkeypatch):
    perms, _ = mcp_on
    s = local.serve(perms, "127.0.0.1", 0, "other-key")
    m = Mcp("http://127.0.0.1:%d" % s.server_address[1])
    try:
        d = json.loads(call_permit(m)["result"]["content"][0]["text"])
        assert d["behavior"] == "deny"
    finally:
        m.close()
        s.shutdown()
        s.server_close()


def test_unknown_method_and_ping(mcp_on):
    _, m = mcp_on
    m.send({"jsonrpc": "2.0", "id": 7, "method": "resources/list"})
    r = m.recv()
    assert r["id"] == 7 and r["error"]["code"] == -32601
    m.send({"jsonrpc": "2.0", "id": 8, "method": "ping"})
    assert m.recv() == {"jsonrpc": "2.0", "id": 8, "result": {}}
    m.send({"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "nope", "arguments": {}}})
    r = m.recv()
    assert r["id"] == 9 and r["error"]["code"] == -32602


def test_ping_answered_while_permit_waits():
    # 허락을 기다리는 동안에도 다른 메시지에 답함
    go = threading.Event()

    class Slow(FakePermits):
        def ask(self, sid, tool, inp, cut=False):
            go.wait(20)
            return {"behavior": "deny", "message": "x"}

    s = local.serve(Slow(None), "127.0.0.1", 0, KEY)
    m = Mcp("http://127.0.0.1:%d" % s.server_address[1])
    try:
        m.send({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                "params": {"name": "permit", "arguments": {"tool_name": "Bash", "input": {}}}})
        m.send({"jsonrpc": "2.0", "id": 2, "method": "ping"})
        assert m.recv()["id"] == 2
        go.set()
        assert m.recv()["id"] == 1
    finally:
        go.set()
        m.close()
        s.shutdown()
        s.server_close()


def test_big_input_sends_display_fields_only(mcp_on):
    # 256 KB 넘는 입력도 표시 칸만 보내서 물음이 뜸 · 허용이면 원본 입력 그대로
    perms, m = mcp_on
    inp = {"file_path": "big.txt", "content": "가" * 200000, "description": "큰 파일 쓰기"}
    r = call_permit(m, 4, inp, tool="Write")
    d = json.loads(r["result"]["content"][0]["text"])
    assert d == {"behavior": "allow", "updatedInput": inp}
    assert perms.calls == [(SID, "Write", {"file_path": "big.txt", "description": "큰 파일 쓰기",
                                           "_what": ["새 파일 · 1 줄", "+ " + "가" * 77 + "…"]}, False)]


def test_long_command_sent_head_and_tail(mcp_on):
    perms, m = mcp_on
    cmd = "h" * 3000 + "m" * 5000 + "t" * 3000
    r = call_permit(m, 5, {"command": cmd})
    assert json.loads(r["result"]["content"][0]["text"])["updatedInput"] == {"command": cmd}
    (sid, tool, got, cut), = perms.calls
    assert tool == "Bash" and cut is True
    assert got["command"] == "h" * 1000 + " " + "t" * 999                 # 2000 자 = 앞 · 끝


def test_body_is_utf8_not_escaped():
    # 몸통은 UTF-8 그대로 (\uXXXX 로 부풀리지 않음) · 짝 없는 대리 문자도 안 죽음
    seen = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append(self.rfile.read(int(self.headers["Content-Length"])))
            body = b'{"behavior": "deny", "message": "x"}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    s = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.handle_request, daemon=True).start()
    try:
        env = {"HERMES_LOCAL_URL": "http://127.0.0.1:%d" % s.server_address[1], "HERMES_LOCAL_KEY": KEY,
               "HERMES_SID": SID}
        d = permit_mcp.ask_brain({"tool_name": "Bash", "input": {"command": "echo 한글 \ud83d"}}, env)
    finally:
        s.server_close()
    assert d == {"behavior": "deny", "message": "x"}
    (raw,) = seen
    assert "한글".encode("utf-8") in raw and b"\\u" not in raw
    assert json.loads(raw.decode("utf-8"))["input"] == {"command": "echo 한글 \ufffd"}
