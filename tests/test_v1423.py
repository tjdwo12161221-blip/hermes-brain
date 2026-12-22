"""1.4.23: 허락 바뀔 내용 · 끝나면 알림 (종) · 회의 실시간 자막 · 실물 기기 문의 기기 앱 길."""
import http.client
import json
import ssl

from hermes import permit, stt
from tests.test_devapps import OCT, chunk, gemini, t  # noqa: F401  (t = 픽스처)
from tests.test_sessions import Clock, Fake, brain, cfg
from tests.test_stt import ok, pcm


# ---- 허락 바뀔 내용 ----

def test_change_lines(tmp_path):
    assert permit.change_lines("Edit", {"old_string": "a\nb", "new_string": "a\nc\nd"}) == ["−1 +2 줄", "− b", "+ c", "+ d"]
    assert permit.change_lines("Edit", {"old_string": "x", "new_string": "y", "replace_all": True})[0] == "−1 +1 줄 · 전부 바꿈"
    assert permit.change_lines("MultiEdit", {"edits": [{"old_string": "a", "new_string": "b"}, "이상한 칸",
                                                       {"old_string": "c", "new_string": ""}]})[0] == "−2 +1 줄 · 2 군데"
    f = tmp_path / "f.txt"
    f.write_text("하나\n둘\n셋\n", encoding="utf-8")
    assert permit.change_lines("Write", {"file_path": str(f), "content": "하나\n두울\n셋\n"}) == \
        ["덮어쓰기 · −1 +1 줄", "− 둘", "+ 두울"]
    assert permit.change_lines("Write", {"file_path": str(tmp_path / "새.txt"), "content": "\n" * 20})[:3] == \
        ["새 파일 · 20 줄", "+ (빈 줄)", "+ (빈 줄)"]
    assert len(permit.change_lines("Write", {"file_path": str(tmp_path / "n"), "content": "\n" * 20})) == permit.WHAT_N
    assert permit.change_lines("NotebookEdit", {"edit_mode": "delete", "new_source": "x"}) == ["칸 지움"]
    assert permit.change_lines("Bash", {"command": "ls"}) == []
    assert permit.change_lines("Edit", {"old_string": 3}) == ["−0 +0 줄"]
    # slim → make_req 로 기기 줄까지
    show, _ = permit.slim("Edit", {"file_path": "a.py", "old_string": "x", "new_string": "y" * 300})
    req = permit.make_req("q", "Edit", show)
    assert req["what"][0] == "−1 +1 줄" and len(req["what"][2]) == permit.WHAT_W
    assert "what" not in permit.make_req("q", "Bash", permit.slim("Bash", {"command": "ls"})[0])


# ---- 끝나면 알림 (종) ----

def test_bell_rings_once_when_done(tmp_path):
    a = Fake("aa", rows=[{"id": "1", "title": "일", "state": "working", "text": ""}])
    clk = Clock()
    br = brain([a], cfg(tmp_path, aa=True), clock=clk)
    rung = []
    br.on_ring = rung.append
    assert br.set_bell("zz:1", True) == "없는 세션이에요"
    st = br.state()
    assert "rang" not in st and "bell" not in st["sessions"][0]
    assert br.set_bell("aa:1", True) is None
    st2 = br.state()
    assert st2["sessions"][0]["bell"] is True and st2["v"] != st["v"]
    a._rows[0].update(state="done", text="긴 답\n▸ 요약: 도면 다 고침\n▸ 다음: 끝")
    clk.t = 1010.0
    st3 = br.state()
    assert st3["rang"] == {"at": 1010.0, "id": "aa:1", "title": "일", "text": "도면 다 고침"}
    assert "bell" not in st3["sessions"][0] and [r["id"] for r in rung] == ["aa:1"] and br.bells == set()
    assert br.state()["rang"]["at"] == 1010.0 and len(rung) == 1            # 한 번만
    # 이미 끝난 세션에 켜 두면 다음 끝에서 울림 · 끄기
    assert br.set_bell("aa:1", True) is None and br.state()["sessions"][0]["bell"] is True
    assert br.set_bell("aa:1", False) is None and "bell" not in br.state()["sessions"][0]


def test_bell_push_skips_double(tmp_path):
    from hermes import webpush
    sent = []

    class B:
        full = {}

        def __init__(self):
            self.rows = [{"id": "aa:1", "state": "working", "title": "일"}]

        def state(self):
            return {"sessions": [dict(r) for r in self.rows]}

        def settings(self):
            return {"alerts": "important"}                          # 끝은 원래 안 보내는 설정이어도

    b = B()
    p = webpush.Push(b, tmp_path, clock=lambda: 100.0, post=lambda url, body, h: sent.append(url) or 201)
    p.subs = lambda: [{"endpoint": "https://fcm.googleapis.com/x", "p256dh": "p", "auth": "a"}]
    p.send = lambda s, obj: sent.append(obj)
    p.tick()
    b.rows[0]["state"] = "done"
    p._sent[("aa:1", "done", None)] = 100.0                         # ring 이 남긴 표시 (보내기는 스레드라 따로 봄)
    assert p.tick() == 0


# ---- 회의 실시간 자막 ----

def test_live_captions(t, monkeypatch):
    mid = t.web("POST", "/api/meet/start", raw=b"")[1]["id"]
    assert t.web("GET", "/api/meet/live?id=" + mid) == (200, {"ok": True, "lines": [], "n": 0, "err": "", "lag": 0})
    assert chunk(t, mid, 0, pcm(3))[0] == 200 and t.jobs == []                     # 6 초 전 = 안 부름
    fake = gemini(monkeypatch, ok("안녕하세요\n\n오늘 일정은 화요일입니다"), ok("네 좋습니다"))
    chunk(t, mid, 1, pcm(4))
    assert len(t.jobs) == 1
    t.run()
    code, got = t.web("GET", "/api/meet/live?id=%s&n=0" % mid)
    assert code == 200 and got["lines"] == [{"n": 1, "t": 0.0, "x": "안녕하세요"}, {"n": 2, "t": 0.0, "x": "오늘 일정은 화요일입니다"}]
    assert got["lag"] == 0 and fake.audio()[2] == stt.louder(pcm(3) + pcm(4))
    chunk(t, mid, 2, pcm(6))
    t.run()
    body = fake.calls[1]["body"]["contents"][0]["parts"][0]["text"]
    assert "오늘 일정은 화요일입니다" in body and "다시 쓰지 말 것" in body                    # 앞 자막 참고
    assert t.web("GET", "/api/meet/live?id=%s&n=2" % mid)[1]["lines"] == [{"n": 3, "t": 7.0, "x": "네 좋습니다"}]
    gemini(monkeypatch, (429, b"{}"))
    chunk(t, mid, 3, pcm(7))
    t.run()
    got = t.web("GET", "/api/meet/live?id=%s&n=3" % mid)[1]
    assert got["lines"] == [] and got["err"].startswith("제미나이 오류 (HTTP 429)") and got["lag"] == 7.0
    chunk(t, mid, 4, pcm(1))
    assert t.jobs == []                                                            # 쉬는 중
    assert t.web("GET", "/api/meet/live?id=bad")[0] == 400


def test_live_skips_backlog(t, monkeypatch):
    mid = t.web("POST", "/api/meet/start", raw=b"")[1]["id"]
    fake = gemini(monkeypatch, ok("끝 부분"))
    t.apps._live[mid] = {"cur": 0, "lines": [], "n": 0, "busy": True, "err": "", "until": 0.0}   # 앞 것이 도는 중
    chunk(t, mid, 0, pcm(40))
    t.apps._live[mid]["busy"] = False
    chunk(t, mid, 1, pcm(1))
    t.run()
    assert len(fake.audio()[2]) == 12 * stt.BPS                                    # 밀림 = 끝 12 초만
    assert t.web("GET", "/api/meet/live?id=%s" % mid)[1]["lines"][0]["t"] == 29.0


def test_live_no_key(t, monkeypatch):
    mid = t.web("POST", "/api/meet/start", raw=b"")[1]["id"]
    chunk(t, mid, 0, pcm(7))
    t.run()
    assert t.web("GET", "/api/meet/live?id=" + mid)[1]["err"] == stt.NO_KEY


# ---- 실물 기기 문 = 기기 앱 길 ----

def test_gate_device_apps(t, monkeypatch):
    assert t.dev("POST", "/api/meet/start", {})[0] == 404                          # devapps 안 붙이면 그대로 없음
    t.brain.devapps = t.apps
    code, got = t.dev("POST", "/api/meet/start", {})
    assert code == 200 and got["ok"] is True
    mid = got["id"]
    g = t.dev.__closure__                                                          # 같은 인증서 · 토큰으로 이진 본문
    ctx = next(c.cell_contents for c in g if isinstance(c.cell_contents, ssl.SSLContext))
    port = next(c.cell_contents for c in g if isinstance(c.cell_contents, int))
    tok = t.dev.__defaults__[1]

    def raw(path, data, ctype=OCT):
        c = http.client.HTTPSConnection("127.0.0.1", port, context=ctx, timeout=10)
        c.request("POST", path, body=data, headers={"X-Hermes-Token": tok, "Content-Type": ctype})
        r = c.getresponse()
        out = r.status, json.loads(r.read())
        c.close()
        return out

    assert raw("/api/meet/chunk?id=%s&seq=0" % mid, pcm(1)) == (200, {"ok": True, "error": None})
    assert raw("/api/meet/chunk?id=%s&seq=1" % mid, pcm(1), "application/json")[0] == 415
    assert t.dev("GET", "/api/meet/live?id=%s&n=0" % mid)[1]["ok"] is True
    assert t.dev("POST", "/api/meet/stop", {"id": mid}) == (200, {"ok": True})
    assert t.dev("GET", "/api/games")[0] == 200
    assert t.dev("POST", "/api/meet/start", {}, tok="wrong-token")[0] in (401, 403)
