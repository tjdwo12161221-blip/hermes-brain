"""4 차 가상 기기: 웹앱 (127.0.0.1) 에서 기기 약속 (/api/*) 을 기기 문과 같은 코드로."""
import http.client
import json
import logging
import threading
import types

import pytest

from hermes import gate, local, webapp
from hermes.config import Config
from hermes.permit import Permits
from hermes.sessions import Brain
from tests import test_gate
from tests.helpers import wait_until

KEY = "k-test-123"
WEB_KEY = "w-test-key-456"
DEV_CSP = ("default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; "
           "script-src 'self' 'wasm-unsafe-eval'; worker-src 'self' blob:; frame-ancestors 'none'")
ISOLATE = {"Cross-Origin-Opener-Policy": "same-origin", "Cross-Origin-Embedder-Policy": "require-corp",
           "Cross-Origin-Resource-Policy": "same-origin"}
LOCKED = {"error": webapp.LOCKED}
GETS = ("/api/settings", "/api/state?dev=1&on=1&idle=3", "/api/session?id=echo:1&n=3")
POSTS = (("/api/tell", {"sid": "echo:1", "text": "x"}), ("/api/new", {"text": "x"}), ("/api/stop", {"id": "echo:1"}),
         ("/api/answer", {"id": "echo:1:abc-1", "behavior": "allow"}), ("/api/settings", {"pins": []}))


class FakeBrain(test_gate.FakeBrain):
    agents = {}                                       # 웹앱 /api/web/state 가 읽음


def web_caller(port):
    origin = "http://127.0.0.1:%d" % port
    good = "hermes_web_%d=%s" % (port, WEB_KEY)

    def call(method, path, body=None, raw=None, cookie=good, xweb="1", origin=origin, host=None,
             ctype="application/json"):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        h = {}
        for k, v in (("Cookie", cookie), ("X-Hermes-Web", xweb), ("Origin", origin), ("Host", host)):
            if v is not None:
                h[k] = v
        if method == "POST" and ctype:
            h["Content-Type"] = ctype
        c.request(method, path, body=raw if raw is not None else (json.dumps(body).encode() if body is not None else None),
                  headers=h)
        r = c.getresponse()
        hd, out = dict(r.getheaders()), r.read()
        c.close()
        try:
            out = json.loads(out) if out else None
        except ValueError:
            pass                                      # 화면 파일 = 바이트 그대로
        return r.status, out, hd
    return call


@pytest.fixture
def start(tmp_path):
    """brain 하나로 기기 문 + 웹앱 (PC 안 문) 을 켬 → 이름표 묶음."""
    made = []

    def go(brain):
        g = tmp_path / "g"
        token = gate.init(g, "192.0.2.9", 47620)      # 진짜 기기 「기기」 하나
        srv = gate.serve(brain, g, "127.0.0.1", 0)
        ctx = types.SimpleNamespace(host=lambda: "192.0.2.9", port=lambda: 47620, mdns=lambda: "hermes-pc",
                                    fingerprint=lambda: "f" * 43, seen=srv.seen_copy, doctor=list)
        w = webapp.Web(brain, Config(tmp_path / "c.json"), g, ctx, spawn=lambda f: f(), key=WEB_KEY)
        loc = local.serve(Permits(), "127.0.0.1", 0, KEY, web=w)
        made.extend([srv, loc])
        call = web_caller(loc.server_address[1])
        return types.SimpleNamespace(dev=test_gate.caller(g, srv.server_address[1], token), srv=srv,
                                     web=lambda *a, **k: call(*a, **k)[:2], raw=call, port=loc.server_address[1],
                                     brain=brain)
    yield go
    for s in made:
        s.shutdown()
        s.server_close()


def test_same_answers_as_gate(start):
    # 같은 뇌를 기기 문 · 가상 기기로 각각 불러 코드 · 몸통 · 뇌에 간 값이 같아야 함
    t = start(FakeBrain())
    nine = "&".join("a%d=1" % i for i in range(9))
    cases = [("GET", p, None, None) for p in (
        "/api/settings", "/api/state", "/api/state?dev=1&on=1&idle=3", "/api/state?dev=1&on=&idle=",
        "/api/session?id=echo:1&n=3", "/api/session?id=echo:1&n=999", "/api/session?id=echo:1",
        "/api/session?id=echo:2", "/api/session?id=a..b", "/api/session?id=echo:1&n=x", "/api/session",
        "/api/state?" + nine, "/api/tell")]
    cases += [("POST", p, b, None) for p, b in (
        ("/api/tell", {"sid": "echo:1", "text": "안녕"}), ("/api/tell", {"sid": "echo:9", "text": "안녕"}),
        ("/api/tell", {"sid": "a..b", "text": "x"}), ("/api/tell", {"sid": "a b", "text": "x"}),
        ("/api/new", {"text": "새로"}), ("/api/new", {}), ("/api/stop", {"id": "echo:1"}),
        ("/api/stop", {"id": "../x"}), ("/api/answer", {"id": "r1", "behavior": "allow"}),
        ("/api/settings", {"pins": ["echo:1"]}), ("/api/settings", {"bad": 1}), ("/api/state", {}))]
    cases += [("POST", p, None, r) for p, r in (
        ("/api/settings", b'{"zoom": NaN}'), ("/api/settings", b'{"zoom": Infinity}'),
        ("/api/settings", b'{"zoom": 1e999}'), ("/api/tell", b"[1,2]"), ("/api/tell", b"{broken"),
        ("/api/tell", b"x" * (70 * 1024)), ("/api/new", b'{"text": "hi \\ud83d"}'),
        ("/api/settings", b'{"x\\udc00": ["a\\ud800"]}'), ("/api/new", b""))]
    for m, p, b, r in cases:
        del t.brain.calls[:]
        want = t.dev(m, p, b, raw=r)
        dev_calls = list(t.brain.calls)
        del t.brain.calls[:]
        got = no_recs(m, p, t.web(m, p, b, raw=r))       # 가상 기기 /api/state 만 녹음 카드 (없으면 빈 칸 · v 그대로)
        assert got == want, (m, p, b, r)
        assert t.brain.calls == dev_calls, (m, p)
    t.brain.title = "bad \ud83d"                     # 못 쓰는 글자도 같은 모양
    assert no_recs("GET", "/api/state", t.web("GET", "/api/state")) == t.dev("GET", "/api/state")


def no_recs(m, p, got):
    """가상 기기 GET /api/state 의 recs (카드 없음 = []) · hidden_calls · accts (새 세션 계정) 를 떼어 기기 문 응답과 비교."""
    code, obj = got
    if m == "GET" and p.split("?")[0] == "/api/state" and code == 200:
        assert obj.pop("recs") == []
        assert obj.pop("hidden_calls") == []
        assert isinstance(obj.pop("accts"), list)
        assert isinstance(obj.pop("full"), dict)
    return code, obj


def test_brain_error_same_shape(start, monkeypatch):
    t = start(FakeBrain())

    def boom():
        raise RuntimeError("x")
    monkeypatch.setattr(t.brain, "state", boom)
    assert t.web("GET", "/api/state") == t.dev("GET", "/api/state") == (500, {"ok": False, "error": "PC 오류"})


def test_needs_web_key_cookie(start):
    # Host · Origin · X-Hermes-Web 를 다 지어내도 웹 키 쿠키가 없거나 틀리면 401, 뇌는 안 불림
    t = start(FakeBrain())
    bad = (None, "", "hermes_web_%d=nope" % t.port, "hermes_web_%d=%s" % (t.port + 1, WEB_KEY),
           "hermes_web_%d=%sx" % (t.port, WEB_KEY), "x_hermes_web_%d=%s" % (t.port, WEB_KEY))
    for c in bad:
        for p in GETS:
            assert t.web("GET", p, cookie=c, host="127.0.0.1:%d" % t.port) == (401, LOCKED), (c, p)
        for p, b in POSTS:
            assert t.web("POST", p, b, cookie=c, host="127.0.0.1:%d" % t.port) == (401, LOCKED), (c, p)
    assert t.brain.calls == []
    assert t.web("GET", "/api/state", cookie="a=1; hermes_web_%d=%s; b=2" % (t.port, WEB_KEY))[0] == 200


def test_needs_web_header_host_and_origin(start):
    t = start(FakeBrain())
    for x in (None, "0"):
        for p in GETS:
            assert t.web("GET", p, xweb=x)[0] == 403, p
        for p, b in POSTS:
            assert t.web("POST", p, b, xweb=x)[0] == 403, p
    for host in ("evil.example:%d" % t.port, "127.0.0.1", "192.0.2.10:%d" % t.port):
        assert t.web("GET", "/api/state", host=host)[0] == 403
        assert t.web("POST", "/api/new", {"text": "x"}, host=host)[0] == 403
    for o in (None, "http://evil.example", "null", "https://127.0.0.1:%d" % t.port,
              "http://127.0.0.1:%d.evil.example" % t.port):
        for p, b in POSTS:
            assert t.web("POST", p, b, origin=o)[0] == 403, (o, p)
    assert t.brain.calls == []
    assert t.web("POST", "/api/new", {"text": "x"}, origin="http://localhost:%d" % t.port)[0] == 200
    assert t.web("POST", "/api/new", raw=b'{"text": "x"}', ctype="text/plain") == (400, gate.BAD[1])   # JSON 만
    assert t.brain.calls == [("new", "x")]


def test_answer_releases_permit(start, caplog, tmp_path):
    # 기기 문은 같은 PC 답을 막지만, 웹 키 쿠키가 있는 가상 기기 답은 받고 로그에 남김
    perm = Permits(wait_s=10)
    t = start(Brain([], Config(tmp_path / "brain.json"), spawn=lambda f: f(), permits=perm))
    got = {}
    th = threading.Thread(target=lambda: got.__setitem__("r", perm.ask("echo:x", "Bash", {"command": "dir"})),
                          daemon=True)
    th.start()
    qid = wait_until(lambda: perm.pending("echo:x"))["id"]
    body = {"id": qid, "behavior": "allow"}
    assert t.web("POST", "/api/answer", body, cookie=None) == (401, LOCKED)         # 머리말만 꾸밈
    assert t.web("POST", "/api/answer", body, cookie="hermes_web_%d=nope" % t.port) == (401, LOCKED)
    assert perm.pending("echo:x")
    with caplog.at_level(logging.INFO, logger="hermes.web"):
        assert t.web("POST", "/api/answer", body) == (200, {"ok": True, "error": None})
    th.join(10)
    assert got["r"] == {"behavior": "allow", "updatedInput": {"command": "dir"}}
    assert "가상 기기에서 허락 답 allow → 200" in caplog.text
    assert WEB_KEY not in caplog.text
    assert t.web("POST", "/api/answer", body)[0] == 409                              # 이미 끝난 물음


def test_not_in_device_list(start):
    # 가상 기기는 seen 에 안 남고 웹앱 기기 목록에도 안 뜸
    t = start(FakeBrain())
    for p in GETS:
        assert t.web("GET", p)[0] == 200
    assert t.web("POST", "/api/new", {"text": "x"})[0] == 200
    assert t.srv.seen_copy() == {}
    st = t.web("GET", "/api/web/state")[1]
    assert [(d["name"], d["seen"]) for d in st["devices"]] == [("기기", None)]
    t.dev("GET", "/api/state")                                                       # 진짜 기기는 그대로 남음
    assert list(t.srv.seen_copy()) == ["기기"]
    assert [d["name"] for d in t.web("GET", "/api/web/state")[1]["devices"]] == ["기기"]


@pytest.fixture
def fake_web(tmp_path, monkeypatch):
    """화면 파일을 임시 폴더로 (갈래 A 의 진짜 파일과 상관없이)."""
    d = tmp_path / "web"
    d.mkdir()
    (d / "emu").mkdir()
    for n in ("index.html", "app.js", "app.css", "device.html", "device.js", "device.css", "device-ui.js", "device-ui.css",
              "emu/mgba.js", "emu/mgba.wasm", "emu/NOTICE.txt"):
        (d / n).write_text("<!-- %s -->" % n, encoding="utf-8")
    monkeypatch.setattr(webapp, "WEB_DIR", d)
    return d


def test_device_page_and_csp(start, fake_web):
    t = start(FakeBrain())
    code, raw, h = t.raw("GET", "/device", cookie=None, xweb=None, origin=None)       # 화면은 키 없이도 줌
    assert code == 200 and raw == b"<!-- device.html -->" and h["Content-Type"].startswith("text/html")
    assert h["Content-Security-Policy"] == DEV_CSP
    assert h["X-Frame-Options"] == "DENY" and h["X-Content-Type-Options"] == "nosniff"
    assert h["Cache-Control"] == "no-store" and h["Referrer-Policy"] == "no-referrer"
    assert {k: h[k] for k in ISOLATE} == ISOLATE                                     # 에뮬 스레드 = crossOriginIsolated
    assert not any(k.lower().startswith("access-control-") for k in h)
    for p, ct, body in (("/web/device.js", "text/javascript", b"<!-- device.js -->"),
                        ("/web/device.css", "text/css", b"<!-- device.css -->"),
                        ("/web/device-ui.js", "text/javascript", b"<!-- device-ui.js -->"),
                        ("/web/device-ui.css", "text/css", b"<!-- device-ui.css -->"),
                        ("/emu/mgba.js", "text/javascript", b"<!-- emu/mgba.js -->"),
                        ("/emu/mgba.wasm", "application/wasm", b"<!-- emu/mgba.wasm -->")):
        code, raw, h = t.raw("GET", p, cookie=None, xweb=None, origin=None)
        assert code == 200 and raw == body and h["Content-Type"].startswith(ct), p
        assert h["Content-Security-Policy"] == DEV_CSP and {k: h[k] for k in ISOLATE} == ISOLATE, p
    for p, ct, body in (("/", "text/html", b"<!-- index.html -->"), ("/web/app.js", "text/javascript", b"<!-- app.js -->"),
                        ("/web/app.css", "text/css", b"<!-- app.css -->")):
        code, raw, h = t.raw("GET", p, cookie=None)
        assert code == 200 and raw == body and h["Content-Type"].startswith(ct), p
        assert h["Content-Security-Policy"] == webapp.CSP, p                          # 웹앱 화면은 그대로
        assert not any(k.lower().startswith("cross-origin-") for k in h), p
    for p in ("/emu/", "/emu/NOTICE.txt", "/emu/mgba.worker.js", "/emu/../emu/mgba.js", "/emu/MGBA.JS", "/emu/mgba.js/"):
        code, obj, _ = t.raw("GET", p)
        assert code in (403, 404) and obj == {}, p                                   # 두 파일만 (그 밖은 웹앱 경로도 아님)
    assert t.raw("POST", "/emu/mgba.js", {})[0] == 404
    assert t.raw("GET", "/device?x=1")[0] == 200
    assert t.raw("GET", "/device", host="evil.example:%d" % t.port)[0] == 403         # 리바인딩
    assert t.web("GET", "/api/web/state")[1]["device"] is True
    (fake_web / "device.html").unlink()                                              # 화면이 없는 판
    assert t.raw("GET", "/device")[:2] == (404, {})
    assert t.web("GET", "/api/web/state")[1]["device"] is False


def test_device_paths_outside_list(start, fake_web):
    t = start(FakeBrain())
    for p in ("/web/device.html", "/web/../device.html", "/web/DEVICE.JS", "/web/device.js/../device.css",
              "/web/device", "/web/%2e%2e/device.html", "/web/..%2fwebapp.py", "/web/device.js/"):
        code, raw, _ = t.raw("GET", p)
        assert code == 404 and b"device" not in (raw if isinstance(raw, bytes) else b""), p
    for p in ("/device/", "/device.html", "/devices", "/Device", "/api/web/../device"):
        code, raw, _ = t.raw("GET", p)
        assert code in (403, 404) and not isinstance(raw, bytes), p                   # 화면 파일 안 줌
    assert t.raw("POST", "/device", {})[0] == 404
    assert t.raw("POST", "/web/device.js", {})[0] == 404


def test_device_files_no_inline_or_outside_code():
    # 갈래 A 의 진짜 가상 기기 화면: CSP 가 막을 인라인 스크립트 · 스타일 · 바깥 주소가 없어야 함
    if not (webapp.WEB_DIR / "device.html").is_file():
        pytest.skip("가상 기기 화면이 아직 없음")
    html = (webapp.WEB_DIR / "device.html").read_text(encoding="utf-8")
    assert "<script>" not in html and "style=" not in html and " on" + "click" not in html
    assert "http:" not in html and "https:" not in html
    for n, ext in (("device.js", "js"), ("device.css", "css")):
        p = webapp.WEB_DIR / n
        if not p.is_file():
            continue
        s = p.read_text(encoding="utf-8")
        assert "http:" not in s and "https:" not in s, n
        if ext == "css":
            assert "@import" not in s and "@font-face" not in s, n
        else:
            assert "eval(" not in s and "new Function" not in s, n


def test_vdev_new_session_accounts(start, tmp_path):
    """가상 기기 상태에 새 세션 계정 목록 (쓸 수 있는 것만) · /api/new 에 고른 계정을 넘김. 기기 문 상태엔 없음."""
    t = start(FakeBrain())
    code, st = t.web("GET", "/api/state")
    assert code == 200 and "accts" in st and "accts" not in t.dev("GET", "/api/state")[1]
    code, got = t.web("POST", "/api/new", {"text": "일", "agent": "echo"})
    assert code == 200 and t.brain.calls[-1] == ("new", "일", "echo")
    t.web("POST", "/api/new", {"text": "둘", "agent": 3})          # 글자가 아니면 기본 계정
    assert t.brain.calls[-1] == ("new", "둘")


def test_vdev_pc_sessions_only_on_web(start):
    """옆 칸 「세션 더하기」 목록 · 고르기는 웹 키 있는 가상 기기에서만 (기기 문 · 키 없음은 안 됨)."""
    t = start(FakeBrain())
    assert t.web("GET", "/api/pc/sessions") == (200, {"sessions": []})
    assert t.web("POST", "/api/pc/pick", {"id": "x", "on": True})[0] == 404      # 고를 AI 없음
    assert t.web("POST", "/api/pc/pick", {"id": 3, "on": True})[0] == 400
    assert t.web("GET", "/api/pc/sessions", cookie=None)[0] == 401
    assert t.web("POST", "/api/pc/pick", {"id": "x", "on": True}, origin="http://evil.test")[0] == 403
    assert t.dev("GET", "/api/pc/sessions")[0] == 404
