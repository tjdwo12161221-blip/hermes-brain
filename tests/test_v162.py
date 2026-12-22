"""1.6.2: 말소리 없으면 안 보냄 · 최근 PC 세션 저절로 띄우기."""
import array
import json
import random

import pytest

from hermes import stt, webpush
from hermes.agents import claude_code as cc
from tests.test_claude_code import FakeRun, make, pc_log, proj, talk
from tests.test_stt import Fake, cfg, keyed, ok, pcm  # noqa: F401

ID = "aaaaaaaa-0000-0000-0000-%012d"


def noise(a, s=2.0, clicks=()):
    r = random.Random(1)
    x = [int(r.gauss(0, a)) for _ in range(int(16000 * s))]
    for t in clicks:
        for j in range(400):
            x[int(t * 16000) + j] = int(r.gauss(0, 6000))
    return array.array("h", x).tobytes()


@pytest.mark.parametrize("b", [b"\0\0" * 32000, noise(40), noise(250), noise(800), noise(30, clicks=[.8]), b"\x10\x27" * 32000, b""])
def test_no_speech(b):
    assert stt.speech(b) is False


def test_speech_even_when_quiet():
    assert stt.speech(pcm(1)) and stt.speech(pcm(0.4, 200))


def test_silence_is_never_sent(keyed, cfg):  # noqa: F811
    keyed.setattr(stt, "HTTP", Fake())                                      # 부르면 답이 없어 터짐
    assert stt.voice(noise(40), cfg) == "" and stt.live(noise(250), cfg) == []


def test_none_mark_is_empty(keyed, cfg):  # noqa: F811
    fake = Fake(ok("[없음]"), ok("[없음]\n"), ok("없음"))
    keyed.setattr(stt, "HTTP", fake)
    assert stt.voice(pcm(1), cfg) == "" and stt.live(pcm(1), cfg) == []
    assert stt.voice(pcm(1), cfg) == "없음"                                  # 진짜로 한 말은 그대로
    assert fake.calls[0]["body"]["generationConfig"] == {"temperature": 0}


def test_quiet_voice_made_louder():
    a = array.array("h", stt.louder(pcm(1, 500)))
    assert max(a) == 6000 and stt.louder(pcm(1, 15000)) == pcm(1, 15000) and stt.louder(b"") == b""


def auto(tmp_path, monkeypatch, hid=()):
    monkeypatch.setattr(cc, "AUTO_EVERY_S", 0)
    a = make(tmp_path, FakeRun([]))
    a.auto = lambda: set(hid)
    return a


def test_auto_shows_recent_only(tmp_path, monkeypatch):
    a = auto(tmp_path, monkeypatch, hid={ID % 3})
    d = proj(tmp_path)
    pc_log(tmp_path, talk(d), sid=ID % 1, age=60)
    pc_log(tmp_path, talk(d), sid=ID % 2, age=90000)                        # 하루 넘음
    pc_log(tmp_path, talk(d), sid=ID % 3, age=60)                           # 숨김
    pc_log(tmp_path, [dict(r, entrypoint="sdk-cli") for r in talk(d)], sid=ID % 4, age=60)   # 프로그램이 돌림
    pc_log(tmp_path, [dict(r, entrypoint="claude-desktop") for r in talk(d)], sid=ID % 5, age=90)
    assert [(r["id"], r.get("auto")) for r in a.sessions()] == [(ID % 1, True), (ID % 5, True)]
    assert a.detail(ID % 1)["feed"] and a.detail(ID % 2) is None
    assert {r["id"]: r["picked"] for r in a.history()} == {ID % i: i in (1, 5) for i in range(1, 6)}
    a.auto = lambda: None                                                   # 끔
    assert a.sessions() == []


def test_auto_off_stays_off_until_picked(tmp_path, monkeypatch):
    a = auto(tmp_path, monkeypatch)
    pc_log(tmp_path, talk(proj(tmp_path)), sid=ID % 1, age=60)
    assert a.pick(ID % 1, False) and a.sessions() == []
    assert json.loads((tmp_path / "picked.json").read_text() if (tmp_path / "picked.json").exists() else "[]") == []
    assert a.pick(ID % 1, True)
    assert [r.get("auto") for r in a.sessions()] == [None]                  # 직접 켠 것
    assert a.pick(ID % 1, False) and a.sessions() == []


def test_auto_limit_keeps_what_you_were_reading(tmp_path, monkeypatch):
    a = auto(tmp_path, monkeypatch)
    d = proj(tmp_path)
    for i in range(1, 8):
        pc_log(tmp_path, talk(d), sid=ID % i, age=1000 + i)
    assert [r["id"] for r in a.sessions()] == [ID % i for i in range(1, 6)]
    pc_log(tmp_path, talk(d), sid=ID % 9, age=500)                          # 새 세션이 와도 5 번이 바로 안 사라짐
    assert [r["id"] for r in a.sessions()] == [ID % 9] + [ID % i for i in range(1, 6)]
    for i in (10, 11, 12):
        pc_log(tmp_path, talk(d), sid=ID % i, age=100 + i)
    got = [r["id"] for r in a.sessions()]
    assert len(got) == 8 and ID % 5 not in got


def test_auto_done_is_quiet_question_rings(tmp_path):
    class Brain:
        rows = []

        def state(self):
            return {"sessions": self.rows}
    p = webpush.Push(Brain(), tmp_path)
    w = [{"id": "c:1", "state": "working", "auto": True}, {"id": "c:2", "state": "working"}]
    assert p.events(w) == []
    assert [r["id"] for r in p.events([dict(r, state="done") for r in w])] == ["c:2"]
    assert [r["id"] for r in p.events([dict(w[0], state="question", req={"id": "q"})])] == ["c:1"]
