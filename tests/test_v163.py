"""1.6.3 회의 녹음 안 잃기: 빠진 곳 적기 · 늦게 온 소리 이어 붙이기 · 쓰다 만 조각 · 멈춤 폰 알림."""
import json
import wave

import pytest

from hermes import webpush
from tests.test_devapps import OCT, chunk, t  # noqa: F401  (t = 시험 틀)
from tests.test_stt import pcm


def start(t):
    return t.web("POST", "/api/meet/start", raw=b"")[1]["id"]


def stop(t, mid):
    assert t.web("POST", "/api/meet/stop", {"id": mid})[0] == 200
    t.run()


def at(t, mid, seq, sec, data):
    return t.web("POST", "/api/meet/chunk?id=%s&seq=%d&t=%s" % (mid, seq, sec), raw=data, ctype=OCT)


def sound(t, mid):
    with wave.open(str(t.data / "recordings" / ("회의 녹음_%s.wav" % mid))) as f:
        return f.readframes(f.getnframes())


def card(t, mid):
    return t.web("GET", "/api/rec?id=" + mid)[1]["card"]


def test_missing_time_is_written_down(t):
    mid = start(t)
    at(t, mid, 0, 0, pcm(2))
    at(t, mid, 1, 2.4, pcm(2))                                   # 조금 밀림 = 그냥 이음
    at(t, mid, 2, 49.0, pcm(2))                                  # 45 초 빠짐
    at(t, mid, 3, 51.0, pcm(2))                                  # 이미 적은 빠짐은 두 번 안 적음
    for bad in ("x", "nan", "-1", "inf"):
        assert at(t, mid, 4, bad, pcm(1))[0] == 400
    stop(t, mid)
    assert card(t, mid)["miss"] == [{"at": 4.0, "s": 45.0}] and card(t, mid)["dur"] == 8
    t.web("POST", "/api/recs/hand", {"ids": [mid], "sid": "echo:1"})
    assert "· 00:08 · 빠진 곳: 00:04 뒤 45초]" in t.brain.told()[0][2]


def test_late_sound_joins_finished_recording(t):
    mid = start(t)
    a, b, c = pcm(2, 1), pcm(3, 2), pcm(1, 3)
    at(t, mid, 0, 0, a)
    at(t, mid, 1, 2, b)
    t.clock += 601
    assert t.apps.sweep() == 0 and card(t, mid)["dur"] == 5      # 10 분 끊김 = 거기까지로 마무리
    assert at(t, mid, 1, 2, b)[0] == 200 and card(t, mid)["dur"] == 5          # 이미 든 조각 = 다시 안 엶
    assert at(t, mid, 2, 5, c) == (200, {"ok": True, "error": None})           # 폰에 쌓였던 것
    assert t.web("GET", "/api/rec?id=" + mid)[0] == 404          # 다시 열린 동안은 카드 없음
    stop(t, mid)
    assert sound(t, mid) == a + b + c and card(t, mid)["dur"] == 6


def test_half_written_chunk_is_cut(t):
    mid = start(t)
    a, b = pcm(2, 1), pcm(2, 2)
    at(t, mid, 0, 0, a)
    with open(t.data / "meet_parts" / (mid + ".pcm"), "ab") as f:
        f.write(b"\7" * 999)                                     # 쓰다 꺼진 꼬리
    at(t, mid, 1, 2, b)
    stop(t, mid)
    assert sound(t, mid) == a + b


def test_finish_failure_keeps_sound(t, monkeypatch):
    mid = start(t)
    at(t, mid, 0, 0, pcm(2))
    t.clock += 601
    monkeypatch.setattr(t.apps, "_save", lambda c: (_ for _ in ()).throw(OSError("디스크 꽉 참")))
    assert t.apps.sweep() == 1                                   # 실패 = 감시가 계속 돌고
    assert (t.data / "meet_parts" / (mid + ".pcm")).stat().st_size == len(pcm(2))   # 소리는 그대로
    monkeypatch.undo()
    assert t.apps.sweep() == 0 and sound(t, mid) == pcm(2)


def test_silent_start_waits_a_day(t):
    mid = start(t)
    t.clock += 3600
    assert t.apps.sweep() == 1 and at(t, mid, 0, 0, pcm(2))[0] == 200
    mid2 = start(t)
    t.clock += 86401
    assert t.apps.sweep() == 0 and t.web("GET", "/api/rec?id=" + mid2)[0] == 404


def test_push_once_per_stall(t, tmp_path):
    t.brain.devapps, sent = t.apps, []
    p = webpush.Push(t.brain, tmp_path)
    p.subs, p.send = lambda: [{"endpoint": "x"}], lambda s, o: sent.append(o["t"])
    mid = start(t)
    at(t, mid, 0, 0, pcm(2))
    t.clock += 10
    p.tick()
    assert sent == []
    t.clock += 6
    p.tick()
    p.tick()
    assert sent == ["녹음이 멈춘 것 같아요"]
    at(t, mid, 1, 18, pcm(2))
    p.tick()
    t.clock += 16
    p.tick()
    assert len(sent) == 2                                        # 다시 이어졌다 또 멈춤 = 한 번 더
    stop(t, mid)
    p.tick()
    assert len(sent) == 2


@pytest.mark.parametrize("junk", ["", "{", "[]"])
def test_broken_note_is_not_a_crash(t, junk):
    mid = start(t)
    at(t, mid, 0, 0, pcm(2))
    (t.data / "meet_parts" / (mid + ".json")).write_text(junk)
    assert chunk(t, mid, 1, pcm(1))[0] == 409                     # 화면은 새 녹음으로 이어 감
    stop(t, mid)
    assert sound(t, mid) == pcm(2)                               # 앞 소리는 살아 있음
