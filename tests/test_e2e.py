import http.client
import json
import ssl

from hermes import cli, gate
from hermes.config import Config
from tests.helpers import wait_until


def test_device_flow_with_echo(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_DATA", str(tmp_path))
    c = Config()
    c.set_agent("echo", on=True)
    c.set_agent("claude", on=False)
    c.set_agent("gemini", on=False)
    c.set("new_agent", "echo")
    token = gate.init(tmp_path / "gate", "127.0.0.1", 0)
    c.set("web_port", 0)                                  # PC 안 문도 임시 포트
    brain, srv = cli.start(c, host="127.0.0.1", port=0)
    ctx = ssl.create_default_context(cafile=str(tmp_path / "gate" / "cert.pem"))
    ctx.check_hostname = False

    def call(method, path, body=None):
        con = http.client.HTTPSConnection("127.0.0.1", srv.server_address[1], context=ctx, timeout=10)
        con.request(method, path, body=json.dumps(body).encode() if body is not None else None,
                    headers={"X-Hermes-Token": token, "Content-Type": "application/json"})
        r = con.getresponse()
        out = json.loads(r.read() or b"null")
        con.close()
        return r.status, out

    try:
        assert call("GET", "/api/settings") == (200, {})
        assert call("GET", "/api/state?dev=1&on=1&idle=0")[1]["sessions"] == []
        assert call("POST", "/api/new", {"text": "안녕"}) == (200, {"ok": True, "error": None})
        row = wait_until(lambda: next((r for r in call("GET", "/api/state")[1]["sessions"] if r["state"] == "done"), None))
        assert row["id"].startswith("echo:") and row["text"] == "따라 말하기: 안녕"
        st, d = call("GET", "/api/session?id=%s&n=1" % row["id"])
        assert st == 200 and d["feed"][0]["me"] == "안녕"
        assert call("POST", "/api/tell", {"sid": row["id"], "text": "또"})[1]["how"] == "sent"
        wait_until(lambda: len(call("GET", "/api/session?id=%s&n=5" % row["id"])[1]["feed"]) == 2)
        assert call("POST", "/api/stop", {"id": row["id"]})[0] == 400
        assert call("POST", "/api/settings", {"pins": [row["id"]]})[0] == 200
        assert call("GET", "/api/settings")[1] == {"pins": [row["id"]]}
    finally:
        cli.stop(srv)


def test_cli_doctor_runs(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("HERMES_DATA", str(tmp_path))
    monkeypatch.setattr(cli, "winsetup", None)                       # 시험에선 PowerShell 안 부름
    assert cli.main(["doctor"]) in (0, 1)
    out = capsys.readouterr().out
    assert "짝 맞춘 기기" in out


def test_cli_gate_init_hides_token(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("HERMES_DATA", str(tmp_path))
    assert cli.main(["gate-init"]) == 0
    out = capsys.readouterr().out
    nvs = (tmp_path / "gate" / "device_nvs.csv").read_text(encoding="utf-8")
    token = [l for l in nvs.splitlines() if l.startswith("token,")][0].split(",", 3)[3]
    assert token not in out and "device_nvs.csv" in out


def test_lone_surrogate_does_not_poison_brain(tmp_path, monkeypatch):
    # 짝 없는 대리 문자로 새 세션 → 세션이 「작업 중」 에 안 갇히고 /api/state 도 계속 200
    monkeypatch.setenv("HERMES_DATA", str(tmp_path))
    c = Config()
    c.set_agent("echo", on=True)
    c.set_agent("claude", on=False)
    c.set_agent("gemini", on=False)
    c.set("new_agent", "echo")
    token = gate.init(tmp_path / "gate", "127.0.0.1", 0)
    c.set("web_port", 0)                                  # PC 안 문도 임시 포트
    brain, srv = cli.start(c, host="127.0.0.1", port=0)
    ctx = ssl.create_default_context(cafile=str(tmp_path / "gate" / "cert.pem"))
    ctx.check_hostname = False

    def call(method, path, raw=None):
        con = http.client.HTTPSConnection("127.0.0.1", srv.server_address[1], context=ctx, timeout=10)
        con.request(method, path, body=raw, headers={"X-Hermes-Token": token, "Content-Type": "application/json"})
        r = con.getresponse()
        out = r.read()
        con.close()
        return r.status, (json.loads(out) if out else None)

    try:
        assert call("POST", "/api/new", b'{"text": "hi \\ud83d"}')[0] == 200
        row = wait_until(lambda: next((r for r in call("GET", "/api/state")[1]["sessions"] if r["state"] == "done"), None))
        assert row["text"] == "따라 말하기: hi \ufffd"
        assert call("GET", "/api/state")[0] == 200
        assert call("POST", "/api/settings", b'{"zoom": NaN}')[0] == 400
        assert call("GET", "/api/settings") == (200, {})
    finally:
        cli.stop(srv)


def test_permit_and_pairing_through_gate(tmp_path, monkeypatch):
    """가짜 기기: 허락 물음이 기기 줄에 뜨고 → 답하면 풀림 · 새 짝 키로 붙고 → 끊으면 403."""
    import threading
    from hermes import pair
    monkeypatch.setenv("HERMES_DATA", str(tmp_path))
    c = Config()
    c.set_agent("echo", on=True)
    c.set_agent("claude", on=False)
    c.set_agent("gemini", on=False)
    c.set("new_agent", "echo")
    c.set("web_port", 0)
    gdir = tmp_path / "gate"
    token = gate.init(gdir, "127.0.0.1", 0)
    brain, srv = cli.start(c, host="127.0.0.1", port=0)
    ctx = ssl.create_default_context(cafile=str(gdir / "cert.pem"))
    ctx.check_hostname = False

    def call(method, path, body=None, tok=token):
        con = http.client.HTTPSConnection("127.0.0.1", srv.server_address[1], context=ctx, timeout=10)
        con.request(method, path, body=json.dumps(body).encode() if body is not None else None,
                    headers={"X-Hermes-Token": tok, "Content-Type": "application/json"})
        r = con.getresponse()
        out = json.loads(r.read() or b"null")
        con.close()
        return r.status, out

    def ask_in_back(sid, tool, inp):
        got = {}
        t = threading.Thread(target=lambda: got.update(brain.permits.ask(sid, tool, inp)), daemon=True)
        t.start()
        return t, got

    def question_row():
        return next((r for r in call("GET", "/api/state")[1]["sessions"] if r["state"] == "question"), None)

    try:
        assert call("POST", "/api/new", {"text": "안녕"})[0] == 200
        sid = wait_until(lambda: next((r["id"] for r in call("GET", "/api/state")[1]["sessions"]
                                       if r["state"] == "done"), None))
        # 허용
        t, got = ask_in_back(sid, "Bash", {"command": "dir", "description": "목록 보기"})
        row = wait_until(question_row)
        req = row["req"]
        assert row["id"] == sid and req["kind"] == "perm" and req["tool"] == "Bash"
        assert req["desc"] == "dir" and req["why"] == "목록 보기"
        assert req["always"] == "" and gate.ok_id(req["id"])           # Bash = 「항상」 단추 없음
        assert call("POST", "/api/answer", {"id": req["id"], "behavior": "allow"}) == (200, {"ok": True, "error": None})
        t.join(5)
        assert got == {"behavior": "allow", "updatedInput": {"command": "dir", "description": "목록 보기"}}
        assert question_row() is None
        # 거절 · 이미 끝난 물음
        t, got = ask_in_back(sid, "Write", {"file_path": "a.txt", "content": "x"})
        req = wait_until(question_row)["req"]
        assert req["always"] == "Write"
        assert call("POST", "/api/answer", {"id": req["id"], "behavior": "deny"})[0] == 200
        t.join(5)
        assert got["behavior"] == "deny"
        assert call("POST", "/api/answer", {"id": req["id"], "behavior": "allow"})[0] == 409
        # 짝 추가 · 끊기 (재시작 없이)
        t2 = pair.add(gdir, "폰2")
        assert call("GET", "/api/settings", tok=t2)[0] == 200
        assert pair.remove(gdir, "폰2")
        assert wait_until(lambda: call("GET", "/api/settings", tok=t2)[0] == 403)
        assert call("GET", "/api/settings")[0] == 200                       # 다른 기기는 그대로
    finally:
        cli.stop(srv)


def test_web_key_open_and_allow_all_in_memory(tmp_path, monkeypatch, capsys):
    """뇌가 켤 때 web.key → hermes open 이 키 주소로 엶 → 쿠키 → 「다 허용」 은 메모리에만 (설정 파일 값 무시)."""
    monkeypatch.setenv("HERMES_DATA", str(tmp_path))
    c = Config()
    c.set_agent("echo", on=True)
    c.set_agent("claude", on=False)
    c.set_agent("gemini", on=False)
    c.set("web_port", 0)
    c.set("allow_all", True)                              # 옛 설정에 남은 값 = 무시돼야 함
    gate.init(tmp_path / "gate", "127.0.0.1", 0)
    brain, srv = cli.start(c, host="127.0.0.1", port=0)
    wport = srv.closers[0].server_address[1]

    def web(method, path, body=None, cookie=None):
        con = http.client.HTTPConnection("127.0.0.1", wport, timeout=10)
        h = {"X-Hermes-Web": "1", "Content-Type": "application/json", "Origin": "http://127.0.0.1:%d" % wport}
        if cookie:
            h["Cookie"] = cookie
        con.request(method, path, body=json.dumps(body).encode() if body is not None else None, headers=h)
        r = con.getresponse()
        r.read()
        con.close()
        return r.status, r.getheader("Set-Cookie")

    try:
        assert brain.permits.auto() is False
        key = (tmp_path / "web.key").read_text(encoding="utf-8")
        assert len(key) >= 40
        c.set("web_port", wport)
        opened = []
        monkeypatch.setattr(cli.webbrowser, "open", opened.append)
        assert cli.main(["open"]) == 0
        assert opened == ["http://127.0.0.1:%d/open?k=%s" % (wport, key)]
        assert key not in capsys.readouterr().out                     # 키 든 주소는 화면에 안 찍음
        assert cli.main(["open", "--url"]) == 0                       # 폰용: 달라고 할 때만 찍고 브라우저는 안 엶
        assert len(opened) == 1
        assert ("http://127.0.0.1:%d/open?k=%s" % (wport, key)) in capsys.readouterr().out
        code, setc = web("GET", "/open?k=" + key)
        assert code == 303
        cookie = setc.split(";")[0]
        assert web("POST", "/api/web/allow_all", {"on": True})[0] == 401      # 머리말만으로는 못 켬
        assert brain.permits.auto() is False
        before = c.path.read_bytes()
        assert web("POST", "/api/web/allow_all", {"on": True}, cookie)[0] == 200
        assert brain.permits.auto() is True
        assert brain.permits.ask("echo:x", "Bash", {"command": "dir"})["behavior"] == "allow"
        assert c.path.read_bytes() == before                           # 설정 파일은 그대로
    finally:
        cli.stop(srv)
    c.set("web_port", 0)
    brain2, srv2 = cli.start(c, host="127.0.0.1", port=0)              # 1.3.1: 뇌를 다시 켜도 웹 키 그대로 (폰 링크 유지)
    try:
        assert (tmp_path / "web.key").read_text(encoding="utf-8") == key
    finally:
        cli.stop(srv2)


def test_start_wires_added_claude_account(tmp_path, monkeypatch):
    """웹앱 계정 더하기 → 진짜 클로드 어댑터 (그 폴더 · 그 key 의 허락 도구) 가 뇌에 붙고 웹 상태 · doctor 에 보임."""
    from pathlib import Path
    from hermes import accounts
    monkeypatch.setenv("HERMES_DATA", str(tmp_path / "data"))
    home = tmp_path / "home"
    work = home / ".claude-work"
    work.mkdir(parents=True)
    (work / ".credentials.json").write_text("{}", encoding="utf-8")         # 가짜 로그인 파일
    monkeypatch.setattr(accounts.Path, "home", lambda: home)                 # 진짜 홈 · 진짜 claude 안 부름
    monkeypatch.setattr(cli, "winsetup", None)                               # doctor 가 PowerShell 안 부름
    monkeypatch.setattr(accounts, "check", lambda d, exe, run=None: {"email": "work@example.com", "plan": "team",
                                                                      "expires": None})
    c = Config()
    for k in ("claude", "gemini"):
        c.set_agent(k, on=False)
    c.set("web_port", 0)
    gate.init(tmp_path / "data" / "gate", "127.0.0.1", 0)
    brain, srv = cli.start(c, host="127.0.0.1", port=0)
    web = srv.closers[0].web
    try:
        assert wait_until(lambda: web.accounts_list()["found"])[0]["label"] == ".claude-work"   # 뒤 스레드로 찾음
        code, d = web.account_add({"dir": str(work), "name": "회사"})
        assert (code, d["key"]) == (200, "claude2")
        a = brain.agents["claude2"]
        assert (a.kind, a.name, a.claude_dir(), a.env()["CLAUDE_CONFIG_DIR"]) == ("claude", "회사", work, str(work))
        p = a.permit("abc")
        assert json.loads(Path(p).read_text(encoding="utf-8"))["mcpServers"]["hermes"]["env"]["HERMES_SID"] == "claude2:abc"
        st = web.state()
        assert [(x["key"], x["account"]["email"] if x["account"] else None) for x in st["agents"]][:2] == \
            [("claude", None), ("claude2", "work@example.com")]
        assert any(t.startswith("claude2:") for _, t in srv.closers[0].web._c("doctor"))
        assert cli.build_agents(Config())[1].key == "claude2"                  # 다시 켜도 설정에서 붙음
    finally:
        cli.stop(srv)
