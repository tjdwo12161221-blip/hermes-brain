"""답 속 파일 보기에서 막는 것 (01/02): 경로 모양 · AI 글에 나온 것만 · 잠금 · 그린 것 정리. 엣지는 흉내."""
import json
import os
import threading
from pathlib import Path

import pytest

from hermes import config, viewer

BAD = [r"\\evil-srv\s\a.pdf", "//evil-srv/s/a.pdf", r"\\?\C:\a.pdf", r"\\.\C:\a.pdf", r"\\?\UNC\evil-srv\s\a.pdf", r"\a.pdf", "C:a.pdf", "상대.pdf"]
NAS = r"\\My-Files\공유\a.pdf"


def pdf(path, sizes=((200, 300), (300, 200))):
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument.new()
    for w, h in sizes:
        doc.new_page(w, h)
    doc.save(str(path))
    doc.close()


class Brain:
    """세션 하나: 맨 앞 차례 = 「네」, 그 앞 차례에 파일 경로들."""
    def __init__(self, said="", me="", files=()):
        self.turns = [{"me": "고마워", "items": [{"t": "네", "final": True}]},
                      {"me": me, "items": [{"t": said, "final": True}], "files": list(files)}]

    def session(self, sid, n=1):
        return {"id": sid, "feed": self.turns[:n]} if sid == "claude:a" else None


@pytest.fixture
def d(tmp_path):
    from PIL import Image
    pdf(tmp_path / "보고서 1.pdf")
    Image.new("RGB", (100, 50), (255, 0, 0)).save(tmp_path / "그림.png")
    (tmp_path / "쪽.html").write_text("<html><head></head><body>안녕</body></html>", encoding="utf-8")
    return tmp_path


def make(d, **kw):
    return viewer.Viewer(Brain(" · ".join(str(d / n) for n in ("보고서 1.pdf", "그림.png", "쪽.html"))), d / "view", **kw)


def in_time(fn, s=8):
    got = []
    t = threading.Thread(target=lambda: got.append(fn()), daemon=True)
    t.start()
    t.join(s)
    return got[0] if got else None


def test_only_ai_words_and_files(d):
    p = str(d / "보고서 1.pdf")
    assert viewer.Viewer(Brain("만든 파일: `%s`" % p), d / "view").open("claude:a", p)[0] == 200       # 앞 차례 답에 나온 것도 됨
    assert viewer.Viewer(Brain("네", me="이거 열어 " + p), d / "view").open("claude:a", p)[0] == 404     # 사용자 말에만 나온 경로
    assert viewer.Viewer(Brain("네", files=[p]), d / "view").open("claude:a", p)[0] == 200               # AI 가 보낸 파일 (글엔 없음)


def test_path_shape_before_touching(tmp_path, monkeypatch):
    seen = []

    def st(p, **kw):
        seen.append(str(p))
        raise OSError
    v = viewer.Viewer(Brain(" · ".join(BAD + [NAS])), tmp_path / "view")
    names = []
    w = viewer.Viewer(Brain(" · ".join(BAD + [NAS])), tmp_path / "view", lambda: names)
    monkeypatch.setattr(Path, "stat", st)
    for p in BAD + [NAS]:
        assert v.open("claude:a", p)[0] == 404 and w.open("claude:a", p)[0] == 404, p
    assert seen == []                                    # 서버 이름을 안 적었으면 어디에도 손 안 댐
    names[:] = ["my-files", "", "?", ".", None, 3]
    for p in BAD:
        assert w.open("claude:a", p)[0] == 404, p
    assert seen == []
    w.open("claude:a", NAS)
    assert len(seen) == 1                                # 적은 서버만


def test_servers_come_from_config(tmp_path):
    assert config.DEFAULTS["view_servers"] == []
    c = config.Config(tmp_path / "config.json")
    assert c.get("view_servers") == []
    (tmp_path / "config.json").write_text(json.dumps({"view_servers": ["my-files"]}), encoding="utf-8")
    assert c.get("view_servers") == ["my-files"]


def test_slow_html_does_not_block(d, monkeypatch):
    v = make(d)
    i = v.open("claude:a", str(d / "보고서 1.pdf"))[1]["id"]
    began, go = threading.Event(), threading.Event()

    def slow(src, out, folder):
        began.set()
        go.wait(20)
        pdf(out)
    monkeypatch.setattr(viewer, "print_html", slow)
    got = []
    t = threading.Thread(target=lambda: got.append(v.open("claude:a", str(d / "쪽.html"))[0]), daemon=True)
    t.start()
    try:
        assert began.wait(5)
        assert in_time(lambda: (v.page(i, 1, 360)[0], v.open("claude:a", str(d / "그림.png"))[0])) == (200, 200)
    finally:
        go.set()
    t.join(10)
    assert got == [200]


def test_drawn_page_needs_no_lock(d):
    v = make(d)
    i = v.open("claude:a", str(d / "보고서 1.pdf"))[1]["id"]
    assert v.page(i, 1, 360)[0] == 200
    with v._pdf:
        assert in_time(lambda: v.page(i, 1, 360)[0]) == 200


def test_failed_leaves_nothing(d, monkeypatch):
    def bad(src, out, folder):
        raise RuntimeError("x")
    v = make(d)
    monkeypatch.setattr(viewer, "print_html", bad)
    assert v.open("claude:a", str(d / "쪽.html"))[0] == 503
    (d / "보고서 1.pdf").write_bytes(b"broken")
    assert v.open("claude:a", str(d / "보고서 1.pdf"))[0] == 503
    assert list((d / "view").iterdir()) == []


def test_cache_size_cap(d, monkeypatch):
    v = make(d)
    a = v.open("claude:a", str(d / "보고서 1.pdf"))[1]["id"]
    (d / "view" / a / "big.jpg").write_bytes(b"x" * 5000)
    os.utime(d / "view" / a, (1, 1))
    monkeypatch.setattr(viewer, "MAX_CACHE", 4000)
    b = v.open("claude:a", str(d / "그림.png"))[1]["id"]
    assert [x.name for x in (d / "view").iterdir()] == [b]
    assert v.page(a, 1, 360)[0] == 404 and v.page(b, 1, 360)[0] == 200
    assert v.page("../../../../x..", 1, 360)[0] == 404


def test_old_edge_profiles(tmp_path, monkeypatch):
    for n in ("hermes-edge-old", "hermes-edge-new", "other"):
        (tmp_path / n).mkdir()
    for n in ("hermes-edge-old", "other"):
        os.utime(tmp_path / n, (1, 1))
    monkeypatch.setattr(viewer.tempfile, "gettempdir", lambda: str(tmp_path))
    viewer.Viewer(None, tmp_path / "view")
    assert [(tmp_path / n).exists() for n in ("hermes-edge-old", "hermes-edge-new", "other")] == [False, True, True]
