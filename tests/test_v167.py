"""1.6.7 폰 녹음 저절로 받기: 폴더 지켜보기 · 사본 · 통화 이름 · 목록에서 통화가 회의를 안 밀어냄."""
import datetime
import os
import shutil

import pytest

from hermes import devapps, recwatch
from tests.test_devapps import t  # noqa: F401  (t = 시험 틀)
from tests.test_v165 import BODY, put


def atom(kind, body):
    return (len(body) + 8).to_bytes(4, "big") + kind + body


def m4a(sec, extra=b""):
    mvhd = bytes(12) + (1000).to_bytes(4, "big") + (sec * 1000).to_bytes(4, "big") + bytes(80)
    return atom(b"ftyp", b"M4A ") + atom(b"mdat", b"s" * 500 + extra) + atom(b"moov", atom(b"udta", b"x") + atom(b"mvhd", mvhd))


@pytest.fixture
def box(t, tmp_path):
    d = tmp_path / "phone"
    (d / "Call").mkdir(parents=True)
    (d / "Call" / "통화 옛사람_261201_100000.m4a").write_bytes(m4a(5))
    t.d, t.w = d, t.apps.phone
    t.on = lambda **kw: t.web("POST", "/api/web/rec_watch", dict({"on": True, "dir": str(d)}, **kw))
    t.all = lambda: t.web("GET", "/api/recs")[1]["recs"]
    return t


def test_new_files_are_copied_old_ones_not(box):
    assert box.on() == (200, {"ok": True})
    box.w.scan(), box.w.scan()
    assert box.all() == []                                        # 켤 때 있던 것
    src = box.d / "Call" / "통화 예시 과장님_261218_093000.m4a"
    src.write_bytes(m4a(65))
    assert box.w.scan() == 0                                      # 받는 중일 수 있음 → 한 번 더 봄
    assert box.w.scan() == 1 and box.w.scan() == 0
    r = box.all()[0]
    assert (r["kind"], r["title"], r["who"], r["at"], r["dur"], r["size"]) == \
        ("통화", "예시 과장님", "예시 과장님", "2026-12-18T09:30:00", 65, src.stat().st_size)
    assert src.exists()                                           # 원본은 안 건드림
    src.unlink()                                                  # 폰에서 지움 → PC 사본은 남음
    box.w.scan(), box.w.scan()
    assert box.all()[0]["size"] > 0
    f = box.data / "recordings" / ("통화 녹음_%s_예시 과장님.m4a" % r["id"])
    assert f.read_bytes() == m4a(65)
    assert box.web("POST", "/api/recs/hand", {"ids": [r["id"]], "sid": "echo:1"})[1]["ok"]
    assert box.brain.told()[0][2].startswith("[통화 녹음 · 예시 과장님 · 12-18 09:30 · 01:05] ")


def test_growing_partial_renamed_and_other_files(box):
    box.on()
    p = box.d / "음성 메모.m4a"
    p.write_bytes(m4a(3))
    box.w.scan()
    p.write_bytes(m4a(3, b"more"))                                # 아직 커지는 중
    assert box.w.scan() == 0 and box.w.scan() == 1
    p.rename(box.d / "새 이름.m4a")                                # 이름만 바꿈 = 같은 파일
    (box.d / ".syncthing.a.m4a.tmp").write_bytes(b"x")
    (box.d / "~syncthing~a.m4a").write_bytes(b"x")
    (box.d / "메모.txt").write_bytes(b"x")
    (box.d / "빈.m4a").write_bytes(b"")
    assert [box.w.scan() for _ in range(3)] == [0, 0, 0]
    assert [r["title"] for r in box.all()] == ["음성 메모"] and box.all()[0]["kind"] == "폰 녹음"


def test_files_that_came_while_brain_was_off(box):
    box.on()
    (box.d / "a.m4a").write_bytes(m4a(1))
    w = recwatch.RecWatch(box.apps, devapps.FILE_EXT, devapps.FILE_MAX)     # 뇌가 다시 켜짐
    assert (w.scan(), w.scan()) == (0, 1)
    assert recwatch.RecWatch(box.apps, devapps.FILE_EXT, devapps.FILE_MAX).scan() == 0


def test_off_then_on_starts_from_now(box):
    box.on()
    assert box.web("POST", "/api/web/rec_watch", {"on": False})[0] == 200
    s = box.web("GET", "/api/web/state")[1]["rec_watch"]
    assert s["on"] is False and s["dir"] == str(box.d)            # 폴더는 기억
    (box.d / "꺼진 동안.m4a").write_bytes(m4a(1))
    assert box.w.scan() == 0
    box.on()
    assert box.w.scan() == 0 and box.w.scan() == 0 and box.all() == []


def test_folder_gone_or_disk_full_keeps_trying(box, monkeypatch):
    box.on()
    box.d.rename(box.d.parent / "away")
    assert box.w.scan() == 0 and box.w.state()["err"] == "폴더가 안 보여요"
    (box.d.parent / "away").rename(box.d)
    (box.d / "a.m4a").write_bytes(m4a(1))
    box.w.scan()
    real = shutil.disk_usage
    monkeypatch.setattr(recwatch.shutil, "disk_usage", lambda p: type(real(p))(1, 1, 0))
    assert box.w.scan() == 0 and "공간" in box.w.state()["err"] and box.all() == []
    monkeypatch.undo()
    assert box.w.scan() == 1 and box.w.state()["err"] == ""


def test_bad_folders(box, tmp_path):
    for d in ("", "phone", "\\\\server\\x", str(tmp_path / "없음"), str(tmp_path), str(box.data)):
        box.data.mkdir(exist_ok=True)
        code, obj = box.on(dir=d)
        assert code == 400 and obj["error"], d
    assert box.web("POST", "/api/web/rec_watch", {"on": 1, "dir": str(box.d)})[0] == 400
    assert box.dev("POST", "/api/web/rec_watch", {"on": True, "dir": str(box.d)})[0] == 404   # 제어 앱만


def test_calls_do_not_push_out_meetings(box):
    mid = put(box, 0, BODY)[1]["id"]
    box.now = box.now + datetime.timedelta(minutes=1)
    box.on()
    for i in range(12):
        p = box.d / "Call" / ("통화 사람%d_261218_1100%02d.m4a" % (i, i))
        p.write_bytes(m4a(i + 1, b"z" * i))
        os.utime(p, (1.7e9 + i, 1.7e9 + i))
    box.w.scan()
    assert box.w.scan() == 12
    recs = box.web("GET", "/api/state")[1]["recs"]
    assert mid in [r["id"] for r in recs] and sum(r["kind"] == "통화" for r in recs) == 5
    assert len(box.all()) == 13
    assert [r["title"] for r in box.all()][:3] == ["사람11", "사람10", "사람9"]      # 한꺼번에 와도 새것 먼저


def test_parse():
    p = recwatch.parse
    assert p(os.path.join("Call", "통화 아무개_261222_140050.m4a")) == ("통화", "아무개", datetime.datetime(2026, 12, 22, 14, 0, 50))
    assert p("통화 녹음 아무개_20261222_140050.m4a")[:2] == ("통화", "아무개")
    assert p("Call recording A_261222_140050.m4a")[:2] == ("통화", "A")
    assert p(os.path.join("Voice Recorder", "음성 261222_161059.m4a")) == ("폰 녹음", "", datetime.datetime(2026, 12, 22, 16, 10, 59))
    assert p("통화료 회의.m4a") == ("폰 녹음", "통화료 회의", None)
    assert p("도면 999999_999999.m4a")[2] is None


def test_m4a_dur(tmp_path):
    f = tmp_path / "a.m4a"
    for b, n in ((m4a(3725), 3725), (b"", 0), (b"\0" * 40, 0), (m4a(9)[:-90], 0), (b"RIFF" + bytes(500), 0)):
        f.write_bytes(b)
        assert int(recwatch.m4a_dur(f)) == n
