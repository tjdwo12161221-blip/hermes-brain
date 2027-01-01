"""앱에서 클로드 로그인 (1.6.14). 가짜 claude = 진짜 프로세스 (같은 글을 찍고 코드를 기다림)."""
import json
import logging
import os
import sys
import threading
import time
from pathlib import Path

import pytest

from hermes import accounts, signin
from .test_webapp import FIXTURE, add_work, app, fake_status  # noqa: F401  (app = 시험 웹앱)

GOOD, WRONG = "good-code-1234#state-5678", "wrong-code-1234#state-5678"
URL = "https://claude.ai/oauth/authorize?code=true&client_id=x&state=abc"
FAKE = r'''
import json, os, sys, time
d = os.environ.get("CLAUDE_CONFIG_DIR") or os.environ["FAKE_HOME"]
open(os.environ["FAKE_LOG"], "a", encoding="utf-8").write(json.dumps({"args": sys.argv[1:], "dir": os.environ.get("CLAUDE_CONFIG_DIR"),
    "browser": os.environ.get("BROWSER"), "tok": [k for k in os.environ if k == "CLAUDE_CODE_OAUTH_TOKEN" or k.startswith("ANTHROPIC_")]}) + "\n")
mode = os.environ.get("FAKE_MODE", "")
if mode == "old":
    print("error: unknown command 'auth'"); sys.exit(1)
print("Opening browser to sign in")
print("If the browser didn't open, visit:")
print("https://evil.example/claude.ai/x" if mode == "evil" else "%s")
sys.stdout.write("Paste code here if prompted > "); sys.stdout.flush()
code = sys.stdin.readline().strip()
if mode == "slow":
    time.sleep(60)
if code == "%s":
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, ".credentials.json"), "w").write("{}")
    print("Login successful."); sys.exit(0)
print("Couldn't log in: That code wasn't accepted."); sys.exit(1)
''' % (URL, GOOD)


@pytest.fixture
def fake(tmp_path, monkeypatch):
    f, log = tmp_path / "fake_claude.py", tmp_path / "calls.txt"
    f.write_text(FAKE, encoding="utf-8")
    monkeypatch.setenv("FAKE_LOG", str(log))
    monkeypatch.setenv("FAKE_HOME", str(tmp_path / "plain"))
    made = []

    def make(**k):
        s = signin.SignIn(cmd=lambda: [sys.executable, str(f)], **k)
        made.append(s)
        return s
    make.calls = lambda: [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
    yield make
    for s in made:
        s.stop()


def gone(pid, s=5):
    """프로세스가 끝났나 (조금 기다림)."""
    t = time.time() + s
    while time.time() < t:
        if pid.poll() is not None:
            return True
        time.sleep(0.05)
    return False


def env(d):
    return accounts.login_env(d)


def test_address_then_code_logs_in(fake, tmp_path):
    s, d = fake(), tmp_path / ".claude-2"
    d.mkdir()
    assert s.state() is None
    assert s.start(d, env(d), key="claude2", name="회사") == URL
    assert s.state() == {"key": "claude2", "name": "회사", "url": URL}
    assert s.send(" good-code-1234\n#state-5678 ") == ("ok", {"key": "claude2", "name": "회사", "dir": d})   # 붙이며 섞인 빈칸 · 줄바꿈
    assert (d / ".credentials.json").is_file() and s.state() is None
    c = fake.calls()[0]
    assert c["args"] == ["auth", "login", "--claudeai"] and c["dir"] == str(d) and c["tok"] == []
    assert c["browser"] and "chrome" not in c["browser"].lower()       # PC 에 브라우저를 멋대로 안 띄움


def test_wrong_code_ends_it(fake, tmp_path):
    s, d = fake(), tmp_path / ".claude-work"
    accounts_file = d / ".credentials.json"
    d.mkdir()
    accounts_file.write_text('{"keep": 1}', encoding="utf-8")
    s.start(d, env(d), key="claude2")
    assert s.send(WRONG)[0] == "bad" and s.state() is None
    assert accounts_file.read_text(encoding="utf-8") == '{"keep": 1}'   # 있던 로그인은 그대로
    assert s.send(GOOD) == ("gone", None)                               # 끝난 로그인에 또 넣음


@pytest.mark.parametrize("bad", ["", "   ", "짧음", "abc", "a b\x00c-long-enough", "x" * 3000, "--help; rm -rf"])
def test_odd_code_is_not_sent(fake, tmp_path, bad):
    s, d = fake(), tmp_path / ".claude-2"
    d.mkdir()
    s.start(d, env(d))
    assert s.send(bad)[0] == "shape" and s.state() is not None          # 로그인은 그대로 기다림
    assert s.send(GOOD)[0] == "ok"


def test_new_folder_removed_when_given_up(fake, tmp_path):
    for how in ("stop", "bad"):
        s, d = fake(), tmp_path / ".claude-3"
        d.mkdir()
        s.start(d, env(d), made=True)
        (d / "x.json").write_text("{}", encoding="utf-8")
        p = s._cur.p
        s.stop() if how == "stop" else s.send(WRONG)
        assert gone(p) and not d.exists() and s.state() is None
    d = tmp_path / ".claude-work"
    d.mkdir()
    s = fake()
    s.start(d, env(d))                                                   # 있던 폴더는 안 지움
    s.stop()
    assert d.is_dir()


def test_second_start_replaces_first(fake, tmp_path):
    s, a, b = fake(), tmp_path / ".claude-2", tmp_path / ".claude-3"
    a.mkdir(), b.mkdir()
    s.start(a, env(a), made=True)
    p = s._cur.p
    s.start(b, env(b), made=True, name="둘째")
    assert gone(p) and not a.exists() and s.state()["name"] == "둘째"


def test_gives_up_by_itself(fake, tmp_path):
    s, d = fake(login_s=1.0), tmp_path / ".claude-2"
    d.mkdir()
    s.start(d, env(d), made=True)
    p = s._cur.p
    assert gone(p) and not d.exists() and s.state() is None


def test_no_address(fake, tmp_path, monkeypatch):
    for mode in ("old", "evil"):                                         # 옛 판 claude · 클로드 것이 아닌 주소
        monkeypatch.setenv("FAKE_MODE", mode)
        s, d = fake(url_s=1.5), tmp_path / ".claude-2"
        d.mkdir()
        assert s.start(d, env(d), made=True) is None
        assert s.state() is None and not d.exists()
    s = signin.SignIn(cmd=lambda: None)                                  # claude 가 없음
    d.mkdir()
    assert s.start(d, env(d), made=True) is None and not d.exists()
    s = signin.SignIn(cmd=lambda: [str(tmp_path / "none.exe")])
    d.mkdir()
    assert s.start(d, env(d), made=True) is None and not d.exists()


def test_slow_code_gives_up(fake, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_MODE", "slow")
    s, d = fake(code_s=1.0), tmp_path / ".claude-2"
    d.mkdir()
    s.start(d, env(d))
    p, got = s._cur.p, []
    th = threading.Thread(target=lambda: got.append(s.send(GOOD)[0]))
    th.start()
    time.sleep(0.4)
    assert s.send(GOOD)[0] == "busy"                                     # 두 번 누름
    th.join(8)
    assert got == ["slow"] and gone(p) and s.state() is None


def test_code_and_address_not_logged(fake, tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    s, d = fake(), tmp_path / ".claude-2"
    d.mkdir()
    s.start(d, env(d))
    s.send(WRONG)
    s.start(d, env(d))
    s.send(GOOD)
    assert "code-1234" not in caplog.text and "oauth/authorize" not in caplog.text


def test_login_env(tmp_path, monkeypatch):
    for k in ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL"):
        monkeypatch.setenv(k, "secret")
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    e = accounts.login_env(tmp_path / ".claude-2")
    assert e["CLAUDE_CONFIG_DIR"] == str(tmp_path / ".claude-2")
    assert not [k for k in e if k == "CLAUDE_CODE_OAUTH_TOKEN" or k.startswith("ANTHROPIC_")]
    assert "CLAUDE_CONFIG_DIR" not in accounts.login_env(Path.home() / ".claude")   # 기본 계정 = 클로드가 평소 쓰는 자리
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "cfg"))
    assert accounts.login_env(tmp_path / "cfg")["CLAUDE_CONFIG_DIR"] == str(tmp_path / "cfg")


def test_new_dir(tmp_path):
    a = accounts.Accounts(home=tmp_path, exe=lambda: "x", run=fake_status, spawn=lambda f: f())
    (tmp_path / ".claude-2").mkdir()
    d = a.new_dir()
    assert d == tmp_path / ".claude-3" and d.is_dir()                    # 있는 폴더는 안 씀 · 새로 만듦
    assert a.new_dir() == tmp_path / ".claude-4"


def test_note_updates_cache_now(tmp_path):
    d = tmp_path / ".claude-2"
    d.mkdir()
    (d / ".credentials.json").write_text("{}", encoding="utf-8")
    jobs, during = [], []

    def run(*x):
        if during:
            during.pop()()                                               # 확인하는 사이에 로그인이 끝남
        return 1, json.dumps({"loggedIn": False}), ""
    a = accounts.Accounts(home=tmp_path, exe=lambda: "x", spawn=jobs.append, run=run)
    a.peek()
    jobs.pop()()
    assert a.out(d)
    a._at = None
    a.peek()
    during.append(lambda: a.note(d, {"email": "new@example.com", "plan": "max", "expires": None}))
    jobs.pop()()
    assert not a.out(d) and a.info(d)["email"] == "new@example.com"      # 옛 결과가 안 덮음
    a.peek()
    assert len(jobs) == 1                                                # 곧 다시 확인


# ── 웹앱 ──
@pytest.fixture
def web(app, fake):  # noqa: F811
    app.web.signin = fake()
    return app


def post(a, name, body, want=200):
    code, d = a.jcall("POST", "/api/web/" + name, body)
    assert code == want, (code, d)
    return d


def emails(monkeypatch, app, **by):  # noqa: F811
    def st(args, cwd, e, timeout, cancel):
        n = Path(e["CLAUDE_CONFIG_DIR"]).name
        return (0, json.dumps({"loggedIn": True, "email": by[n], "subscriptionType": "max"}), "") if n in by \
            else fake_status(args, cwd, e, timeout, cancel)
    monkeypatch.setattr(app.web.accts, "run", st)


def test_web_login_again(web, monkeypatch):
    add_work(web)
    emails(monkeypatch, web, **{".claude-work": "other@example.com"})
    d = post(web, "login_start", {"key": "claude2"})
    assert d == {"ok": True, "login": {"key": "claude2", "name": "회사", "url": URL}}
    assert web.jcall("GET", "/api/web/state")[1]["login"] == d["login"]   # 폰이 화면을 다시 읽어도 이어짐
    assert post(web, "login_code", {"code": GOOD}) == \
        {"ok": True, "key": "claude2", "email": "other@example.com", "plan": "max", "same": None}
    st = web.jcall("GET", "/api/web/state")[1]
    assert st["login"] is None
    assert next(a for a in st["agents"] if a["key"] == "claude2")["account"]["email"] == "other@example.com"


def test_web_says_same_account(web, monkeypatch):
    """회사 자리에 메인 계정으로 로그인됨 (브라우저에 메인이 로그인돼 있어서) → 그렇다고 말함."""
    add_work(web)
    web.jcall("GET", "/api/web/accounts")
    emails(monkeypatch, web, **{".claude-work": "MAIN@example.com"})
    post(web, "login_start", {"key": "claude2"})
    assert post(web, "login_code", {"code": GOOD})["same"] == "메인"


def test_web_new_account(web, monkeypatch):
    emails(monkeypatch, web, **{".claude-2": "new@example.com"})
    d = post(web, "login_start", {"name": "  새   계정 "})
    assert d["login"]["key"] == "" and d["login"]["name"] == "새 계정" and (web.home / ".claude-2").is_dir()
    got = post(web, "login_code", {"code": GOOD})
    assert got["key"] == "claude2" and got["email"] == "new@example.com"
    assert web.cfg.agent("claude2") == dict(web.cfg.agent("claude2"), on=True, name="새 계정", dir=str(web.home / ".claude-2"))
    a = next(a for a in web.jcall("GET", "/api/web/state")[1]["agents"] if a["key"] == "claude2")
    assert a["on"] and a["name"] == "새 계정" and a["account"]["auth"] == "login" and a["account"]["email"] == "new@example.com"


def test_web_new_account_default_name_and_stop(web):
    d = post(web, "login_start", {})
    assert d["login"]["name"] == "계정 2"
    assert post(web, "login_stop", {}) == {"ok": True}
    assert not (web.home / ".claude-2").exists() and "claude2" not in web.brain.agents
    assert post(web, "login_stop", {}) == {"ok": True}                   # 없어도 됨


def test_web_login_errors(web, monkeypatch):
    for body in ({"key": "gemini"}, {"key": "claude9"}, {"key": "echo"}):
        post(web, "login_start", body, 404)
    for body in ({"key": 3}, {"name": 3}, {"name": "가" * 21}):
        post(web, "login_start", body, 400)
    assert "다시" in post(web, "login_code", {"code": GOOD}, 409)["error"]
    post(web, "login_code", {"code": 3}, 400)
    post(web, "login_start", {"key": "claude"})
    assert "코드" in post(web, "login_code", {"code": "짧"}, 400)["error"]
    assert web.web.signin.state()
    assert "코드" in post(web, "login_code", {"code": WRONG}, 400)["error"]
    monkeypatch.setenv("FAKE_MODE", "old")
    web.web.signin.url_s = 1.5
    assert post(web, "login_start", {"key": "claude"}, 502)["error"]


def test_web_login_needs_key_and_origin(web):
    for n, b in (("login_start", {"key": "claude"}), ("login_code", {"code": GOOD}), ("login_stop", {})):
        assert web.call("POST", "/api/web/" + n, b, cookie=None)[0] == 401
        assert web.call("POST", "/api/web/" + n, b, origin="http://evil.example")[0] == 403
    assert web.web.signin.state() is None


def test_web_shapes_match_fixture(web):
    d = post(web, "login_start", {"key": "claude"})
    assert set(d) == set(FIXTURE["POST /api/web/login_start"]) and set(d["login"]) == set(FIXTURE["POST /api/web/login_start"]["login"])
    assert set(post(web, "login_code", {"code": GOOD})) == set(FIXTURE["POST /api/web/login_code"])
