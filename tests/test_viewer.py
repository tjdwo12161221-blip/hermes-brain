"""답 속 파일 보기에서 막는 것 (01/02): 경로 모양 · AI 글에 나온 것만 · 잠금 · 그린 것 정리. 엣지는 흉내."""
import json
import os
import subprocess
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


def test_longer_name_is_not_the_shorter_one(d):
    """글에 a.html 만 나왔는데 a.htm 을 열지 못하게 (앞머리만 같은 경로)."""
    (d / "쪽.htm").write_text("x")
    say = lambda t, p: viewer._said({"feed": [{"items": [{"t": t}]}]}, p)      # noqa: E731
    p = str(d / "쪽.htm")
    assert viewer.Viewer(Brain("만든 파일: %sl" % p), d / "view").open("claude:a", p)[0] == 404
    for t in ("%sl", "%s2", "%s_old", "%s.bak", "%s-2.pdf"):
        assert not say(t % p, p), t
        assert say((t % p) + " · " + p, p), t              # 뒤에 제대로 나오면 됨
    for t in ("%s", "`%s`", "%s를 봐 주세요", "%s.", "%s. Next", "%s, 그리고", "%s)", "%s\n", "**%s**"):
        assert say(t % p, p), t


@pytest.mark.parametrize("got", ["My-Files", " My-Files "])
def test_one_server_as_text(tmp_path, got):
    assert viewer._names(got) == {"my-files"}
    assert viewer._path_ok(NAS, got) and not viewer._path_ok(r"\\m\s\a.pdf", got)     # 글자 하나 = 서버 이름 아님


def test_odd_servers_open_nothing():
    for x in (None, 3, True, {"my-files": 1}, "", " ", [["my-files"]]):
        assert viewer._names(x) == set() and not viewer._path_ok(NAS, x), x


@pytest.mark.skipif(os.name != "nt", reason="윈도우 드라이브")
def test_mapped_drive_needs_listed_server(monkeypatch):
    dev = {"Z:": r"\Device\LanmanRedirector\;Z:000000000001a2b3\My-Files\공유", "Y:": r"\Device\Mup\;LanmanRedirector\;Y:01\My-Files\공유",
           "X:": r"\??\UNC\My-Files\공유", "W:": r"\??\Z:\안", "V:": "\\??\\V:\\", "C:": r"\Device\HarddiskVolume3"}
    monkeypatch.setattr(viewer, "_device", lambda x: dev.get(x, ""))
    monkeypatch.setattr(viewer, "_remote", lambda d: d == "U:")
    for x in "ZYXW":
        assert not viewer._reach_ok(x + r":\a.pdf", ()), x
        assert not viewer._reach_ok(x + r":\a.pdf", ["other"]), x
        assert viewer._reach_ok(x + r":\a.pdf", ["my-files"]), x
    assert not viewer._reach_ok(r"V:\a.pdf", ["my-files"])              # 저를 가리키는 드라이브 = 끝없이 안 돎
    assert not viewer._reach_ok(r"U:\a.pdf", ["my-files"])              # 어느 서버인지 모르는 네트워크 드라이브


def junction(at, to):
    subprocess.run(["cmd", "/c", "mklink", "/J", str(at), str(to)], check=True, capture_output=True)


@pytest.mark.skipif(os.name != "nt", reason="윈도우 링크")
def test_link_to_unlisted_server(d, monkeypatch):
    real = d / "진짜"
    real.mkdir()
    pdf(real / "a.pdf")
    junction(d / "이음", real)
    p = str(d / "이음" / "a.pdf")
    v = viewer.Viewer(Brain(p), d / "view")
    assert v.open("claude:a", p)[0] == 200                              # 이 PC 안 = 그대로 됨
    to = []
    link = viewer._link
    monkeypatch.setattr(viewer, "_link", lambda x: to[0] if x.endswith("이음") else link(x))
    names = []
    w = viewer.Viewer(Brain(p), d / "view2", lambda: names)
    for to[:] in ([r"\\My-Files\공유"], [r"\\?\UNC\My-Files\공유"]):
        names[:] = []
        assert w.open("claude:a", p)[0] == 404
        assert viewer._reach_ok(p, ["my-files"])


def test_utf16_html_phone_copy(tmp_path):
    for enc, bom in (("utf-16-le", b"\xff\xfe"), ("utf-16-be", b"\xfe\xff")):
        for html in ("<html><head><title>가</title></head><body>안녕하세요</body></html>", "안녕하세요"):
            (tmp_path / "a.html").write_bytes(bom + html.encode(enc))
            raw = viewer.page_copy(tmp_path / "a.html", tmp_path / "b.html", True).read_bytes()
            t = raw.decode("utf-8")
            assert "안녕하세요" in t and t.count("@page{size:96mm") == 1 and "\x00" not in t
            assert viewer.page_copy(tmp_path / "a.html", tmp_path / "b.html", False).read_bytes() == bom + html.encode(enc)
