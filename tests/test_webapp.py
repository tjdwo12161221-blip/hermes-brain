import http.client
import json
import time
import logging
import types
from pathlib import Path

import pytest

from hermes import accounts, consent, local, pair, webapp
from hermes.colors import Colors
from hermes.config import Config
from hermes.permit import Permits
from hermes.titles import Titles

KEY = "k-test-123"
WEB_KEY = "w-test-key-456"
PW = "pw-secret-Home-5G-123"
CSP = "default-src 'self'; img-src 'self' data:; media-src 'self' blob:; style-src 'self'; script-src 'self'; frame-ancestors 'none'"


class FakeAgent:
    def __init__(self, key, label, st=("ready", "")):
        self.key, self.label, self.st = key, label, st


class FakeClaude(FakeAgent):
    kind = "claude"

    def __init__(self, key="claude", cdir=None, name="", sid="11111111-2222-3333-4444-555555555555"):
        super().__init__(key, "클로드 코드")
        self.picks, self.limit, self.ok, self.sid = [], None, True, sid
        self.cdir, self.name = cdir, name

    def claude_dir(self):
        return self.cdir

    def auth(self):
        return "login" if self.cdir and (self.cdir / ".credentials.json").is_file() else "none"

    def history(self, limit=40):
        self.limit = limit
        return [{"id": self.sid, "title": "로그인 화면 고치기",
                 "cwd": "C:\\work\\shop-app", "mtime": 1700000000, "picked": False, "state": "done", "extra": 1}]

    def pick(self, sid, on=True):
        if sid == "bad-id":
            raise ValueError("세션 id 가 이상해요")
        self.picks.append((sid, on))
        return self.ok


class FakeBrain:
    def __init__(self, agents, titles=None, colors=None):
        self.agents = {a.key: a for a in agents}
        self.titles, self.colors = titles, colors

    def status(self, key):
        return self.agents[key].st

    def add_agent(self, a):
        self.agents = dict(self.agents, **{a.key: a})

    def drop_agent(self, key):
        self.agents = {k: v for k, v in self.agents.items() if k != key}


class Ctx:
    def __init__(self):
        self.doc_n = 0
        self.seen_map = {"책상": 1700000000}

    def host(self):
        return "192.0.2.10"

    def port(self):
        return 47620

    def mdns(self):
        return "hermes-pc"

    def fingerprint(self):
        return "f" * 43

    def seen(self):
        return self.seen_map

    def fw(self):
        return {"v3": {"ver": "0.9.2", "size": 1458176}, "v1": None}

    def crash_count(self):
        return 2

    def update(self):
        return {"current": "0.1.0", "latest": "0.2.0", "newer": True}

    def doctor(self):
        self.doc_n += 1
        return [(True, "짝 맞춘 기기 1 대"), (False, "전원 연결 중 절전으로 들어감")]


EXE = r"C:\\tools\\claude.exe"
LOGINS = {".claude": ("main@example.com", "max", None),            # 가짜 계정 (claude auth status 흉내)
          ".claude-work": ("work@example.com", "team", "2026-12-31T08:00:00.000Z"),
          ".claude-side": ("side@example.com", "pro", None)}


def fake_status(args, cwd, env, timeout, cancel):
    email, plan, exp = LOGINS[Path(env["CLAUDE_CONFIG_DIR"]).name]
    return 0, json.dumps({"loggedIn": True, "email": email, "subscriptionType": plan, "loginExpiresAt": exp}), ""


def login(d):
    d.mkdir(parents=True, exist_ok=True)
    (d / ".credentials.json").write_text("{}", encoding="utf-8")
    return d


@pytest.fixture
def app(tmp_path):
    cfg = Config(tmp_path / "config.json")
    gdir = tmp_path / "gate"
    home = tmp_path / "home"
    for n in LOGINS:
        login(home / n)
    claude = FakeClaude(cdir=home / ".claude")
    brain = FakeBrain([claude, FakeAgent("gemini", "제미나이", ("off", "동의 필요")), FakeAgent("echo", "따라 말하기")],
                      titles=Titles(tmp_path / "titles.json"), colors=Colors(tmp_path / "colors.json"))
    made = []

    def make(k):
        made.append(k)
        a = cfg.agent(k)
        return FakeClaude(k, cdir=Path(a["dir"]), name=a["name"], sid="22222222-2222-3333-4444-555555555555")
    accts = accounts.Accounts(home=home, exe=lambda: EXE, run=fake_status, spawn=lambda f: f(), make=make,
                              used=lambda k: k == "claude3")         # claude3 = 옛 자료 폴더가 남음
    ctx = Ctx()
    mem = types.SimpleNamespace(allow_all=False)                   # cli.start 처럼 Permits 와 나눠 씀
    w = webapp.Web(brain, cfg, gdir, ctx, spawn=lambda f: f(), key=WEB_KEY, mem=mem, accounts=accts)
    perm = Permits(wait_s=0.2, auto=lambda: mem.allow_all)
    s = local.serve(perm, "127.0.0.1", 0, KEY, web=w)
    port = s.server_address[1]
    origin = "http://127.0.0.1:%d" % port
    good = "hermes_web_%d=%s" % (port, WEB_KEY)

    def call(method, path, body=None, host=None, origin=origin, xweb="1", raw=None, ctype="application/json",
             extra=None, cookie=good):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        h = {}
        if host is not None:
            h["Host"] = host
        if cookie is not None:
            h["Cookie"] = cookie
        if origin is not None:
            h["Origin"] = origin
        if xweb is not None:
            h["X-Hermes-Web"] = xweb
        if ctype is not None and method == "POST":
            h["Content-Type"] = ctype
        h.update(extra or {})
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        c.request(method, path, body=data, headers=h)
        r = c.getresponse()
        out = r.status, dict(r.getheaders()), r.read()
        c.close()
        return out

    def jcall(*a, **k):
        code, _, raw = call(*a, **k)
        return code, json.loads(raw or b"{}")

    ns = type("App", (), {})()
    ns.__dict__.update(call=call, jcall=jcall, cfg=cfg, gdir=gdir, claude=claude, brain=brain, ctx=ctx, web=w,
                       port=port, permits=perm, origin=origin, mem=mem, good=good, home=home, made=made)
    yield ns
    s.shutdown()
    s.server_close()


def test_page_files_and_headers(app):
    code, h, raw = app.call("GET", "/")
    assert code == 200 and h["Content-Type"].startswith("text/html")
    assert b"Collo" in raw and b"/web/app.js" in raw
    assert h["Content-Security-Policy"] == CSP
    assert h["X-Frame-Options"] == "DENY"
    assert h["X-Content-Type-Options"] == "nosniff"
    assert h["Cache-Control"] == "no-store"
    assert not any(k.lower().startswith("access-control-") for k in h)
    code, h, _ = app.call("GET", "/web/app.js")
    assert code == 200 and h["Content-Type"].startswith("text/javascript")
    code, h, _ = app.call("GET", "/web/app.css")
    assert code == 200 and h["Content-Type"].startswith("text/css")
    assert app.call("GET", "/web/style.css")[0] == 404           # 1.1 까지의 파일 (이제 없음)
    code, h, _ = app.call("GET", "/?x=1")
    assert code == 200


def test_page_has_no_inline_or_outside_code():
    # CSP 가 막을 인라인 스크립트 · 스타일 · 바깥 주소 (글꼴 · CDN) 가 화면 파일에 없어야 함.
    # app.js · app.css 는 web-src 빌드 결과 (React) → 실제 CSP 위반 0 건은 tools/check_web.py 로 브라우저에서 확인
    html = (webapp.WEB_DIR / "index.html").read_text(encoding="utf-8")
    assert "<script>" not in html and "style=" not in html and " on" + "click" not in html
    assert "http" not in html
    for n in ("app.css", "device-ui.css"):
        css = (webapp.WEB_DIR / n).read_text(encoding="utf-8")
        assert "@import" not in css and "@font-face" not in css and "url(http" not in css, n
    for n in ("app.js", "device-ui.js"):
        js = (webapp.WEB_DIR / n).read_text(encoding="utf-8")
        assert "eval(" not in js and "new Function(" not in js, n
        for doc in ("https://react.dev/errors/", "https://base-ui.com/production-error"):   # 오류 안내 글 속 주소만
            js = js.replace(doc, "")
        assert "https://" not in js, n                                                       # 바깥 주소로 안 나감


def test_wrong_host_403(app):
    for host in ("evil.example:%d" % app.port, "evil.example", "127.0.0.1", "127.0.0.1:1", "192.0.2.10:%d" % app.port):
        assert app.call("GET", "/", host=host)[0] == 403
        assert app.call("GET", "/api/web/state", host=host)[0] == 403
        assert app.call("POST", "/api/web/allow_all", {"on": True}, host=host)[0] == 403
    assert app.mem.allow_all is False
    code, h, _ = app.call("GET", "/", host="localhost:%d" % app.port)
    assert code == 200
    assert app.call("GET", "/", host="LOCALHOST:%d" % app.port)[0] == 200


def test_post_needs_same_origin(app):
    p = "/api/web/allow_all"
    assert app.call("POST", p, {"on": True}, origin=None)[0] == 403
    assert app.call("POST", p, {"on": True}, origin="http://evil.example")[0] == 403
    assert app.call("POST", p, {"on": True}, origin="null")[0] == 403
    assert app.call("POST", p, {"on": True}, origin="https://127.0.0.1:%d" % app.port)[0] == 403
    assert app.call("POST", p, {"on": True}, origin="http://127.0.0.1:%d.evil.example" % app.port)[0] == 403
    assert app.mem.allow_all is False
    assert app.call("POST", p, {"on": True}, origin="http://localhost:%d" % app.port)[0] == 200


def test_api_needs_web_header(app):
    assert app.call("POST", "/api/web/allow_all", {"on": True}, xweb=None)[0] == 403
    assert app.call("POST", "/api/web/allow_all", {"on": True}, xweb="0")[0] == 403
    assert app.call("GET", "/api/web/state", xweb=None)[0] == 403
    assert app.mem.allow_all is False


def test_no_cors_even_on_preflight(app):
    code, h, _ = app.call("OPTIONS", "/api/web/allow_all",
                          extra={"Access-Control-Request-Method": "POST", "Origin": "http://evil.example"})
    assert code >= 400
    assert not any(k.lower().startswith("access-control-") for k in h)


def test_json_body_only_and_size(app):
    p = "/api/web/allow_all"
    assert app.call("POST", p, raw=b"on=1", ctype="application/x-www-form-urlencoded")[0] == 400
    assert app.call("POST", p, raw=b"on=1", ctype="text/plain")[0] == 400
    assert app.call("POST", p, raw=b"not json")[0] == 400
    assert app.call("POST", p, raw=b"[1]")[0] == 400
    assert app.call("POST", p, raw=b'{"on": NaN}')[0] == 400
    assert app.call("POST", p, raw=b'{"on": true, "x": "' + b"x" * (70 * 1024) + b'"}')[0] == 400
    assert app.mem.allow_all is False


def test_web_path_escape_blocked(app):
    for p in ("/web/../hermes/webapp.py", "/web/..%2fwebapp.py", "/web/%2e%2e/config.py", "/web/index.html",
              "/web/app.js/../style.css", "/web/", "/web/APP.JS", "/web/..\\webapp.py", "/web//etc/passwd"):
        code, _, raw = app.call("GET", p)
        assert code == 404, p
        assert b"import" not in raw
    assert app.call("POST", "/", {})[0] == 404


def test_state_shape(app):
    pair.add(app.gdir, "책상")
    pair.add(app.gdir, "가방")
    added = pair.devices(app.gdir)[0]["added"]
    app.ctx.seen_map = {"책상": added + 5, "가방": None}
    code, d = app.jcall("GET", "/api/web/state")
    assert code == 200
    assert set(d) == {"version", "gate", "agents", "devices", "devices_error", "allow_all", "auto_sessions", "gemini", "fw",
                      "crash_count", "update", "doctor", "device", "new_agent", "stt", "net", "rec_watch", "games", "login", "tg", "mail"}
    assert d["net"] == {"public": False}
    assert d["rec_watch"] == {"on": False, "dir": "", "err": "", "last": None, "to": d["rec_watch"]["to"]}
    assert d["tg"] is None and d["mail"] is None                                  # 연결 없는 뇌 (1.6.0)
    assert d["stt"] == {"key": "", "model": "gemini-flash-latest"}                # 시험 = 키 없음
    assert d["games"]["n"] == 0 and d["games"]["dir"].endswith("games")
    assert d["device"] is (webapp.WEB_DIR / "device.html").is_file()
    assert d["gate"] == {"host": "192.0.2.10", "port": 47620, "mdns": "hermes-pc"}
    assert d["new_agent"] == "claude"
    by = {a["key"]: a for a in d["agents"]}
    assert by["claude"] == {"key": "claude", "kind": "claude", "label": "클로드 코드", "name": "", "on": True,
                            "status": "ready", "fix": "",
                            "account": {"email": "main@example.com", "plan": "max", "expires": None, "auth": "login",
                                        "dir": "기본"}}
    assert by["gemini"]["kind"] == "gemini" and by["gemini"]["account"] is None and by["gemini"]["name"] == ""
    assert by["gemini"]["status"] == "off" and by["gemini"]["fix"] == "동의 필요"
    assert by["echo"]["on"] is False and by["echo"]["status"] == "off"       # 꺼진 AI 는 확인 안 함
    assert [(x["name"], x["seen"]) for x in d["devices"]] == [("책상", added + 5), ("가방", None)]
    assert all(set(x) == {"name", "added", "seen"} for x in d["devices"])
    assert d["devices_error"] is None
    assert d["allow_all"] is False
    assert d["gemini"] == {"on": True, "consent": False, "warning": consent.WARNING}
    assert d["fw"]["v3"]["ver"] == "0.9.2" and d["crash_count"] == 2 and d["update"]["newer"] is True
    assert d["doctor"]["lines"] == [[True, "짝 맞춘 기기 1 대"], [False, "전원 연결 중 절전으로 들어감"]]
    assert d["doctor"]["busy"] is False


def test_state_survives_ctx_error(app):
    def boom():
        raise RuntimeError("x")
    app.ctx.fw = boom
    code, d = app.jcall("GET", "/api/web/state")
    assert code == 200 and d["fw"] == {"v3": None, "v1": None}


def test_doctor_cached_and_recheck(app):
    app.jcall("GET", "/api/web/state")
    app.jcall("GET", "/api/web/state")
    assert app.ctx.doc_n == 1                                      # 처음 한 번 뒤 캐시
    assert app.jcall("POST", "/api/web/recheck", {}) == (200, {"ok": True})
    assert app.ctx.doc_n == 2


def test_doctor_runs_in_background(tmp_path):
    # spawn 이 바로 부르지 않으면 (뒤 스레드) state 는 기다리지 않고 busy 로 답함
    jobs = []
    w = webapp.Web(FakeBrain([FakeClaude()]), Config(tmp_path / "c.json"), tmp_path / "g", Ctx(), spawn=jobs.append)
    assert w.doctor() == {"lines": None, "at": None, "busy": True}
    assert w.doctor(again=True)["busy"] is True and len(jobs) == 1   # 도는 중엔 또 안 띄움
    jobs[0]()
    d = w.doctor()
    assert d["busy"] is False and d["lines"][0] == [True, "짝 맞춘 기기 1 대"] and d["at"]


def test_pair_gives_svg_without_secrets(app, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    got = {}
    real_add, real_qr = pair.add, pair.qr_text

    def spy_add(gdir, name, **kw):
        got["token"] = real_add(gdir, name, **kw)
        return got["token"]

    def spy_qr(*a):
        got["qr"] = a
        return real_qr(*a)
    monkeypatch.setattr(pair, "add", spy_add)
    monkeypatch.setattr(pair, "qr_text", spy_qr)
    code, h, raw = app.call("POST", "/api/web/pair", {"name": "거실", "ssid": "Home-5G", "pw": PW})
    assert code == 200
    d = json.loads(raw)
    assert set(d) == {"svg", "expires_s", "name", "ssid"}
    assert d["svg"].startswith("<svg") and "</svg>" in d["svg"] and d["expires_s"] == 60 and d["name"] == "거실"
    assert got["qr"] == ("hermes-pc", "192.0.2.10", 47620, got["token"], "f" * 43, "Home-5G", PW)
    for secret in (PW, got["token"]):
        assert secret.encode() not in raw
        assert secret not in caplog.text
        for f in app.gdir.rglob("*"):
            assert secret.encode() not in f.read_bytes()
    assert [x.name for x in app.gdir.iterdir()] == ["gate.json"]      # 그림 파일 안 남김
    assert [x["name"] for x in pair.devices(app.gdir)] == ["거실"]
    until = pair.devices(app.gdir)[0]["until"]                       # QR 키는 서버에서도 마감
    assert 0 < until - time.time() <= pair.QR_WAIT_S


def test_pair_default_ssid(app, monkeypatch):
    got = {}
    monkeypatch.setattr(pair, "current_ssid", lambda: "Home-5G")
    monkeypatch.setattr(pair, "qr_text", lambda *a: got.setdefault("a", a) and "HERMES:v=1;;")
    assert app.call("POST", "/api/web/pair", {"name": "가방", "ssid": "", "pw": ""})[0] == 200
    assert got["a"][5:] == ("Home-5G", "")


def test_pair_duplicate_409(app):
    assert app.call("POST", "/api/web/pair", {"name": "책상", "ssid": "Home-5G", "pw": ""})[0] == 200
    assert app.call("POST", "/api/web/pair", {"name": "책상", "ssid": "Home-5G", "pw": ""})[0] == 200   # 아직 못 붙음 = QR 다시 (1.6.12)
    pair.confirm(app.gdir, "책상")
    code, d = app.jcall("POST", "/api/web/pair", {"name": "책상", "ssid": "Home-5G", "pw": ""})
    assert code == 409 and "책상" in d["error"]
    assert app.jcall("POST", "/api/web/pair", {"name": " ", "ssid": "Home-5G", "pw": ""})[0] == 409


def test_pair_bad_body(app):
    assert app.call("POST", "/api/web/pair", {"name": 3, "ssid": "", "pw": ""})[0] == 400
    assert app.call("POST", "/api/web/pair", {"name": "x" * 41, "ssid": "", "pw": ""})[0] == 400
    assert app.call("POST", "/api/web/pair", {"name": "a", "ssid": "가" * 11, "pw": ""})[0] == 400   # 33 바이트
    assert app.call("POST", "/api/web/pair", {"name": "a", "ssid": "Home-5G", "pw": "p" * 65})[0] == 400
    assert pair.devices(app.gdir) == []


def test_pair_qr_failure_drops_key(app, monkeypatch):
    def boom(text):
        raise RuntimeError("x")
    monkeypatch.setattr(webapp, "qr_svg", boom)
    assert app.call("POST", "/api/web/pair", {"name": "책상", "ssid": "Home-5G", "pw": PW})[0] == 500
    assert pair.devices(app.gdir) == []


def test_unpair(app):
    pair.add(app.gdir, "책상")
    assert app.jcall("POST", "/api/web/unpair", {"name": "책상"}) == (200, {"ok": True})
    assert pair.devices(app.gdir) == []
    assert app.jcall("POST", "/api/web/unpair", {"name": "책상"})[0] == 404
    assert app.call("POST", "/api/web/unpair", {"name": None})[0] == 400


def test_sessions_and_pick(app):
    code, d = app.jcall("GET", "/api/web/sessions")
    assert code == 200 and app.claude.limit == 40
    assert d["sessions"] == [{"agent": "claude", "id": "11111111-2222-3333-4444-555555555555", "title": "로그인 화면 고치기",
                              "cwd": "C:\\work\\shop-app", "mtime": 1700000000, "picked": False, "state": "done",
                              "name": "", "hidden": False, "color": "orange"}]
    sid = d["sessions"][0]["id"]
    assert app.jcall("POST", "/api/web/pick", {"id": sid, "on": True}) == (200, {"ok": True})
    assert app.claude.picks == [(sid, True)]
    app.claude.ok = False                                          # 고를 수 없음 (기록 없음 · 가득 등)
    code, d = app.jcall("POST", "/api/web/pick", {"id": sid, "on": True})
    assert code == 409 and d["error"]
    assert app.call("POST", "/api/web/pick", {"id": "bad-id", "on": True})[0] == 400   # 어댑터의 ValueError
    assert app.call("POST", "/api/web/pick", {"id": "../x", "on": True})[0] == 400
    assert app.call("POST", "/api/web/pick", {"id": sid, "on": "yes"})[0] == 400


def test_sessions_hide_and_home_folder(app, monkeypatch):
    """첫 화면 목록 숨기기 (기록 · 고르기는 그대로) · 홈 폴더 세션은 폴더 이름을 안 보냄."""
    sid = app.claude.sid
    ok = {"agent": "claude", "id": sid, "on": True}
    assert app.jcall("POST", "/api/web/hide", ok) == (200, {"ok": True})
    assert app.jcall("GET", "/api/web/sessions")[1]["sessions"][0]["hidden"] is True
    assert app.cfg.get("hidden_sessions") == ["claude:" + sid]
    assert app.call("POST", "/api/web/hide", dict(ok, on=False))[0] == 200
    assert app.jcall("GET", "/api/web/sessions")[1]["sessions"][0]["hidden"] is False
    assert app.call("POST", "/api/web/hide", dict(ok, agent="nope"))[0] == 404
    for bad in (dict(ok, id="../x"), dict(ok, on="y"), dict(ok, agent=3)):
        assert app.call("POST", "/api/web/hide", bad)[0] == 400, bad
    monkeypatch.setattr(webapp.Path, "home", classmethod(lambda c: webapp.Path("C:\\work\\shop-app")))
    assert app.jcall("GET", "/api/web/sessions")[1]["sessions"][0]["cwd"] == ""


def test_auto_sessions_switch(app):
    assert app.jcall("GET", "/api/web/state")[1]["auto_sessions"] is True
    assert app.jcall("POST", "/api/web/auto_sessions", {"on": False}) == (200, {"ok": True})
    assert app.jcall("GET", "/api/web/state")[1]["auto_sessions"] is False and app.cfg.get("auto_sessions") is False
    assert app.call("POST", "/api/web/auto_sessions", {"on": "y"})[0] == 400


def test_sessions_without_history(app):
    app.brain.agents["claude"] = FakeAgent("claude", "클로드 코드")
    assert app.jcall("GET", "/api/web/sessions") == (200, {"sessions": []})
    assert app.call("POST", "/api/web/pick", {"id": "abc", "on": True})[0] == 404


def test_gemini_needs_agree(app):
    assert app.call("POST", "/api/web/gemini", {"on": True})[0] == 400
    assert app.call("POST", "/api/web/gemini", {"on": True, "agree": False})[0] == 400
    assert app.cfg.agent("gemini")["consent"] is False
    assert app.call("POST", "/api/web/gemini", {"on": True, "agree": True})[0] == 200
    assert app.cfg.agent("gemini")["consent"] is True
    assert app.call("POST", "/api/web/gemini", {"on": False})[0] == 200
    assert app.cfg.agent("gemini")["consent"] is False
    assert app.call("POST", "/api/web/gemini", {"on": "y", "agree": True})[0] == 400


def test_allow_all_memory_only(app):
    # 「다 허용」 = 뇌 메모리에만: 설정 파일에 안 쓰고, 허락 문 (Permits.auto) 이 바로 봄
    assert app.permits.ask("claude:x", "Bash", {"command": "dir"})["behavior"] == "deny"     # 꺼짐 = 기다리다 거절
    assert app.jcall("POST", "/api/web/allow_all", {"on": True}) == (200, {"ok": True})
    assert app.mem.allow_all is True
    assert app.jcall("GET", "/api/web/state")[1]["allow_all"] is True
    assert app.permits.ask("claude:x", "Bash", {"command": "dir"})["behavior"] == "allow"
    assert not app.cfg.path.exists() or "allow_all" not in app.cfg.path.read_text(encoding="utf-8")
    assert app.call("POST", "/api/web/allow_all", {"on": False})[0] == 200
    assert app.mem.allow_all is False
    assert app.call("POST", "/api/web/allow_all", {"on": 1})[0] == 400


def test_allow_all_in_config_file_is_ignored(app):
    # 설정 파일에 allow_all: true 를 써도 켜지지 않음 (파일을 고칠 수 있는 프로그램이 켜지 못하게)
    app.cfg.set("allow_all", True)
    assert app.jcall("GET", "/api/web/state")[1]["allow_all"] is False
    assert app.permits.ask("claude:x", "Bash", {"command": "dir"})["behavior"] == "deny"


def test_unknown_api_404(app):
    assert app.call("GET", "/api/web/nope")[0] == 404
    assert app.call("POST", "/api/web/nope", {})[0] == 404
    assert app.call("GET", "/api/web/pair")[0] == 404
    assert app.call("POST", "/api/web/state", {})[0] == 404


def test_api_needs_web_key_cookie(app):
    # Host · Origin · X-Hermes-Web 를 다 지어내도 웹 키 쿠키가 없거나 틀리면 401
    bad = (None, "", "hermes_web_%d=nope" % app.port, "hermes_web_%d=%s" % (app.port + 1, WEB_KEY),
           "hermes_web_%d=%sx" % (app.port, WEB_KEY), "x_hermes_web_%d=%s" % (app.port, WEB_KEY),
           "hermes_web_%d=%s" % (app.port, WEB_KEY[:-1]),
           ("hermes_web_%d=가" % app.port).encode("utf-8"))
    pair.add(app.gdir, "책상")
    for c in bad:
        for m, p, b in (("GET", "/api/web/state", None), ("GET", "/api/web/sessions", None),
                        ("POST", "/api/web/allow_all", {"on": True}),
                        ("POST", "/api/web/pair", {"name": "거실", "ssid": "Home-5G", "pw": PW}),
                        ("POST", "/api/web/unpair", {"name": "책상"})):
            code, d = app.jcall(m, p, b, cookie=c, host="127.0.0.1:%d" % app.port)
            assert (code, d) == (401, {"error": webapp.LOCKED}), (c, p)
    assert app.mem.allow_all is False
    assert [x["name"] for x in pair.devices(app.gdir)] == ["책상"]
    assert app.claude.limit is None                                   # 세션 목록도 안 읽힘
    # 다른 쿠키와 섞여 있어도 맞는 키면 됨
    assert app.call("GET", "/api/web/state", cookie="a=1; " + app.good + "; b=2")[0] == 200
    # 화면 파일은 키 없이도 줌 (app.js 가 401 이면 안내 한 줄만)
    for p in ("/", "/web/app.js", "/web/app.css"):
        assert app.call("GET", p, cookie=None)[0] == 200


def test_open_sets_cookie_and_redirects(app, caplog):
    caplog.set_level(logging.DEBUG)
    code, h, raw = app.call("GET", "/open?k=" + WEB_KEY, cookie=None, xweb=None, origin=None)
    assert code == 303 and h["Location"] == "/" and raw == b""
    assert h["Set-Cookie"] == "hermes_web_%d=%s; HttpOnly; SameSite=Strict; Path=/; Max-Age=%d" % (app.port, WEB_KEY, webapp.COOKIE_S)
    assert h["Cache-Control"] == "no-store" and h["Referrer-Policy"] == "no-referrer"
    cookie = h["Set-Cookie"].split(";")[0]
    assert app.call("GET", "/api/web/state", cookie=cookie)[0] == 200
    for q in ("", "?k=", "?k=nope", "?k=" + WEB_KEY + "x", "?K=" + WEB_KEY, "?k=%EA%B0%80"):
        code, h, _ = app.call("GET", "/open" + q, cookie=None)
        assert code == 403 and "Set-Cookie" not in h, q
    assert app.call("GET", "/open?k=" + WEB_KEY, host="evil.example:%d" % app.port)[0] == 403   # 리바인딩
    assert app.call("POST", "/open?k=" + WEB_KEY, {})[0] == 404
    assert WEB_KEY not in caplog.text


def test_no_key_means_locked(tmp_path):
    # 키 없이 만든 웹앱 = 아무도 못 들어옴 (빈 키 · 빈 쿠키로 통과 안 됨)
    w = webapp.Web(FakeBrain([FakeClaude()]), Config(tmp_path / "c.json"), tmp_path / "g", Ctx())
    s = local.serve(Permits(), "127.0.0.1", 0, KEY, web=w)
    port = s.server_address[1]
    try:
        for path, h in (("/open?k=", {}), ("/api/web/state", {"X-Hermes-Web": "1", "Cookie": "hermes_web_%d=" % port})):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            c.request("GET", path, headers=h)
            assert c.getresponse().status in (401, 403)
            c.close()
    finally:
        s.shutdown()
        s.server_close()


def test_repair_same_name_old_seen_not_connected(app):
    # 끊고 같은 이름으로 다시 짝: 끊기 전 마지막 연결 (seen) 은 새 짝의 「연결됨」 이 아님
    pair.add(app.gdir, "책상")
    added = pair.devices(app.gdir)[0]["added"]
    app.ctx.seen_map = {"책상": added - 30}
    assert app.jcall("GET", "/api/web/state")[1]["devices"] == [{"name": "책상", "added": added, "seen": None}]
    app.ctx.seen_map = {"책상": added}                                 # 같은 초 = 아직 아님
    assert app.jcall("GET", "/api/web/state")[1]["devices"][0]["seen"] is None
    app.ctx.seen_map = {"책상": added + 2.5}
    assert app.jcall("GET", "/api/web/state")[1]["devices"][0]["seen"] == added + 2.5


def test_broken_gate_json_not_moved_by_state(app):
    app.gdir.mkdir(parents=True, exist_ok=True)
    (app.gdir / "gate.json").write_text("{깨짐", encoding="utf-8")
    code, d = app.jcall("GET", "/api/web/state")
    assert code == 200 and d["devices"] == []
    assert d["devices_error"] == webapp.GATE_BAD
    assert sorted(x.name for x in app.gdir.iterdir()) == ["gate.json"]              # .bad 로 안 옮김
    assert (app.gdir / "gate.json").read_text(encoding="utf-8") == "{깨짐"


def test_permit_route_unchanged_with_web(app):
    # 웹앱이 있어도 /permit 은 키를 보고, 웹 경로는 키로 열리지 않음
    c = http.client.HTTPConnection("127.0.0.1", app.port, timeout=10)
    c.request("POST", "/permit", body=json.dumps({"id": "claude:x", "tool_name": "Bash", "input": {}}),
              headers={"X-Hermes-Local": "nope"})
    assert c.getresponse().status == 403
    c.close()
    assert app.call("GET", "/api/web/state", xweb=None, extra={"X-Hermes-Local": KEY})[0] == 403
    assert app.call("GET", "/other", extra={"X-Hermes-Local": KEY})[0] == 404


# ── 1.2: 클로드 계정 여럿 · 이름 바꾸기 · 폰 QR ──
FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "web_fake.json").read_text(encoding="utf-8"))
NEW_POSTS = (("account_add", {"dir": "x", "name": "n"}), ("account_remove", {"key": "claude2"}),
             ("account", {"key": "claude", "name": "n"}), ("agent", {"key": "echo", "on": True}),
             ("new_agent", {"key": "echo"}), ("rename", {"agent": "claude", "id": "abc", "title": "n"}),
             ("phone", {}), ("key_new", {}))


def add_work(app, name="회사"):
    code, d = app.jcall("POST", "/api/web/account_add", {"dir": str(app.home / ".claude-work"), "name": name})
    assert code == 200, d
    return d["key"]


def test_contract_shapes_match_fixture(app):
    # 응답 칸 이름 = tests/fixtures/web_fake.json (React 화면이 읽는 약속)
    add_work(app)
    st = app.jcall("GET", "/api/web/state")[1]
    fx = FIXTURE["GET /api/web/state"]
    assert set(st) == set(fx)
    assert all(set(st[k]) == set(fx[k]) for k in ("stt", "rec_watch", "games"))
    assert all(set(a) == set(fx["agents"][0]) for a in st["agents"])
    assert all(set(a["account"]) == set(fx["agents"][0]["account"]) for a in st["agents"] if a["account"])
    rows = app.jcall("GET", "/api/web/sessions")[1]
    assert set(rows) == set(FIXTURE["GET /api/web/sessions"])
    assert rows["sessions"] and all(set(r) == set(FIXTURE["GET /api/web/sessions"]["sessions"][0]) for r in rows["sessions"])
    acc = app.jcall("GET", "/api/web/accounts")[1]
    assert set(acc) == set(FIXTURE["GET /api/web/accounts"])
    assert all(set(x) == set(FIXTURE["GET /api/web/accounts"]["found"][0]) for x in acc["found"])
    ph = app.jcall("POST", "/api/web/phone", {})[1]
    assert set(ph) == set(FIXTURE["POST /api/web/phone"])


def test_accounts_found_and_add(app):
    code, d = app.jcall("GET", "/api/web/accounts")
    assert code == 200 and d["busy"] is False
    assert [(x["label"], x["email"], x["plan"], x["expires"], x["added"]) for x in d["found"]] == [
        (".claude", "main@example.com", "max", None, "claude"),
        (".claude-side", "side@example.com", "pro", None, None),
        (".claude-work", "work@example.com", "team", 1798704000, None)]
    assert d["found"][0]["dir"] == str(app.home / ".claude")
    assert add_work(app) == "claude2"
    assert app.made == ["claude2"]
    assert app.cfg.agent("claude2") == {"on": True, "name": "회사", "dir": str(app.home / ".claude-work")}
    assert "claude2" in app.brain.agents
    assert {x["label"]: x["added"] for x in app.jcall("GET", "/api/web/accounts")[1]["found"]}[".claude-work"] == "claude2"
    by = {a["key"]: a for a in app.jcall("GET", "/api/web/state")[1]["agents"]}
    assert [a["key"] for a in app.jcall("GET", "/api/web/state")[1]["agents"]] == ["claude", "claude2", "gemini", "echo"]
    assert by["claude2"]["kind"] == "claude" and by["claude2"]["name"] == "회사"
    assert by["claude2"]["account"] == {"email": "work@example.com", "plan": "team", "expires": 1798704000,
                                        "auth": "login", "dir": ".claude-work"}
    code, d = app.jcall("POST", "/api/web/account_add", {"dir": str(app.home / ".claude-work"), "name": "또"})
    assert code == 409 and d["error"]                                         # 이미 더함
    code, d = app.jcall("POST", "/api/web/account_add", {"dir": str(app.home / ".claude-side"), "name": ""})
    assert (code, d["key"]) == (200, "claude4")                                 # claude3 = 옛 자료 폴더 → 건너뜀
    assert app.cfg.agent("claude4")["name"] == ".claude-side"                   # 이름 없으면 폴더 이름


def test_account_add_only_found_folders(app, tmp_path):
    other = login(tmp_path / "elsewhere" / ".claude-evil")                   # 로그인 파일은 있지만 찾은 목록 밖
    for body in ({"dir": str(other), "name": "x"}, {"dir": str(app.home / ".claude-none"), "name": "x"},
                 {"dir": str(app.home / ".claude-work") + "\\..\\..\\elsewhere\\.claude-evil", "name": "x"}):
        code, d = app.jcall("POST", "/api/web/account_add", body)
        assert code == 409 and d["error"], body
    assert app.call("POST", "/api/web/account_add", {"dir": 3, "name": "x"})[0] == 400
    assert app.call("POST", "/api/web/account_add", {"dir": str(app.home / ".claude-work"), "name": "가" * 21})[0] == 400
    assert app.made == [] and "claude2" not in app.cfg.get("agents")


def test_account_rename_remove_agent_and_new_agent(app):
    key = add_work(app)
    assert app.jcall("POST", "/api/web/account", {"key": key, "name": "  일  "}) == (200, {"ok": True})
    assert app.cfg.agent(key)["name"] == "일" and app.brain.agents[key].name == "일"
    assert app.jcall("POST", "/api/web/account", {"key": "claude", "name": "메인"}) == (200, {"ok": True})
    assert app.cfg.agent("claude")["name"] == "메인"
    assert app.call("POST", "/api/web/account", {"key": "gemini", "name": "x"})[0] == 404
    assert app.call("POST", "/api/web/account", {"key": key, "name": None})[0] == 400
    assert app.jcall("POST", "/api/web/new_agent", {"key": key}) == (200, {"ok": True})
    assert app.cfg.get("new_agent") == key and app.jcall("GET", "/api/web/state")[1]["new_agent"] == key
    assert app.call("POST", "/api/web/new_agent", {"key": "nope"})[0] == 404
    assert app.jcall("POST", "/api/web/agent", {"key": key, "on": False}) == (200, {"ok": True})
    assert app.cfg.agent(key)["on"] is False
    assert app.call("POST", "/api/web/agent", {"key": "nope", "on": True})[0] == 404
    assert app.call("POST", "/api/web/agent", {"key": key, "on": "y"})[0] == 400
    assert app.call("POST", "/api/web/account_remove", {"key": "claude"})[0] == 400   # 기본 계정은 못 뺌
    assert app.call("POST", "/api/web/account_remove", {"key": "claude9"})[0] == 404
    assert app.call("POST", "/api/web/account_remove", {"key": "gemini"})[0] == 404
    assert app.jcall("POST", "/api/web/account_remove", {"key": key}) == (200, {"ok": True})
    assert key not in app.cfg.get("agents") and key not in app.brain.agents
    assert app.cfg.get("new_agent") == "claude"                               # 뺀 계정이 새 세션 AI 였으면 기본으로


def test_agent_on_gemini_keeps_consent(app):
    code, d = app.jcall("POST", "/api/web/agent", {"key": "gemini", "on": True})
    assert code == 400 and d["error"]                                         # 동의 전엔 못 켬
    assert app.jcall("POST", "/api/web/agent", {"key": "gemini", "on": False}) == (200, {"ok": True})
    assert app.cfg.agent("gemini") == {"on": False, "consent": False}
    app.call("POST", "/api/web/gemini", {"on": True, "agree": True})
    assert app.jcall("POST", "/api/web/agent", {"key": "gemini", "on": True}) == (200, {"ok": True})
    assert app.cfg.agent("gemini") == {"on": True, "consent": True}
    assert app.jcall("POST", "/api/web/agent", {"key": "echo", "on": True}) == (200, {"ok": True})
    assert app.cfg.agent("echo")["on"] is True


def test_sessions_all_accounts_with_names(app):
    key = add_work(app)
    app.cfg.set_agent("claude3", on=False, name="꺼짐", dir="C:\\x")
    app.brain.add_agent(FakeClaude("claude3", sid="33333333-2222-3333-4444-555555555555"))
    assert app.jcall("POST", "/api/web/rename", {"agent": key, "id": "22222222-2222-3333-4444-555555555555",
                                                 "title": "  설계  검토 "}) == (200, {"ok": True})
    rows = app.jcall("GET", "/api/web/sessions")[1]["sessions"]
    assert [(r["agent"], r["id"][:8], r["name"]) for r in rows] == [("claude", "11111111", ""),
                                                                   (key, "22222222", "설계 검토")]   # 꺼진 계정은 뺌
    assert app.brain.titles.get(key + ":22222222-2222-3333-4444-555555555555") == "설계 검토"
    assert app.jcall("POST", "/api/web/rename", {"agent": key, "id": "22222222-2222-3333-4444-555555555555",
                                                 "title": ""}) == (200, {"ok": True})
    assert app.jcall("GET", "/api/web/sessions")[1]["sessions"][1]["name"] == ""


def test_rename_checks(app):
    ok = {"agent": "claude", "id": "abc-1", "title": "이름"}
    assert app.call("POST", "/api/web/rename", ok)[0] == 200
    assert app.call("POST", "/api/web/rename", dict(ok, agent="nope"))[0] == 404
    for bad in (dict(ok, id="../x"), dict(ok, id="a:b"), dict(ok, id=""), dict(ok, title=3), dict(ok, id="x" * 81)):
        assert app.call("POST", "/api/web/rename", bad)[0] == 400, bad
    assert app.call("POST", "/api/web/rename", dict(ok, title="가" * 41))[0] == 400
    app.brain.titles = None
    assert app.call("POST", "/api/web/rename", ok)[0] == 404


def test_pick_with_agent(app):
    key = add_work(app)
    sid = "22222222-2222-3333-4444-555555555555"
    assert app.jcall("POST", "/api/web/pick", {"agent": key, "id": sid, "on": True}) == (200, {"ok": True})
    assert app.brain.agents[key].picks == [(sid, True)] and app.claude.picks == []
    assert app.jcall("POST", "/api/web/pick", {"id": sid, "on": False}) == (200, {"ok": True})   # 옛 화면 = claude
    assert app.claude.picks == [(sid, False)]
    assert app.call("POST", "/api/web/pick", {"agent": "gemini", "id": sid, "on": True})[0] == 404
    assert app.call("POST", "/api/web/pick", {"agent": 3, "id": sid, "on": True})[0] == 400


def test_phone_qr_one_time_code(app, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    seen = []
    real = webapp.qr_svg
    monkeypatch.setattr(webapp, "qr_svg", lambda text: seen.append(text) or real(text))
    code, h, raw = app.call("POST", "/api/web/phone", {})
    assert code == 200
    d = json.loads(raw)
    assert set(d) == {"svg", "expires_s", "hint", "setup"} and d["setup"] and d["expires_s"] == 60 and d["svg"].startswith("<svg")
    assert d["hint"] and str(app.port) in d["hint"]
    prefix = "http://127.0.0.1:%d/open?k=" % app.port
    assert seen[0].startswith(prefix)
    one = seen[0][len(prefix):]
    assert len(one) >= 20 and one != WEB_KEY and WEB_KEY not in seen[0]       # 늘 쓰는 웹 키가 아님
    assert one.encode() not in raw and one not in caplog.text                  # 코드는 QR 그림 안에만
    code, h, _ = app.call("GET", "/open?k=" + one, cookie=None, xweb=None, origin=None)
    assert code == 303 and h["Set-Cookie"].startswith("hermes_web_%d=%s;" % (app.port, WEB_KEY))
    assert app.call("GET", "/open?k=" + one, cookie=None)[0] == 403              # 한 번만
    t = [1000.0]
    app.web.clock = lambda: t[0]
    app.call("POST", "/api/web/phone", {})
    two = seen[1][len(prefix):]
    t[0] += 61
    assert app.call("GET", "/open?k=" + two, cookie=None)[0] == 403              # 60 초 지남
    assert app.call("GET", "/open?k=" + WEB_KEY, cookie=None)[0] == 303          # 웹 키는 그대로


def test_load_key_keeps_file(tmp_path):
    f = tmp_path / "web.key"
    k = webapp.load_key(f)                                       # 없음 → 새로 만들어 씀
    assert webapp.KEY_RE.match(k) and f.read_text(encoding="utf-8").strip() == k
    assert webapp.load_key(f) == k                               # 다시 켜도 그대로
    f.write_text("  " + k + "\n", encoding="utf-8")
    assert webapp.load_key(f) == k                               # 앞뒤 빈칸 · 줄바꿈은 괜찮음
    f.write_text("짧음", encoding="utf-8")
    k2 = webapp.load_key(f)                                      # 모양이 이상하면 새로
    assert k2 != k and webapp.KEY_RE.match(k2) and f.read_text(encoding="utf-8").strip() == k2


def test_key_new(app, caplog):
    caplog.set_level(logging.DEBUG)
    app.call("POST", "/api/web/phone", {})
    assert app.web._codes
    code, h, raw = app.call("POST", "/api/web/key_new", {})
    assert code == 200 and json.loads(raw) == {"ok": True}
    m = h["Set-Cookie"]
    pre = "hermes_web_%d=" % app.port
    assert m.startswith(pre) and "HttpOnly" in m and "SameSite=Strict" in m
    new = m[len(pre):].split(";")[0]
    assert webapp.KEY_RE.match(new) and new != WEB_KEY
    assert (webapp.data_dir() / "web.key").read_text(encoding="utf-8").strip() == new   # hermes open 이 읽는 파일
    assert app.web._codes == {}                                   # 폰 QR 한 번용 코드도 버림
    assert new not in caplog.text and new.encode() not in raw    # 키는 로그 · 본문에 없음
    assert app.call("GET", "/api/web/state")[0] == 401            # 옛 쿠키 (다른 브라우저 · 폰) 는 잠김
    assert app.call("GET", "/api/web/state", cookie=pre + new)[0] == 200
    assert app.call("GET", "/open?k=" + WEB_KEY, cookie=None)[0] == 403
    assert app.call("GET", "/open?k=" + new, cookie=None)[0] == 303


def test_phone_codes_bounded(app):
    for _ in range(webapp.PHONE_MAX + 3):
        app.call("POST", "/api/web/phone", {})
    assert len(app.web._codes) == webapp.PHONE_MAX


def test_new_posts_need_cookie_and_origin(app):
    for what, body in NEW_POSTS:
        p = "/api/web/" + what
        assert app.call("POST", p, body, cookie=None)[0] == 401, what
        assert app.call("POST", p, body, origin="http://evil.example")[0] == 403, what
        assert app.call("POST", p, body, xweb=None)[0] == 403, what
        assert app.call("GET", p)[0] == 404, what
    assert app.call("GET", "/api/web/accounts", cookie=None)[0] == 401
    assert app.call("POST", "/api/web/accounts", {})[0] == 404
    assert app.made == [] and app.web._codes == {}


def test_state_logged_out_account(app, monkeypatch):
    """로그인 파일은 있는데 클로드가 「안 됨」 이라는 계정 = auth none → 웹앱 「로그인 필요」 (1.6.13)."""
    def st(args, cwd, env, timeout, cancel):
        if Path(env["CLAUDE_CONFIG_DIR"]).name == ".claude-work":
            return 1, json.dumps({"loggedIn": False, "authMethod": "none"}), ""
        return fake_status(args, cwd, env, timeout, cancel)
    assert add_work(app) == "claude2"
    monkeypatch.setattr(app.web.accts, "run", st)
    app.web.accts.found(again=True)
    by = {a["key"]: a for a in app.jcall("GET", "/api/web/state")[1]["agents"]}
    assert by["claude2"]["account"]["auth"] == "none" and by["claude"]["account"]["auth"] == "login"


def test_accounts_without_manager(tmp_path):
    # 계정 관리가 없는 웹앱 (옛 조립) = 빈 목록 · 더하기 안 됨, 상태는 그대로
    w = webapp.Web(FakeBrain([FakeClaude()]), Config(tmp_path / "c.json"), tmp_path / "g", Ctx(), spawn=lambda f: f())
    assert w.accounts_list() == {"found": [], "busy": False}
    assert w.account_add({"dir": "x", "name": ""})[0] == 404
    a = w.state()["agents"][0]
    assert a["account"] == {"email": None, "plan": None, "expires": None, "auth": "none", "dir": "기본"}


def test_recheck_rescans_accounts(app):
    app.jcall("GET", "/api/web/accounts")
    calls = []
    app.web.accts.run = lambda *a: calls.append(1) or fake_status(*a)
    assert app.jcall("POST", "/api/web/recheck", {}) == (200, {"ok": True})
    assert len(calls) == 3


def test_home_app_pin(app, caplog):
    # 1.4.12 홈 화면 앱 로그인 숫자: 로그인된 화면만 받음 · 8 자리 · 한 번 · 3 분 · 틀리면 잠금 화면으로 · 5 번 틀리면 다 버림
    import re
    caplog.set_level(logging.DEBUG)
    assert app.call("POST", "/api/push/pin", {}, cookie=None)[0] == 401
    code, d = app.jcall("POST", "/api/push/pin", {})
    assert code == 200 and re.fullmatch(r"[0-9]{8}", d["pin"]) and d["expires_s"] == 180 and d["pin"] not in caplog.text
    code, h, _ = app.call("GET", "/open?k=%s&to=device" % d["pin"], cookie=None, xweb=None, origin=None)
    assert code == 303 and h["Location"] == "/device" and h["Set-Cookie"].startswith("hermes_web_%d=%s;" % (app.port, WEB_KEY))
    code, h, _ = app.call("GET", "/open?k=%s&to=device" % d["pin"], cookie=None, xweb=None, origin=None)
    assert code == 303 and h["Location"] == "/device?pin=bad" and "Set-Cookie" not in h      # 한 번만
    t = [1000.0]
    app.web.clock = lambda: t[0]
    p2 = app.jcall("POST", "/api/push/pin", {})[1]["pin"]
    for _ in range(webapp.PIN_BAD_MAX):
        app.call("GET", "/open?k=%08d" % ((int(p2) + 1) % 10 ** 8), cookie=None)
    assert app.call("GET", "/open?k=" + p2, cookie=None)[0] == 403              # 5 번 틀림 → 살아 있던 것도 버림
    p3 = app.jcall("POST", "/api/push/pin", {})[1]["pin"]
    t[0] += 181
    assert app.call("GET", "/open?k=" + p3, cookie=None)[0] == 403              # 3 분 지남
    p4 = app.jcall("POST", "/api/push/pin", {})[1]["pin"]
    app.call("POST", "/api/web/key_new", {})
    assert app.call("GET", "/open?k=" + p4, cookie=None)[0] == 403              # 키를 바꾸면 숫자도 버림


def test_home_app_push_login(app):
    # 1.4.27 잠금 화면 「폰 알림으로 들어가기」: 웹 키 없이 · 머리말 + 같은 주소 POST 만 · 알림 켠 폰에만 숫자 · 20 초에 한 번
    sent = []

    class P:
        def subs(self):
            return [{"endpoint": "https://web.push.apple.com/x"}]

        def send(self, s, obj):
            sent.append(obj)
            return 201
    app.web.push = None
    code, d = app.jcall("POST", "/api/push/login", {}, cookie=None)
    assert code == 409 and "사파리" in d["error"]
    app.web.push = P()
    assert app.call("POST", "/api/push/login", {}, cookie=None, xweb=None)[0] == 403
    assert app.call("POST", "/api/push/login", {}, cookie=None, origin="http://evil.example")[0] == 403
    assert app.call("GET", "/api/push/login", cookie=None)[0] == 403
    assert app.jcall("POST", "/api/push/login", {}, cookie=None) == (200, {"ok": True, "n": 1})
    for _ in range(100):
        if sent:
            break
        time.sleep(0.02)
    u = sent[0]["u"]
    pin = u.split("k=")[1].split("&")[0]
    assert sent[0]["sid"] == "login" and pin in sent[0]["b"] and u == "/open?k=%s&to=device" % pin
    assert app.jcall("POST", "/api/push/login", {}, cookie=None)[0] == 429          # 20 초에 한 번
    code, h, _ = app.call("GET", u, cookie=None, xweb=None, origin=None)
    assert code == 303 and h["Location"] == "/device" and "Max-Age=%d" % webapp.COOKIE_S in h["Set-Cookie"]
