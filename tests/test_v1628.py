"""1.6.28 세션마다 색: 저절로 (안 쓰는 첫 색) · 한 번 받으면 그대로 · 웹앱에서 바꾸기 · 세션 목록 두 주소에 color."""
import json
import re
from pathlib import Path

from hermes import colors
from hermes.colors import KEYS, Colors
from hermes.config import Config
from hermes.sessions import Brain
from tests.test_v1626_stop import PC, T
from tests.test_webapp import app  # noqa: F401  (시험 틀)

ROOT = Path(__file__).resolve().parent.parent
HEX = {"orange": "#e8590c", "blue": "#2f6fed", "green": "#2e9e5b", "purple": "#8b5cf6", "pink": "#e64980", "yellow": "#f2b705"}


class Ag:
    """세션 줄만 주는 어댑터 (own = 기기에서 연 세션, 나머지 = 고른 PC 세션)."""
    kind, name, label = "claude", "", "클로드"

    def __init__(self, key="claude", ids=(), own=()):
        self.key, self.ids, self.own = key, list(ids), list(own)

    def status(self):
        return "ready", ""

    def sessions(self):
        return [{"id": s, "title": s, "state": "done", "age": 0} for s in self.own] + \
            [{"id": s, "title": s, "state": "done", "age": 0, "picked": True} for s in self.ids]


def brain(tmp_path, *agents):
    cfg = Config(tmp_path / "config.json")
    for a in agents:
        cfg.set_agent(a.key, on=True)
    return Brain(list(agents), cfg, spawn=lambda f: f(), colors=Colors(tmp_path / "colors.json"))


def of(b):
    return {r["id"]: r.get("color") for r in b.state()["sessions"]}


def test_first_free_color_then_least_used(tmp_path):
    c = Colors(tmp_path / "c.json")
    ids = ["claude:%d" % i for i in range(8)]
    c.give(ids[:2])
    assert [c.get(i) for i in ids[:2]] == ["orange", "blue"]
    assert c.get("claude:없음") == "orange"                      # 색 없음 = 주황
    c.give([ids[1], ids[2]])                                     # 0 은 내려감 → 주황이 빔
    assert c.get(ids[2]) == "orange" and c.get(ids[1]) == "blue" and c.get(ids[0]) == "orange"
    d = Colors(tmp_path / "d.json")
    d.give(ids)
    assert [d.get(i) for i in ids] == list(KEYS) + ["orange", "blue"]
    d.set(ids[1], "pink")                                        # 파랑 하나 (7 번) · 나머지 하나씩 · 주황 · 분홍 둘
    d.give(ids + ["claude:8"])
    assert d.get("claude:8") == "blue"


def test_color_stays_after_restart_and_bad_file(tmp_path):
    p = tmp_path / "c.json"
    c = Colors(p)
    c.give(["claude:a", "claude:b"])
    c.set("claude:a", "pink")
    c = Colors(p)
    c.give(["claude:b"])
    c.give(["claude:b", "claude:a"])
    assert (c.get("claude:a"), c.get("claude:b")) == ("pink", "blue")
    p.write_text(json.dumps({"claude:a": "red", "claude:b": 3, "claude:c": "green"}), encoding="utf-8")
    c = Colors(p)
    assert (c.get("claude:a"), c.get("claude:b"), c.get("claude:c")) == ("orange", "orange", "green")
    p.write_text("[", encoding="utf-8")
    assert Colors(p).get("claude:c") == "orange"


def test_cap_drops_old_but_not_shown(tmp_path, monkeypatch):
    monkeypatch.setattr(colors, "MAX", 3)
    c = Colors(tmp_path / "c.json")
    c.give(["claude:keep"])
    c.set("claude:keep", "pink")
    for i in range(5):
        c.give(["claude:keep", "claude:%d" % i])
    c.set("claude:x", "green")
    got = json.loads((tmp_path / "c.json").read_text(encoding="utf-8"))
    assert got["claude:keep"] == "pink" and got["claude:x"] == "green" and len(got) == 3


def test_write_failure_keeps_list_alive(tmp_path, monkeypatch):
    def boom(*a):
        raise OSError("꽉 참")
    monkeypatch.setattr(colors, "write_atomic", boom)
    c = Colors(tmp_path / "c.json")
    c.give(["claude:a", "claude:b"])
    assert c.get("claude:b") == "blue"


def test_state_gives_color_and_v_changes(tmp_path):
    a, b2 = Ag(ids=["p1", "p2"], own=["o1"]), Ag("claude2", ids=["p1"])
    b = brain(tmp_path, a, b2)
    got = of(b)
    assert set(got) == {"claude:o1", "claude:p1", "claude:p2", "claude2:p1"}
    assert got["claude:o1"] == "orange" and "claude:o1" not in b.colors._d     # 기기에서 연 세션 = 색 없음 = 주황
    assert (got["claude:p1"], got["claude:p2"], got["claude2:p1"]) == KEYS[:3]  # 계정이 달라도 안 겹침
    assert not any("picked" in r for r in b.state()["sessions"])
    v = b.state()["v"]
    assert of(b) == got and b.state()["v"] == v
    b.colors.set("claude:p1", "yellow")
    assert of(b)["claude:p1"] == "yellow" and b.state()["v"] != v
    b.colors = None                                              # 색 저장소가 없는 뇌 = 칸 없음 (기기는 주황)
    assert of(b)["claude:p1"] is None


def _pc(app, monkeypatch, on):
    monkeypatch.setattr(app.claude, "history", lambda limit=40: [
        {"id": s, "title": s, "cwd": "", "mtime": 1, "picked": s in on, "state": "done"} for s in ("s1", "s2", "s3")])
    return {r["id"]: r["color"] for r in app.jcall("GET", "/api/web/sessions")[1]["sessions"]}


def test_web_sessions_color_without_device_poll(app, monkeypatch):
    """관제탑은 /api/web/sessions 만 읽음 → 거기서도 색을 줌. 안 띄운 세션 = 주황, 저장 안 함."""
    assert _pc(app, monkeypatch, ("s2", "s3")) == {"s1": "orange", "s2": "orange", "s3": "blue"}
    assert _pc(app, monkeypatch, ("s1", "s2", "s3")) == {"s1": "green", "s2": "orange", "s3": "blue"}


def test_picked_pc_session_gets_color_end_to_end(tmp_path):
    """진짜 어댑터: 고른 PC 세션 줄에 color."""
    t = T(tmp_path)
    t.brain.colors = Colors(tmp_path / "colors.json")
    assert t.row()["color"] == "orange" and "picked" not in t.row()
    assert json.loads((tmp_path / "colors.json").read_text(encoding="utf-8")) == {"claude:" + PC: "orange"}


def test_web_color_change(app, monkeypatch):
    _pc(app, monkeypatch, ("s1", "s2"))
    ok = {"agent": "claude", "id": "s1", "color": "purple"}
    assert app.jcall("POST", "/api/web/color", ok) == (200, {"ok": True})
    assert _pc(app, monkeypatch, ("s1", "s2")) == {"s1": "purple", "s2": "blue", "s3": "orange"}
    assert app.jcall("POST", "/api/web/color", dict(ok, agent="nope"))[0] == 404
    for bad in (dict(ok, color="red"), dict(ok, color=None), dict(ok, color=["blue"]), dict(ok, id="../x"), dict(ok, agent=3), {}):
        assert app.call("POST", "/api/web/color", bad)[0] == 400, bad
    assert app.call("POST", "/api/web/color", ok, origin="http://evil.example")[0] == 403
    assert app.call("POST", "/api/web/color", ok, xweb=None)[0] == 403
    assert app.call("POST", "/api/web/color", ok, cookie=None)[0] == 401
    app.brain.colors = None
    assert app.jcall("POST", "/api/web/color", ok)[0] == 404


def test_same_colors_everywhere():
    """뇌 · 가짜 기기 · 웹앱이 같은 키 · 같은 차례 · 같은 값."""
    assert list(HEX) == list(KEYS)
    for f in ("hermes/web/device.js", "web-src/src/app/bits.tsx"):
        src = (ROOT / f).read_text(encoding="utf-8")
        got = re.findall(r'(orange|blue|green|purple|pink|yellow)\b[^#\n]{0,24}"(#[0-9a-fA-F]{6})"', src[src.index("SES_COLOR"):])[:6]
        assert [(k, h.lower()) for k, h in got] == list(HEX.items()), f
