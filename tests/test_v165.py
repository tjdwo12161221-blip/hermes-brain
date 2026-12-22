"""1.6.5 폰 녹음 파일 받기: 조각 · 이어 올리기 · 카드 · 세션에 넘기기."""
import urllib.parse

import pytest

from tests.test_devapps import OCT, t  # noqa: F401  (t = 시험 틀)

KEY = "ab" * 16
BODY = bytes(range(256)) * 40


def put(t, off, data, size=len(BODY), name="강남 회의.m4a", key=KEY, **kw):
    q = dict({"key": key, "off": off, "size": size, "name": name, "at": 1765000000, "dur": 3725}, **kw)
    return t.web("POST", "/api/rec/file?" + urllib.parse.urlencode(q), raw=data, ctype=OCT)


def test_parts_resume_and_become_card(t):
    assert put(t, 0, b"")[1]["have"] == 0
    assert put(t, 0, BODY[:4000])[1] == {"ok": True, "error": None, "have": 4000, "id": ""}
    assert put(t, 0, BODY[:4000])[1]["have"] == 4000             # 답이 사라져 또 온 조각 = 두 번 안 붙임
    assert put(t, 9000, BODY[9000:])[1]["have"] == 4000          # 건너뛴 조각 = 안 붙임
    assert put(t, 0, b"")[1]["have"] == 4000                     # 다시 열고 물으면 거기부터
    d = put(t, 4000, BODY[4000:])[1]
    mid = d["id"]
    assert mid and d["have"] == len(BODY)
    f = t.data / "recordings" / ("폰 녹음_%s.m4a" % mid)
    assert f.read_bytes() == BODY
    assert put(t, 4000, BODY[4000:])[1]["id"] == mid             # 마지막 답이 사라져도 카드는 하나
    recs = t.web("GET", "/api/state")[1]["recs"]
    assert [(r["id"], r["kind"], r["title"], r["dur"], r["status"]) for r in recs] == [(mid, "폰 녹음", "강남 회의", 3725, "ready")]
    code, obj = t.web("POST", "/api/recs/hand", {"ids": [mid], "sid": "echo:1"})
    assert code == 200 and obj["ok"]
    told = t.brain.told()[0][2]
    assert told.startswith("[폰 녹음 · ") and "· 1:02:05]" in told and told.endswith(str(f.resolve()))


@pytest.mark.parametrize("kw,code", [({"name": "a.exe"}, 415), ({"name": "m4a"}, 415), ({"size": 0}, 413), ({"size": 2 * 10 ** 9}, 413),
                                     ({"key": "../x"}, 400), ({"dur": "nan"}, 400), ({"at": "inf"}, 400), ({"off": -1}, 400)])
def test_bad_files_are_refused(t, kw, code):
    off = kw.pop("off", 0)
    assert put(t, off, b"", **kw)[0] == code
    assert not t.web("GET", "/api/state")[1]["recs"]


def test_part_past_the_end_is_refused(t):
    assert put(t, 0, BODY + b"x")[0] == 400
    assert put(t, 0, b"")[1]["have"] == 0


def test_name_cannot_pick_the_path_or_add_lines(t):
    mid = put(t, 0, BODY, name="../../a\nb/c.mp3")[1]["id"]
    assert [p.name for p in (t.data / "recordings").glob("*.mp3")] == ["폰 녹음_%s.mp3" % mid]
    t.web("POST", "/api/recs/hand", {"ids": [mid], "sid": "echo:1"})
    assert "\n" not in t.brain.told()[0][2]


def test_unknown_length_is_left_out(t):
    mid = put(t, 0, BODY, dur=0)[1]["id"]
    t.web("POST", "/api/recs/hand", {"ids": [mid], "sid": "echo:1"})
    assert "00:00" not in t.brain.told()[0][2].split("]")[0]
