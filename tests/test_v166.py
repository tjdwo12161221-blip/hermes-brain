"""1.6.6 실물 기기에도 녹음 목록 · 제어 앱 녹음 목록 (전부 · 듣기 · 이름)."""
import http.client

from tests.test_devapps import WEB_KEY, t  # noqa: F401  (t = 시험 틀)
from tests.test_v165 import BODY, put


def ask(t, mid, rng=None, cookie=True, method="GET"):
    h = {"Host": "127.0.0.1:%d" % t.port}
    if cookie:
        h["Cookie"] = "hermes_web_%d=%s" % (t.port, WEB_KEY)
    if rng:
        h["Range"] = rng
    c = http.client.HTTPConnection("127.0.0.1", t.port, timeout=10)
    c.request(method, "/api/rec/sound?id=" + mid, headers=h)
    r = c.getresponse()
    out = r.status, r.read(), dict(r.getheaders())
    c.close()
    return out


def test_real_device_gets_the_same_recs(t):
    t.brain.devapps = t.apps
    before = t.dev("GET", "/api/state")[1]
    assert before["recs"] == []
    mid = put(t, 0, BODY)[1]["id"]
    after = t.dev("GET", "/api/state")[1]
    assert after["recs"] == t.web("GET", "/api/state")[1]["recs"] and after["recs"][0]["id"] == mid
    code, obj = t.dev("POST", "/api/rec", {"id": mid, "act": "send", "sid": "echo:1"})
    assert code == 200 and obj["ok"]
    assert t.dev("GET", "/api/state")[1]["recs"] == []
    for p in ("/api/recs", "/api/rec/sound?id=" + mid):          # 전부 보기 · 소리 = 제어 앱만
        assert t.dev("GET", p)[0] == 404


def test_all_list_keeps_sent_and_done(t):
    a, b = (put(t, 0, BODY, key=k * 16)[1]["id"] for k in ("aa", "bb"))
    t.web("POST", "/api/recs/hand", {"ids": [a], "sid": "echo:1"})
    t.web("POST", "/api/rec", {"id": b, "act": "done"})
    assert t.web("GET", "/api/state")[1]["recs"] == []
    L = {r["id"]: r for r in t.web("GET", "/api/recs")[1]["recs"]}
    assert (L[a]["status"], L[a]["sent_to"], L[b]["status"]) == ("sent", "echo:1", "done") and L[a]["size"] == len(BODY)
    assert t.web("POST", "/api/recs/hand", {"ids": [b], "sid": "echo:1"})[1]["ok"]      # 치운 것도 다시 보냄
    (t.data / "recordings" / ("폰 녹음_%s.m4a" % a)).unlink()
    assert {r["id"]: r["size"] for r in t.web("GET", "/api/recs")[1]["recs"]}[a] == 0


def test_name(t):
    mid = put(t, 0, BODY)[1]["id"]
    assert t.web("POST", "/api/rec", {"id": mid, "act": "name", "title": "  감리\n회의 " + "가" * 99})[1]["ok"]
    title = t.web("GET", "/api/recs")[1]["recs"][0]["title"]
    assert title.startswith("감리 회의 가") and len(title) == 60
    t.web("POST", "/api/rec", {"id": mid, "act": "name", "title": "감리 회의"})
    t.web("POST", "/api/recs/hand", {"ids": [mid], "sid": "echo:1"})
    assert t.brain.told()[0][2].startswith("[폰 녹음 · 감리 회의 · ")
    assert t.web("POST", "/api/rec", {"id": mid, "act": "name", "title": 3})[0] == 400
    assert t.web("POST", "/api/rec", {"id": mid, "act": "name", "title": ""})[1]["ok"]


def test_sound_in_parts(t, monkeypatch):
    from hermes import devapps
    mid = put(t, 0, BODY)[1]["id"]
    n = len(BODY)
    code, data, h = ask(t, mid)
    assert (code, data, h["Content-Type"], h["Accept-Ranges"]) == (200, BODY, "audio/mp4", "bytes")
    code, data, h = ask(t, mid, "bytes=0-1")                     # 사파리가 맨 처음 묻는 모양
    assert (code, data, h["Content-Range"]) == (206, BODY[:2], "bytes 0-1/%d" % n)
    monkeypatch.setattr(devapps, "SOUND_PART", 1000)
    code, data, h = ask(t, mid, "bytes=500-")
    assert (code, data, h["Content-Range"]) == (206, BODY[500:1500], "bytes 500-1499/%d" % n)
    assert ask(t, mid)[0] == 206                                 # 큰 파일을 통째로 읽지 않음
    assert ask(t, mid, "bytes=%d-" % n)[0] == 416
    assert ask(t, mid, "bytes=9-3")[1] == b""


def test_sound_needs_cookie_and_a_real_card(t):
    mid = put(t, 0, BODY)[1]["id"]
    assert ask(t, mid, cookie=False)[0] == 401
    assert ask(t, mid, method="POST")[0] == 403                  # 머리말 없이 되는 건 GET 하나
    for x in ("../x", "261223_000000", ""):
        assert ask(t, x)[0] == 404
