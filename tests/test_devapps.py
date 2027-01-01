"""1.3 가상 기기 앱: 말하기 · 사진 · 회의 녹음 · 녹음 카드 · 게임 (웹앱 127.0.0.1 을 통해, 제미나이는 가짜)."""
import datetime
import http.client
import json
import logging
import threading
import types
import urllib.parse
import wave

import pytest

from hermes import devapps, gate, local, stt, webapp
from hermes.config import Config
from hermes.permit import Permits
from tests import test_gate
from tests.test_stt import KEY, Fake, ok, pcm
from tests.test_vdev import WEB_KEY, web_caller

T0 = datetime.datetime(2026, 12, 18, 10, 0, 0)
OCT = "application/octet-stream"
JPG = b"\xff\xd8\xff\xe0" + b"j" * 100


class Brain(test_gate.FakeBrain):
    agents = {}

    def __init__(self):
        super().__init__()
        self.rows = [{"id": "echo:1", "state": "done", "title": "한가함"}, {"id": "echo:2", "state": "working", "title": "일함"}]

    def state(self):
        return {"v": "x", "now": 1.0, "sessions": [dict(r) for r in self.rows]}

    def tell(self, sid, text):
        self.calls.append(("tell", sid, text))
        return {"echo:1": ("sent", None), "echo:2": ("queued", None)}.get(sid, ("error", "없는 세션이에요"))

    def told(self):
        return [c for c in self.calls if c[0] == "tell"]


@pytest.fixture
def t(tmp_path):
    data = tmp_path / "data"
    brain = Brain()
    box = types.SimpleNamespace(now=T0, clock=1000.0, jobs=[], opened=[])
    cfg = Config(tmp_path / "c.json")
    apps = devapps.Apps(brain, cfg, data=lambda: data, spawn=box.jobs.append, clock=lambda: box.clock,
                        now=lambda: box.now, watch=False, opener=box.opened.append)
    g = tmp_path / "g"
    token = gate.init(g, "192.0.2.9", 47620)
    srv = gate.serve(brain, g, "127.0.0.1", 0)                     # 진짜 기기 문 (새 길은 없어야 함)
    ctx = types.SimpleNamespace(host=lambda: "192.0.2.9", port=lambda: 47620, mdns=lambda: "hermes-pc",
                                fingerprint=lambda: "f" * 43, seen=srv.seen_copy, doctor=list)
    w = webapp.Web(brain, cfg, g, ctx, spawn=lambda f: f(), key=WEB_KEY, apps=apps)
    loc = local.serve(Permits(), "127.0.0.1", 0, "k-local", web=w)
    port = loc.server_address[1]
    call = web_caller(port)

    def run():
        while box.jobs:
            box.jobs.pop(0)()
    box.__dict__.update(call=call, web=lambda *a, **k: call(*a, **k)[:2], dev=test_gate.caller(g, srv.server_address[1], token),
                        brain=brain, apps=apps, data=data, cfg=cfg, port=port, run=run)
    yield box
    for s in (srv, loc):
        s.shutdown()
        s.server_close()


def gemini(monkeypatch, *answers):
    stt.save_key(KEY)
    fake = Fake(*answers)
    monkeypatch.setattr(stt, "HTTP", fake)
    return fake


def huge(port, path, ctype, n):
    """몸통 없이 아주 큰 Content-Length 만 보냄 → 서버가 읽지 않고 바로 답해야 함."""
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.putrequest("POST", path)
    for k, v in (("Cookie", "hermes_web_%d=%s" % (port, WEB_KEY)), ("X-Hermes-Web", "1"),
                 ("Origin", "http://127.0.0.1:%d" % port), ("Content-Type", ctype), ("Content-Length", str(n))):
        c.putheader(k, v)
    c.endheaders()
    r = c.getresponse()
    out = r.status, json.loads(r.read()), r.getheader("Connection")
    c.close()
    return out


# ---- 말하기 ----

def test_voice(t, monkeypatch, caplog):
    fake = gemini(monkeypatch, ok("안녕 하세요"))
    with caplog.at_level(logging.DEBUG):
        assert t.web("POST", "/api/voice", raw=pcm(1), ctype=OCT) == (200, {"text": "안녕 하세요"})
    assert fake.audio() == (16000, 1, stt.louder(pcm(1)))
    assert "안녕" not in caplog.text and KEY not in caplog.text
    stt.save_key("")
    assert t.web("POST", "/api/voice", raw=pcm(1), ctype=OCT) == (409, {"error": stt.NO_KEY})
    assert t.web("POST", "/api/voice", raw=pcm(0.1), ctype=OCT) == (200, {"text": ""})      # 짧음 = 안 보냄


def test_voice_body_checks(t):
    for raw, ct, code in ((b"", OCT, 413), (b"\0" * (devapps.VOICE_MAX + 2), OCT, 413), (pcm(1), "audio/wav", 415),
                          (pcm(1), None, 415), (pcm(1), "application/json", 415)):
        got = t.web("POST", "/api/voice", raw=raw, ctype=ct)
        assert got[0] == code and got[1]["ok"] is False and got[1]["error"], (len(raw), ct)
    assert huge(t.port, "/api/voice", OCT, 50_000_000)[:2] == (413, {"ok": False, "error": "너무 크거나 비었어요 (2880000 바이트까지)"})
    assert t.web("GET", "/api/voice") == (404, {})
    assert t.web("POST", "/api/voice", raw=pcm(1), ctype=OCT, cookie=None)[0] == 401
    assert t.web("POST", "/api/voice", raw=pcm(1), ctype=OCT, xweb=None)[0] == 403
    assert t.web("POST", "/api/voice", raw=pcm(1), ctype=OCT, origin="http://evil.example")[0] == 403


# ---- 사진 ----

def test_photo_to_session(t):
    note = "  도면   " + "가 " * 300                                          # 공백 접고 500 자 (쿼리 200 자 넘음)
    q = "/api/photo?" + urllib.parse.urlencode({"sid": "echo:1", "note": note})
    assert t.web("POST", q, raw=JPG, ctype="image/jpeg") == (200, {"ok": True, "how": "sent", "error": None, "id": "261218_100000"})
    p = (t.data / "photos" / "261218_100000.jpg").resolve()
    assert p.read_bytes() == JPG
    want_note = " ".join(note.split())[:500]
    assert t.brain.told() == [("tell", "echo:1", want_note + "\n\n[Hermes 사진] %s — 기기에서 찍은 사진, 먼저 열어 보세요" % p)]
    del t.brain.calls[:]
    assert t.web("POST", "/api/photo?sid=echo:2", raw=JPG, ctype="image/jpeg") == \
        (200, {"ok": True, "how": "queued", "error": None, "id": "261218_100000_1"})
    p1 = (t.data / "photos" / "261218_100000_1.jpg").resolve()                       # 같은 초 = 다음 번호
    assert t.brain.told() == [("tell", "echo:2", "[Hermes 사진] 기기에서 찍은 사진이에요. 먼저 열어 보세요: %s" % p1)]
    assert t.web("POST", "/api/photo?sid=echo:9", raw=JPG, ctype="image/jpeg") == \
        (409, {"ok": False, "how": "error", "error": "없는 세션이에요", "id": "261218_100000_2"})


def test_photo_moved_keeps_note(t, monkeypatch):
    # 1.6.22 기기 카드가 꽉 차 옮긴 옛 사진 (세션 없음 · pc=1): 찍은 때 · 메모 = 옆 .txt, 디스크에 다 쓴 뒤 대답 (기기가 답을 보고 카드에서 지움)
    import hermes.devapps as da
    synced = []
    monkeypatch.setattr(da.os, "fsync", lambda fd, real=da.os.fsync: (synced.append(1), real(fd))[1])
    q = "/api/photo?" + urllib.parse.urlencode({"pc": "1", "note": "찍은 때 261207_110000 · 칠판"})
    got = t.web("POST", q, raw=JPG, ctype="image/jpeg")
    assert got == (200, {"ok": True, "how": "", "error": None, "id": "261218_100000"})
    assert (t.data / "photos" / "261218_100000.jpg").read_bytes() == JPG
    assert (t.data / "photos" / "261218_100000.txt").read_text(encoding="utf-8") == "찍은 때 261207_110000 · 칠판"
    assert len(synced) >= 2
    got = t.web("POST", "/api/photo?pc=1", raw=JPG, ctype="image/jpeg")                # 메모 없음 = .txt 없음
    assert got[1]["id"] == "261218_100000_1" and not (t.data / "photos" / "261218_100000_1.txt").exists()
    assert t.brain.told() == []


def test_photo_checks(t):
    for q, raw, ct, code in (("?sid=a..b", JPG, "image/jpeg", 400),
                             ("?sid=echo:1", b"GIF89a", "image/jpeg", 400), ("?sid=echo:1", JPG, "image/png", 415),
                             ("?sid=echo:1", b"", "image/jpeg", 413),
                             ("?sid=echo:1&" + "&".join("a%d=1" % i for i in range(9)), JPG, "image/jpeg", 400)):
        got = t.web("POST", "/api/photo" + q, raw=raw, ctype=ct)
        assert got[0] == code and got[1]["ok"] is False and got[1]["error"], q
    assert huge(t.port, "/api/photo?sid=echo:1", "image/jpeg", 8_000_001 + 2_000_000)[0] == 413
    assert t.web("POST", "/api/photo?sid=echo:1", raw=b"\xff\xd8" + b"\0" * 8_000_000, ctype="image/jpeg")[0] == 413
    assert not (t.data / "photos").exists() or not any((t.data / "photos").iterdir())
    assert t.brain.told() == []


# ---- 회의 녹음 ----

def chunk(t, mid, seq, data):
    return t.web("POST", "/api/meet/chunk?id=%s&seq=%d" % (mid, seq), raw=data, ctype=OCT)


def test_meet_flow_to_card_and_send(t, monkeypatch, caplog):
    code, got = t.web("POST", "/api/meet/start", raw=b"")
    assert code == 200 and got == {"ok": True, "id": "261218_100000"}
    mid = got["id"]
    assert t.web("POST", "/api/meet/start")[1]["id"] == "261218_100001"            # 같은 초 = 1 초 뒤 이름
    assert chunk(t, mid, 0, pcm(1, 1)) == (200, {"ok": True, "error": None})
    assert chunk(t, mid, 0, pcm(1, 9)) == (200, {"ok": True, "error": None})       # 다시 온 조각 = 무시
    assert chunk(t, mid, 2, pcm(1, 2)) == (200, {"ok": True, "error": None})       # 빈 칸 하나 = 세기만
    assert chunk(t, mid, 3, b"") == (200, {"ok": True, "error": None})             # 빈 조각도 받음 (막히지 않게)
    assert json.loads((t.data / "meet_parts" / (mid + ".json")).read_text())["gaps"] == 1
    assert chunk(t, "261218_999999", 0, pcm(1))[0] == 409
    for q in ("id=bad&seq=0", "id=%s&seq=x" % mid, "id=%s&seq=-1" % mid, "id=%s" % mid):
        assert t.web("POST", "/api/meet/chunk?" + q, raw=pcm(1), ctype=OCT)[0] == 400, q
    assert t.web("POST", "/api/meet/chunk?id=%s&seq=4" % mid, raw=b"\0" * 2_000_002, ctype=OCT)[0] == 413

    fake = gemini(monkeypatch)                                                      # 끝난 뒤 받아쓰기 없음 (1.6.0)
    assert t.web("POST", "/api/meet/stop", {"id": mid}) == (200, {"ok": True})
    assert len(t.jobs) == 1 and (t.data / "meet_parts" / (mid + ".pcm")).exists()   # 마무리는 뒤에서
    t.run()
    assert fake.calls == []
    w = t.data / "recordings" / ("회의 녹음_%s.wav" % mid)
    with wave.open(str(w)) as f:
        assert (f.getnchannels(), f.getsampwidth(), f.getframerate()) == (1, 2, 16000)
        assert f.readframes(f.getnframes()) == pcm(1, 1) + pcm(1, 2)
    assert not (t.data / "meet_parts" / (mid + ".pcm")).exists() and not (t.data / "meet_parts" / (mid + ".json")).exists()
    assert chunk(t, mid, 3, pcm(1)) == (200, {"ok": True, "error": None})           # 이미 들어간 조각 = 그대로 (1.6.3)
    assert not list((t.data / "meet_parts").glob(mid + "*"))

    card = {"id": mid, "kind": "회의", "who": "", "at": "2026-12-18T10:00:00", "dur": 2, "status": "ready", "step": "",
            "title": "", "gist": [], "todos": [], "decisions": [], "session": "", "sent_to": "", "err": ""}
    st = t.web("GET", "/api/state")[1]
    assert st["recs"] == [card] and st["v"] != "x" and st["sessions"] == t.brain.state()["sessions"]
    assert t.web("GET", "/api/rec?id=" + mid) == (200, {"card": card, "lines": []})
    assert t.dev("GET", "/api/state")[1] == t.brain.state()                         # 진짜 기기 문은 그대로

    assert t.web("POST", "/api/rec", {"id": mid, "act": "send", "sid": "echo:1"}) == \
        (200, {"ok": True, "error": None, "how": "sent"})
    assert t.brain.told() == [("tell", "echo:1", "[녹음 · 12-18 10:00 · 00:02] %s" % w.resolve())]
    assert t.web("GET", "/api/state")[1]["recs"] == []                              # sent = 목록에서 빠짐
    assert t.web("GET", "/api/rec?id=" + mid)[1]["card"]["status"] == "sent"


def test_recs_hand_many(t):
    ids = []
    for k in range(2):
        mid = t.web("POST", "/api/meet/start")[1]["id"]
        chunk(t, mid, 0, pcm(1 + k))
        t.web("POST", "/api/meet/stop", {"id": mid})
        t.run()
        ids.append(mid)
    w = [(t.data / "recordings" / ("회의 녹음_%s.wav" % i)).resolve() for i in ids]
    body = {"ids": ids, "sid": "echo:2", "text": " 둘 다 받아 적어 줘 ", "cid": "c-rec-1"}
    assert t.web("POST", "/api/recs/hand", body) == (200, {"ok": True, "how": "queued", "error": None})
    assert t.brain.told() == [("tell", "echo:2", "둘 다 받아 적어 줘\n\n[녹음 · 12-18 10:00 · 00:01] %s\n"
                                "[녹음 · 12-18 10:00 · 00:02] %s\n(소리 파일 · 받아쓰기는 이 세션에서)" % (w[0], w[1]))]
    assert [t.web("GET", "/api/rec?id=" + i)[1]["card"]["status"] for i in ids] == ["queued", "queued"]
    for bad in ({"ids": [], "sid": "echo:1"}, {"ids": ["x"], "sid": "echo:1"}, {"ids": ids, "sid": "a..b"},
                {"ids": ids * 11, "sid": "echo:1"}, {"ids": ids, "sid": "echo:1", "cid": "한글"}, {"sid": "echo:1"}):
        assert t.web("POST", "/api/recs/hand", bad)[0] == 400, bad
    assert t.web("POST", "/api/recs/hand", {"ids": ["261218_235959"], "sid": "echo:1"})[0] == 404
    assert t.web("POST", "/api/recs/hand", {"ids": ids, "sid": "echo:9"})[1]["error"] == "없는 세션이에요"


def test_gal_hand_many(t):
    got = [t.web("POST", "/api/photo", raw=JPG, ctype="image/jpeg") for _ in range(3)]   # sid 없음 = 저장만
    assert got == [(200, {"ok": True, "how": "", "error": None, "id": i})
                   for i in ("261218_100000", "261218_100000_1", "261218_100000_2")]
    assert t.brain.told() == []
    ps = [(t.data / "photos" / ("%s.jpg" % g[1]["id"])).resolve() for g in got]
    ids = [g[1]["id"] for g in got[:2]]
    assert t.web("POST", "/api/gal/hand", {"ids": ids, "sid": "echo:1", "text": "이 둘 비교"}) == \
        (200, {"ok": True, "how": "sent", "error": None})
    assert t.brain.told() == [("tell", "echo:1", "이 둘 비교\n\n[사진 2 장] 기기에서 찍은 사진이에요. 먼저 열어 보세요:\n%s\n%s"
                                % (ps[0], ps[1]))]
    assert t.web("POST", "/api/gal/hand", {"ids": ["261218_100009"], "sid": "echo:1"})[0] == 404
    for bad in ({"ids": ["../x"], "sid": "echo:1"}, {"ids": "261218_100000", "sid": "echo:1"}, {"ids": ids}):
        assert t.web("POST", "/api/gal/hand", bad)[0] == 400, bad


def test_meet_short_is_dropped(t):
    mid = t.web("POST", "/api/meet/start")[1]["id"]
    chunk(t, mid, 0, pcm(0.5))
    t.web("POST", "/api/meet/stop", {"id": mid})
    t.run()                                                                         # 1 초 미만 = 버림
    assert list((t.data / "meet_parts").iterdir()) == [] and not (t.data / "recordings").exists()
    t.web("POST", "/api/meet/stop", {"id": mid})
    t.run()                                                                         # 두 번 끝내도 됨
    for b in ({"id": "x"}, {}, {"id": 5}):
        assert t.web("POST", "/api/meet/stop", b)[0] == 400


def test_meet_idle_sweep_and_retry(t):
    mid = t.web("POST", "/api/meet/start")[1]["id"]
    chunk(t, mid, 0, pcm(2))
    t.clock += 599
    assert t.apps.sweep() == 1                                                      # 10 분 안 = 그대로
    t.clock += 2
    assert t.apps.sweep() == 0                                                      # 10 분 넘음 = 거기까지로 마무리
    assert [r["status"] for r in t.web("GET", "/api/state")[1]["recs"]] == ["ready"]
    t.apps._mark(mid, status="failed", err="PC 의 Collo 가 처리 중에 꺼졌어요")                 # 옛 판 실패 카드
    assert t.web("POST", "/api/rec", {"id": mid, "act": "send", "sid": "echo:1"})[0] == 409
    assert t.web("POST", "/api/rec", {"id": mid, "act": "retry"}) == (200, {"ok": True, "error": None, "how": ""})
    c = t.web("GET", "/api/rec?id=" + mid)[1]["card"]
    assert (c["status"], c["err"]) == ("ready", "")                                 # 파일이 있으면 바로 ready
    assert t.web("POST", "/api/rec", {"id": mid, "act": "retry"})[0] == 409
    (t.data / "recordings" / ("회의 녹음_%s.wav" % mid)).unlink()
    t.apps._mark(mid, status="failed")
    t.web("POST", "/api/rec", {"id": mid, "act": "retry"})
    c = t.web("GET", "/api/rec?id=" + mid)[1]["card"]
    assert (c["status"], c["err"]) == ("failed", "녹음 파일이 없어요")


def test_rec_queued_then_sent(t):
    mid = t.web("POST", "/api/meet/start")[1]["id"]
    chunk(t, mid, 0, pcm(1.5))
    t.web("POST", "/api/meet/stop", {"id": mid})
    t.run()
    v1 = t.web("GET", "/api/state")[1]["v"]
    assert t.web("POST", "/api/rec", {"id": mid, "act": "send", "sid": "echo:2"}) == \
        (200, {"ok": True, "error": None, "how": "queued"})
    assert " · 00:02] " in t.brain.told()[0][2]                                      # 1.5 초 → 2 초로 반올림
    st = t.web("GET", "/api/state")[1]
    assert [(r["status"], r["sent_to"]) for r in st["recs"]] == [("queued", "echo:2")] and st["v"] != v1
    t.brain.rows[1]["state"] = "done"                                               # 차례 끝 = 대기 글이 들어감
    assert t.web("GET", "/api/state")[1]["recs"] == []
    assert t.web("GET", "/api/rec?id=" + mid)[1]["card"]["status"] == "sent"


def test_rec_errors_and_done(t, monkeypatch):
    t.apps._save({"id": "261217_090000", "kind": "회의", "who": "", "at": "2026-12-17T09:00:00", "dur": 5,
                  "status": "ready", "step": "", "title": "옛", "gist": [], "todos": [], "decisions": [], "session": "",
                  "sent_to": "", "err": "", "added": "2026-12-17T09:00:00"})
    assert t.web("GET", "/api/rec?id=261217_090000")[1]["lines"] == []
    for q in ("id=999999_999999", "id=../x", "", "id=ib123"):
        assert t.web("GET", "/api/rec?" + q) == (404, {}), q
    assert t.web("POST", "/api/rec", {"id": "999999_999999", "act": "done"})[0] == 404
    assert t.web("POST", "/api/rec", {"id": "261217_090000", "act": "nope"})[0] == 400
    assert t.web("POST", "/api/rec", {"id": "261217_090000", "act": "send", "sid": "a..b"})[0] == 400
    assert t.web("POST", "/api/rec", {"id": "261217_090000", "act": "send"})[0] == 409
    assert t.web("POST", "/api/rec", {"id": "261217_090000", "act": "retry"})[0] == 409
    assert t.web("POST", "/api/rec", {"id": "261217_090000", "act": "send", "sid": "echo:9"}) == \
        (409, {"ok": False, "error": "없는 세션이에요", "how": "error"})
    assert t.web("POST", "/api/rec", raw=b"id=1", ctype="text/plain")[0] == 400
    assert len(t.web("GET", "/api/state")[1]["recs"]) == 1
    assert t.web("POST", "/api/rec", {"id": "261217_090000", "act": "done"}) == (200, {"ok": True, "error": None, "how": ""})
    assert t.web("GET", "/api/state")[1]["recs"] == []


def test_recs_window_and_order(t):
    for d in range(14):                                                             # 하루에 하나씩, 12/04 ~ 12/17
        at = T0 - datetime.timedelta(days=14 - d)
        t.apps._save({"id": at.strftime("%y%m%d_%H%M%S"), "kind": "회의", "who": "", "at": at.isoformat(), "dur": 1,
                      "status": ("ready", "failed", "working", "queued", "sent", "done", "hidden")[d % 7], "sent_to": "echo:2",
                      "added": at.isoformat()})
    recs = t.web("GET", "/api/state")[1]["recs"]                                  # 7 일 안 · 보일 상태만 · 새것 먼저
    assert [(r["at"][:10], r["status"]) for r in recs] == [("2026-12-14", "queued"), ("2026-12-13", "working"),
                                                           ("2026-12-12", "failed"), ("2026-12-11", "ready")]
    assert all(set(r) == set(devapps.REC_KEYS) for r in recs)
    for i in range(12):                                                             # 최신 10 장까지
        at = T0 - datetime.timedelta(minutes=i + 1)
        t.apps._save({"id": at.strftime("%y%m%d_%H%M%S"), "kind": "회의", "at": at.isoformat(), "status": "ready",
                      "added": at.isoformat()})
    recs = t.web("GET", "/api/state")[1]["recs"]
    assert [r["at"][11:16] for r in recs] == ["09:%02d" % (59 - i) for i in range(10)]


def test_boot_marks_interrupted_cards(t):
    t.apps._save({"id": "261218_090000", "kind": "회의", "at": "2026-12-18T09:00:00", "status": "working", "step": "요약 중",
                  "added": "2026-12-18T09:00:00"})
    t.apps.boot()
    c = t.web("GET", "/api/rec?id=261218_090000")[1]["card"]
    assert (c["status"], c["step"], c["err"]) == ("failed", "", "PC 의 Collo 가 처리 중에 꺼졌어요")


# ---- 게임 ----

@pytest.fixture
def roms(t):
    d = t.data / "games"
    d.mkdir(parents=True)
    (d / "Zelda.gba").write_bytes(b"Z" * 300)
    (d / "advance.gba").write_bytes(b"A" * 100)
    (d / "notes.txt").write_text("x")
    (d / "dir.gba").mkdir()
    return d


def gfile(name, slot, kind):
    return "/api/games/file?" + urllib.parse.urlencode({"name": name, "slot": slot, "kind": kind})


def test_games_list_and_rom(t, roms):
    assert t.web("GET", "/api/games") == (200, {"games": [{"name": "Zelda.gba", "size": 300, "slots": []},
                                                          {"name": "advance.gba", "size": 100, "slots": []}]})
    code, raw, h = t.call("GET", "/api/games/rom?name=Zelda.gba")
    assert code == 200 and raw == b"Z" * 300 and h["Content-Type"] == OCT
    for n in ("../Zelda.gba", "notes.txt", "none.gba", "dir.gba", "zelda.gba", "", "saves", "Zelda.gba:x"):
        assert t.web("GET", "/api/games/rom?name=" + n) == (404, {}), n
    assert t.web("POST", "/api/games", {})[0] == 404 and t.web("POST", "/api/games/rom", {})[0] == 404


def test_game_save_slots(t, roms):
    p = gfile("Zelda.gba", 1, "sav")
    assert t.web("GET", p) == (404, {})
    assert t.web("POST", p, raw=b"save-1", ctype=OCT) == (200, {"ok": True, "error": None})
    f = roms / "saves" / "Zelda" / "1.sav"
    assert f.read_bytes() == b"save-1" and t.call("GET", p)[1] == b"save-1"
    m = f.stat().st_mtime_ns
    assert t.web("POST", p, raw=b"save-1", ctype=OCT)[0] == 200                     # 같은 내용 = 안 씀
    assert f.stat().st_mtime_ns == m and not f.with_name("1.sav.bak").exists()
    assert t.web("POST", p, raw=b"save-2", ctype=OCT)[0] == 200
    assert f.read_bytes() == b"save-2" and f.with_name("1.sav.bak").read_bytes() == b"save-1"   # 앞 것 하나
    assert t.web("POST", gfile("Zelda.gba", 99, "state"), raw=b"s" * 2_000_001, ctype=OCT)[0] == 200
    assert t.web("POST", gfile("Zelda.gba", 2, "sav"), raw=b"s" * 2_000_001, ctype=OCT)[0] == 413
    g = t.web("GET", "/api/games")[1]["games"][0]
    assert [(s["n"], s["sav"], s["state"]) for s in g["slots"]] == [(1, True, False), (99, False, True)]
    assert all(isinstance(s["at"], int) and s["at"] > 0 for s in g["slots"])
    assert not list((roms / "saves" / "Zelda").glob("*.tmp"))


def test_game_save_checks(t, roms):
    for name, slot, kind in (("none.gba", 1, "sav"), ("Zelda.gba", 0, "sav"), ("Zelda.gba", 100, "sav"),
                             ("Zelda.gba", "x", "sav"), ("Zelda.gba", "-1", "sav"), ("Zelda.gba", 1, "rom"),
                             ("../Zelda.gba", 1, "sav"), ("notes.txt", 1, "sav")):
        assert t.web("POST", gfile(name, slot, kind), raw=b"x", ctype=OCT) == (409, {"ok": False, "error": "없는 게임 · 칸"})
        assert t.web("GET", gfile(name, slot, kind)) == (404, {})
    assert t.web("POST", gfile("Zelda.gba", 1, "sav"), raw=b"x", ctype="text/plain")[0] == 415
    assert t.web("POST", gfile("Zelda.gba", 1, "sav"), raw=b"", ctype=OCT)[0] == 413
    assert huge(t.port, gfile("Zelda.gba", 1, "state"), OCT, 100_000_000)[0] == 413
    assert not (roms / "saves").exists()


def test_game_save_one_at_a_time(t, roms):
    p, outs = gfile("advance.gba", 3, "state"), []
    datas = [bytes([i]) * 300_000 for i in range(6)]
    ths = [threading.Thread(target=lambda d=d: outs.append(t.web("POST", p, raw=d, ctype=OCT)[0])) for d in datas]
    for th in ths:
        th.start()
    for th in ths:
        th.join(20)
    assert outs == [200] * 6
    f = roms / "saves" / "advance" / "3.state"
    assert f.read_bytes() in datas and not f.with_name("3.state.tmp").exists()


# ---- 웹앱 설정 · 검사 ----

def test_web_stt_key_and_check(t, monkeypatch, caplog):
    with caplog.at_level(logging.DEBUG):
        code, raw, h = t.call("POST", "/api/web/stt_key", {"key": KEY})
    assert code == 200 and raw == {"ok": True, "stt": {"key": "set", "model": "gemini-flash-latest"}}
    assert KEY not in json.dumps(raw) and KEY not in caplog.text
    assert stt.key() == (KEY, "set")
    assert t.web("GET", "/api/web/state")[1]["stt"] == {"key": "set", "model": "gemini-flash-latest"}
    assert KEY not in json.dumps(t.web("GET", "/api/web/state")[1], ensure_ascii=False)
    for b in ({"key": "short"}, {"key": "has spaces in the key 123"}, {"key": "x" * 201}):
        assert t.web("POST", "/api/web/stt_key", b)[0] == 400
    assert t.web("POST", "/api/web/stt_key", {"key": 5})[0] == 400 and t.web("POST", "/api/web/stt_key", {})[0] == 400
    assert stt.key() == (KEY, "set")
    fake = Fake((200, b"{}"))
    monkeypatch.setattr(stt, "HTTP", fake)
    assert t.web("POST", "/api/web/stt_check", {}) == (200, {"ok": True, "error": None})
    assert fake.calls[0]["headers"]["x-goog-api-key"] == KEY
    monkeypatch.setattr(stt, "HTTP", Fake((400, json.dumps({"error": {"message": "API key not valid."}}).encode())))
    assert t.web("POST", "/api/web/stt_check", {}) == (502, {"ok": False, "error": "제미나이 키가 안 맞아요 · PC 웹앱 「받아쓰기」 에서 다시 넣어 주세요 (HTTP 400: API key not valid.)"})
    assert t.web("POST", "/api/web/stt_key", {"key": "  "}) == (200, {"ok": True, "stt": {"key": "", "model": "gemini-flash-latest"}})
    monkeypatch.setenv("GEMINI_API_KEY", KEY + "env")
    assert t.web("GET", "/api/web/state")[1]["stt"]["key"] == "env"
    monkeypatch.delenv("GEMINI_API_KEY")
    assert t.web("POST", "/api/web/stt_check", {}) == (409, {"ok": False, "error": stt.NO_KEY})
    assert t.web("POST", "/api/web/stt_key", {"key": KEY}, origin="http://evil.example")[0] == 403
    assert t.web("POST", "/api/web/stt_key", {"key": KEY}, cookie=None)[0] == 401
    assert stt.key() == ("", "")


def test_web_games_open(t, roms):
    st = t.web("GET", "/api/web/state")[1]["games"]
    assert st == {"dir": str(roms.resolve()), "n": 2}
    assert t.web("POST", "/api/web/games_open", {}) == (200, {"ok": True})
    assert t.opened == [str(roms.resolve())] and (roms / "saves").is_dir()
    assert t.web("POST", "/api/web/games_open", {}, origin=None)[0] == 403
    t.apps.opener = None
    assert t.web("POST", "/api/web/games_open", {})[0] == 409


def test_app_paths_need_web_key_and_header(t):
    reqs = [("GET", p, None, None) for p in ("/api/rec?id=261218_100000", "/api/games", "/api/games/rom?name=a.gba",
                                             gfile("a.gba", 1, "sav"))]
    reqs += [("POST", p, raw, ct) for p, raw, ct in (
        ("/api/voice", pcm(1), OCT), ("/api/photo?sid=echo:1", JPG, "image/jpeg"), ("/api/meet/start", b"", None),
        ("/api/meet/chunk?id=261218_100000&seq=0", pcm(1), OCT), ("/api/meet/stop", b'{"id": "261218_100000"}', "application/json"),
        ("/api/rec", b'{"id": "261218_100000", "act": "done"}', "application/json"), (gfile("a.gba", 1, "sav"), b"x", OCT))]
    for m, p, raw, ct in reqs:
        assert t.web(m, p, raw=raw, ctype=ct, cookie=None)[0] == 401, p
        assert t.web(m, p, raw=raw, ctype=ct, cookie="hermes_web_%d=nope" % t.port)[0] == 401, p
        assert t.web(m, p, raw=raw, ctype=ct, xweb=None)[0] == 403, p
        assert t.web(m, p, raw=raw, ctype=ct, host="evil.example:%d" % t.port)[0] == 403, p
        if m == "POST":
            assert t.web(m, p, raw=raw, ctype=ct, origin=None)[0] == 403, p
            assert t.web(m, p, raw=raw, ctype=ct, origin="http://evil.example")[0] == 403, p
        assert t.dev(m, p, raw=b"{}" if m == "POST" else None)[0] == 404, p                 # 진짜 기기 문엔 없음
    assert not t.data.exists() or not any(t.data.rglob("*.*"))                               # 아무것도 안 씀
    assert t.brain.calls == []
    for m, p in (("POST", "/api/games"), ("GET", "/api/meet/start"), ("GET", "/api/photo"), ("PUT", "/api/rec")):
        assert t.web(m, p, raw=b"{}", ctype="application/json")[0] in (404, 501), (m, p)
