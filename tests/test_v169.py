"""1.6.9: hermes phone = 테일스케일로 폰용 주소 · 웹앱은 그 이름으로 온 요청만 더 받음."""
import json

from hermes import phone
from hermes.config import Config
from tests.test_webapp import app  # noqa: F401  (픽스처)

NAME = "mypc.tail0000" + phone.TAILNET


class Ts:
    """가짜 tailscale: status · serve status · serve --bg · serve off."""

    def __init__(self, state="Running", name=NAME + ".", web=None, serve_ok=True):
        self.state, self.name, self.web, self.serve_ok, self.calls = state, name, web or {}, serve_ok, []

    def __call__(self, args, timeout=25):
        a = args[1:]
        self.calls.append(a)
        if a == ["status", "--json"]:
            return 0, json.dumps({"BackendState": self.state, "Self": {"DNSName": self.name}})
        if a == ["serve", "status", "--json"]:
            return 0, json.dumps({"Web": self.web})
        if a[:2] == ["serve", "--bg"]:
            if not self.serve_ok:
                return None, "Serve is not enabled on your tailnet."
            self.web["%s:%s" % (NAME, a[2].split("=")[1])] = {"Handlers": {"/": {"Proxy": a[3]}}}
            return 0, ""
        if a[0] == "serve" and a[-1] == "off":
            self.web.pop("%s:%s" % (NAME, a[1].split("=")[1]), None)
            return 0, ""
        return 1, ""


def cfg_at(tmp_path):
    return Config(tmp_path / "c.json")


def test_on_sets_host_and_off_clears(tmp_path):
    cfg, ts = cfg_at(tmp_path), Ts()
    lines, url = phone.on(cfg, exe="ts", run=ts)
    assert all(ok for ok, _ in lines) and url == "https://%s:47621" % NAME
    assert cfg.get("phone_host") == NAME + ":47621"
    assert ["serve", "--bg", "--https=47621", "http://127.0.0.1:47621"] in ts.calls
    n = len(ts.calls)
    assert phone.on(cfg, exe="ts", run=ts)[1] == url                       # 이미 켜져 있으면 다시 안 건드림
    assert not any(c[:2] == ["serve", "--bg"] for c in ts.calls[n:])
    assert all(ok for ok, _ in phone.off(cfg, exe="ts", run=ts))
    assert cfg.get("phone_host") == "" and not ts.web


def test_on_refuses_when_not_ready(tmp_path, monkeypatch):
    cfg = cfg_at(tmp_path)
    monkeypatch.setattr(phone, "find", lambda: None)
    lines, url = phone.on(cfg, run=Ts())                                    # 테일스케일 없음
    assert url == "" and "tailscale.com" in lines[0][1]
    for ts in (Ts(state="Stopped"), Ts(name=""), Ts(name="pc.example.com."), Ts(serve_ok=False)):
        lines, url = phone.on(cfg, exe="ts", run=ts)
        assert url == "" and not lines[-1][0] and cfg.get("phone_host") == ""


def test_port_taken_by_other_is_left_alone(tmp_path):
    cfg = cfg_at(tmp_path)
    ts = Ts(web={NAME + ":47621": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:9"}}}})
    lines, url = phone.on(cfg, exe="ts", run=ts)
    assert url == "" and "다른 것" in lines[-1][1]
    assert not any(c[:2] == ["serve", "--bg"] for c in ts.calls)
    cfg.set("phone_host", NAME + ":47621")
    phone.off(cfg, exe="ts", run=ts)                                        # 남의 것은 안 내림
    assert ts.web and cfg.get("phone_host") == ""


def test_webapp_accepts_only_that_host(app):  # noqa: F811
    host = "%s:%d" % (NAME, app.port)
    assert app.jcall("GET", "/api/web/state", host=host)[0] == 403         # 켜기 전
    app.cfg.set("phone_host", host)
    assert app.jcall("GET", "/api/web/state", host=host)[0] == 200
    assert app.jcall("GET", "/api/web/state", host=host, cookie=None)[0] == 401     # 웹 키는 그대로 봄
    assert app.jcall("GET", "/api/web/state", host="evil%s:%d" % (phone.TAILNET, app.port))[0] == 403
    assert app.jcall("POST", "/api/web/recheck", {}, host=host, origin="https://" + host)[0] == 200
    assert app.jcall("POST", "/api/web/recheck", {}, host=host, origin="http://" + host)[0] == 403
    assert app.jcall("POST", "/api/web/recheck", {}, host=host, origin="https://evil.example")[0] == 403
    assert app.jcall("GET", "/api/web/state")[0] == 200                    # 이 PC 길은 그대로
    code, d = app.jcall("POST", "/api/web/phone", {})
    assert code == 200 and "테일스케일" in d["hint"] and not d["setup"]
    for bad in ("evil.example:1", "a" + phone.TAILNET, "x y%s:1" % phone.TAILNET):             # 설정이 이상하면 안 받음
        app.cfg.set("phone_host", bad)
        assert app.web.phone_hosts() == ()
    app.cfg.set("phone_host", "")
    assert app.jcall("GET", "/api/web/state", host=host)[0] == 403
    assert app.jcall("POST", "/api/web/phone", {})[1]["setup"]             # 주소가 없으면 화면이 하는 법부터
