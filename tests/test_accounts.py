import json
import logging
import os

from hermes import accounts
from hermes.config import Config

EXE = r"C:\tools\claude.exe"
SECRET = "tok-secret-value-123"
FAKE_JSON = json.dumps({"loggedIn": True, "authMethod": "claude.ai", "email": "work@example.com",
                        "subscriptionType": "team", "loginExpiresAt": "2027-01-01T00:00:00.000Z",
                        "orgName": "Example Org", "planTier": "team"}, indent=1)


def login(d):
    d.mkdir(parents=True, exist_ok=True)
    (d / ".credentials.json").write_text("{}", encoding="utf-8")       # 가짜 로그인 파일 (내용 안 읽음)
    return d


class FakeRun:
    def __init__(self, outs):
        self.outs, self.calls = dict(outs), []

    def __call__(self, args, cwd, env, timeout, cancel):
        self.calls.append({"args": args, "cwd": cwd, "env": env, "timeout": timeout})
        out = self.outs.get(env["CLAUDE_CONFIG_DIR"], (0, FAKE_JSON, ""))
        if callable(out):
            out = out(args)
        if isinstance(out, BaseException):
            raise out
        return out


def test_scan_finds_login_folders_only(tmp_path):
    login(tmp_path / ".claude")
    login(tmp_path / ".claude-work")
    (tmp_path / ".claude-empty").mkdir()                              # 로그인 파일 없음
    (tmp_path / ".claude.json").write_text("{}", encoding="utf-8")    # 폴더 아님
    login(tmp_path / "other")
    assert accounts.scan(tmp_path) == [tmp_path / ".claude", tmp_path / ".claude-work"]
    assert accounts.scan(tmp_path / "없음") == []


def test_parse_status_json_and_text():
    assert accounts.parse_status(FAKE_JSON) == {"email": "work@example.com", "plan": "team", "expires": 1798761600}
    d = json.loads(FAKE_JSON)
    d.update(loginExpiresAt=None, subscriptionType="max")
    assert accounts.parse_status(json.dumps(d)) == {"email": "work@example.com", "plan": "max", "expires": None}
    d.update(loginExpiresAt=1798761600000)                            # 밀리초 숫자도
    assert accounts.parse_status(json.dumps(d))["expires"] == 1798761600
    assert accounts.parse_status(json.dumps({"loggedIn": False, "email": "x@example.com"})) == \
        {"email": None, "plan": None, "expires": None, "out": True}      # 로그인 파일은 있어도 클로드가 「안 됨」
    assert accounts.parse_status("경고\n" + json.dumps(d))["email"] == "work@example.com"
    assert accounts.parse_status("Login method: Claude account\nEmail: side@example.com\n") == \
        {"email": "side@example.com", "plan": None, "expires": None}
    d.update(email="not an email", subscriptionType="x" * 80, loginExpiresAt="언제")
    assert accounts.parse_status(json.dumps(d)) == {"email": None, "plan": None, "expires": None}
    assert accounts.parse_status("") is None and accounts.parse_status("error: unknown option") is None


def test_check_env_and_args(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", SECRET)
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET)
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://example.com")
    monkeypatch.setenv("KEEP_ME", "1")
    d = login(tmp_path / ".claude-work")
    run = FakeRun({})
    assert accounts.check(d, EXE, run) == {"email": "work@example.com", "plan": "team", "expires": 1798761600}
    c = run.calls[0]
    assert c["args"] == [EXE, "auth", "status", "--json"] and c["timeout"] == accounts.STATUS_S
    assert c["env"]["CLAUDE_CONFIG_DIR"] == str(d) and c["env"]["KEEP_ME"] == "1"
    assert not any(k == "CLAUDE_CODE_OAUTH_TOKEN" or k.startswith("ANTHROPIC_") for k in c["env"])
    assert os.environ["CLAUDE_CODE_OAUTH_TOKEN"] == SECRET                # 뇌 자신의 환경은 그대로


def test_check_falls_back_to_plain_status(tmp_path):
    d = login(tmp_path / ".claude-old")
    run = FakeRun({str(d): lambda args: (1, "", "error: unknown option '--json'") if "--json" in args
                   else (0, "Email: old@example.com\n", "")})
    assert accounts.check(d, EXE, run) == {"email": "old@example.com", "plan": None, "expires": None}
    assert [c["args"][3:] for c in run.calls] == [["--json"], []]


def test_check_failures_never_raise_or_leak(tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    d = login(tmp_path / ".claude-x")
    none = {"email": None, "plan": None, "expires": None}
    assert accounts.check(d, None, FakeRun({})) == none                      # claude 없음 = 안 부름
    run = FakeRun({str(d): (-1, "", "시간 초과")})
    assert accounts.check(d, EXE, run) == none and len(run.calls) == 1      # 시간 초과면 또 안 부름
    assert accounts.check(d, EXE, FakeRun({str(d): RuntimeError(SECRET)})) == none
    assert accounts.check(d, EXE, FakeRun({str(d): (1, SECRET, SECRET)})) == none
    assert SECRET not in caplog.text


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def make(tmp_path, run, **kw):
    return accounts.Accounts(home=tmp_path, exe=lambda: EXE, run=run, spawn=lambda f: f(), **kw)


def test_found_cached_and_refreshed(tmp_path):
    login(tmp_path / ".claude")
    login(tmp_path / ".claude-work")
    run, clk = FakeRun({}), Clock()
    a = make(tmp_path, run, clock=clk)
    got = a.found()
    assert got["busy"] is False
    assert got["found"] == [
        {"dir": str(tmp_path / ".claude"), "label": ".claude", "email": "work@example.com", "plan": "team",
         "expires": 1798761600},
        {"dir": str(tmp_path / ".claude-work"), "label": ".claude-work", "email": "work@example.com", "plan": "team",
         "expires": 1798761600}]
    a.found()
    a.peek()
    assert len(run.calls) == 2                                               # 30 초 안 = 캐시
    clk.t += accounts.TTL_S
    a.peek()
    assert len(run.calls) == 2                                               # peek (웹 상태) 은 다시 안 봄
    a.found()
    assert len(run.calls) == 4
    a.found(again=True)
    assert len(run.calls) == 6
    assert a.info(str(tmp_path / ".claude-work"))["plan"] == "team"
    assert a.info(str(tmp_path / ".claude-work").upper() if os.name == "nt" else str(tmp_path / ".claude-work"))
    assert a.info(str(tmp_path / ".claude-none")) is None


def test_logged_out_login_file_left_behind(tmp_path):
    """로그인 파일은 남았는데 풀린 계정 (1.6.13): out() = 참 · 목록 모양은 그대로 · 다시 로그인하면 웹 상태만 봐도 풀림."""
    main, work = login(tmp_path / ".claude"), login(tmp_path / ".claude-work")
    bye = json.dumps({"loggedIn": False, "authMethod": "none", "loginExpiresAt": None})
    run, clk = FakeRun({str(work): (1, bye, "")}), Clock()
    a = make(tmp_path, run, clock=clk)
    assert a.out(work) is False                                              # 아직 안 봄 = 모름
    a.peek()
    assert a.out(work) is True and a.out(main) is False
    assert all(set(x) == {"dir", "label", "email", "plan", "expires"} for x in a.found()["found"])
    n = len(run.calls)
    a.peek()
    assert len(run.calls) == n
    run.outs.clear()                                                         # /login 함
    clk.t += accounts.TTL_S
    a.peek()                                                                 # 풀린 계정이 있는 동안 = 30 초마다 다시
    assert a.out(work) is False
    n = len(run.calls)
    clk.t += accounts.TTL_S
    a.peek()
    assert len(run.calls) == n                                               # 다 괜찮으면 = 자주 안 봄
    run.outs[str(work)] = (1, bye, "")
    clk.t += accounts.PEEK_S
    a.peek()                                                                 # 켜 둔 동안 풀린 것도 알아챔
    assert a.out(work) is True
    run.outs[str(work)] = (-1, "", "시간 초과")                              # 못 물어봄 = 풀렸다고 안 함
    a.found(again=True)
    assert a.out(work) is False


def test_found_runs_in_background(tmp_path):
    login(tmp_path / ".claude")
    jobs = []
    a = accounts.Accounts(home=tmp_path, exe=lambda: EXE, run=FakeRun({}), spawn=jobs.append)
    assert a.peek() == {"found": [], "busy": True}
    assert a.found(again=True)["busy"] is True and len(jobs) == 1           # 도는 중엔 또 안 띄움
    jobs[0]()
    assert a.peek()["busy"] is False and len(a.peek()["found"]) == 1


def test_found_includes_configured_dirs_outside_home(tmp_path):
    out = login(tmp_path / "elsewhere" / "acct")
    login(tmp_path / "home" / ".claude")
    a = accounts.Accounts(home=tmp_path / "home", exe=lambda: EXE, run=FakeRun({}), spawn=lambda f: f(),
                          extra=lambda: [str(out), str(tmp_path / "home" / ".claude"), str(tmp_path / "gone")])
    assert [x["label"] for x in a.found()["found"]] == [".claude", "acct"]


def test_account_keys_and_next_key(tmp_path):
    c = Config(tmp_path / "config.json")
    for k in ("claude2", "claude5", "claude1", "claude02", "claudeX"):
        c.set_agent(k, on=True, name="n", dir="C:\\x")
    c.set_agent("claude7", on=True)                                         # 폴더 없음 = 계정 아님
    assert accounts.account_keys(c) == ["claude2", "claude5"]
    assert accounts.next_key(c) == "claude3"
    assert accounts.next_key(c, used=lambda k: k in ("claude3", "claude4")) == "claude6"   # 옛 자료 폴더는 피함
