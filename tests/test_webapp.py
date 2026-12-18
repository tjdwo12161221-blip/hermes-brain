import http.client
import json
import time
import logging
import types

import pytest

from hermes import consent, local, pair, webapp
from hermes.config import Config
from hermes.permit import Permits

KEY = "k-test-123"
WEB_KEY = "w-test-key-456"
PW = "pw-secret-Home-5G-123"
CSP = "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; frame-ancestors 'none'"


class FakeAgent:
    def __init__(self, key, label, st=("ready", "")):
        self.key, self.label, self.st = key, label, st


class FakeClaude(FakeAgent):
    def __init__(self):
        super().__init__("claude", "클로드 코드")
        self.picks, self.limit, self.ok = [], None, True

    def history(self, limit=40):
        self.limit = limit
        return [{"id": "11111111-2222-3333-4444-555555555555", "title": "로그인 화면 고치기",
                 "cwd": "C:\\work\\shop-app", "mtime": 1700000000, "picked": False, "state": "done", "extra": 1}]

    def pick(self, sid, on=True):
        if sid == "bad-id":
            raise ValueError("세션 id 가 이상해요")
        self.picks.append((sid, on))
        return self.ok


class FakeBrain:
    def __init__(self, agents):
        self.agents = {a.key: a for a in agents}

    def status(self, key):
        return self.agents[key].st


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


@pytest.fixture
def app(tmp_path):
    cfg = Config(tmp_path / "config.json")
    gdir = tmp_path / "gate"
    claude = FakeClaude()
    brain = FakeBrain([claude, FakeAgent("gemini", "제미나이", ("off", "동의 필요")), FakeAgent("echo", "따라 말하기")])
    ctx = Ctx()
    mem = types.SimpleNamespace(allow_all=False)                   # cli.start 처럼 Permits 와 나눠 씀
    w = webapp.Web(brain, cfg, gdir, ctx, spawn=lambda f: f(), key=WEB_KEY, mem=mem)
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
                       port=port, permits=perm, origin=origin, mem=mem, good=good)
    yield ns
    s.shutdown()
    s.server_close()


def test_page_files_and_headers(app):
    code, h, raw = app.call("GET", "/")
    assert code == 200 and h["Content-Type"].startswith("text/html")
    assert b"Hermes" in raw and b"/web/app.js" in raw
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
    assert set(d) == {"version", "gate", "agents", "devices", "devices_error", "allow_all", "gemini", "fw",
                      "crash_count", "update", "doctor", "device"}
    assert d["device"] is (webapp.WEB_DIR / "device.html").is_file()
    assert d["gate"] == {"host": "192.0.2.10", "port": 47620, "mdns": "hermes-pc"}
    by = {a["key"]: a for a in d["agents"]}
    assert by["claude"] == {"key": "claude", "label": "클로드 코드", "on": True, "status": "ready", "fix": ""}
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
    assert set(d) == {"svg", "expires_s", "name"}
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
    assert d["sessions"] == [{"id": "11111111-2222-3333-4444-555555555555", "title": "로그인 화면 고치기",
                              "cwd": "C:\\work\\shop-app", "mtime": 1700000000, "picked": False, "state": "done"}]
    sid = d["sessions"][0]["id"]
    assert app.jcall("POST", "/api/web/pick", {"id": sid, "on": True}) == (200, {"ok": True})
    assert app.claude.picks == [(sid, True)]
    app.claude.ok = False                                          # 고를 수 없음 (기록 없음 · 가득 등)
    code, d = app.jcall("POST", "/api/web/pick", {"id": sid, "on": True})
    assert code == 409 and d["error"]
    assert app.call("POST", "/api/web/pick", {"id": "bad-id", "on": True})[0] == 400   # 어댑터의 ValueError
    assert app.call("POST", "/api/web/pick", {"id": "../x", "on": True})[0] == 400
    assert app.call("POST", "/api/web/pick", {"id": sid, "on": "yes"})[0] == 400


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
            assert (code, d) == (401, {"error": "터미널에서 hermes open 으로 여세요"}), (c, p)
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
    assert h["Set-Cookie"] == "hermes_web_%d=%s; HttpOnly; SameSite=Strict; Path=/" % (app.port, WEB_KEY)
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
    assert d["devices_error"] == "gate.json 이 깨졌어요 → 터미널에서 hermes devices"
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
