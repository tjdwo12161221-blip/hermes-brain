"""앱 아이콘 (1.6.24): 큰 것 = 글자 로고 A · 작은 것 (40 이하) = 점 다섯 B, 둘째 점 주황 #E8590C. tools/build_icons.py 가 만듦."""
import json
import re
import sys
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_icons as bi  # noqa: E402

from hermes import webapp as wp  # noqa: E402

WEB = ROOT / "hermes" / "web"
OR = (232, 89, 12)


def _im(name):
    return Image.open(WEB / name).convert("RGBA")


def _ink(im):
    """바탕과 다른 (글자 · 점) 자리. 가장자리 테두리는 뺌."""
    w, h = im.size
    bg, e = im.getpixel((w // 2, h // 5)), max(2, w // 14)
    return [(x, y) for y in range(e, h - e) for x in range(e, w - e)
            if sum(abs(a - b) for a, b in zip(im.getpixel((x, y))[:3], bg[:3])) > 120]


@pytest.mark.parametrize("size", [16, 24, 32, 40])
def test_small_icon_is_five_dots(size):
    im = _im("icon-%d.png" % size)
    assert im.size == (size, size)
    px = _ink(im)
    ys = [y for _, y in px]
    assert max(ys) - min(ys) + 1 <= size // 6                    # 글자 없이 점 한 줄
    xs = sorted({x for x, _ in px})
    runs = [x for x in xs if x - 1 not in xs]
    assert len(runs) == 5                                       # 점 다섯이 서로 안 붙음
    r = [x for x in xs if runs[1] <= x < runs[2]]
    assert im.getpixel((r[len(r) // 2], sorted(ys)[len(ys) // 2]))[:3] == OR


@pytest.mark.parametrize("name,size", [("icon-180.png", 180), ("icon-192.png", 192), ("icon-512.png", 512), ("icon-maskable-512.png", 512)])
def test_big_icon_is_word_logo(name, size):
    im = _im(name)
    assert im.size == (size, size)
    ys = [y for _, y in _ink(im)]
    assert max(ys) - min(ys) > size * .3                        # 글자 + 점
    assert OR in {im.getpixel(p)[:3] for p in _ink(im)}


def test_home_screen_icons_fill_the_square():
    """아이폰 · 안드로이드가 모서리를 스스로 깎음: 투명 모서리 (검게 나옴) · 테두리가 없어야 함."""
    for n in ("icon-180.png", "icon-maskable-512.png"):
        im = _im(n)
        w = im.width
        edge = {im.getpixel(p) for i in range(w) for p in ((i, 0), (i, w - 1), (0, i), (w - 1, i), (i, 3), (3, i))}
        assert edge == {im.getpixel((w // 2, w // 10))} and next(iter(edge))[3] == 255, n
    im, c = _im("icon-maskable-512.png"), 256                   # 둥글게 깎여도 (가운데 지름 80 %) 글자가 안 잘림
    assert max(((x - c) ** 2 + (y - c) ** 2) ** .5 for x, y in _ink(im)) <= 512 * .4


def test_every_icon_link_is_served_with_right_size():
    m = json.loads((WEB / "manifest.webmanifest").read_text(encoding="utf-8"))
    links = [(i["src"], i["sizes"]) for i in m["icons"]]
    assert {s for _, s in links} >= {"16x16", "24x24", "32x32", "40x40", "192x192", "512x512"}
    assert [i["src"] for i in m["icons"] if i.get("purpose") == "maskable"] == ["/web/icon-maskable-512.png"]
    for f in ("index.html", "device.html"):
        h = (WEB / f).read_text(encoding="utf-8")
        assert 'href="data:,"' not in h
        got = re.findall(r'<link rel="icon" type="image/png" sizes="(\d+x\d+)" href="([^"]+)">', h)
        assert [s for s, _ in got] == ["16x16", "32x32", "192x192"], f
        assert '<link rel="apple-touch-icon" href="/web/icon-180.png">' in h, f
        links += [(u, s) for s, u in got]
    sw = (WEB / "sw.js").read_text(encoding="utf-8")
    links += [(u, None) for u in re.findall(r'"(/web/[\w-]+\.png)"', sw)]
    assert ("/web/badge-96.png", None) in links
    for u, s in links:
        name, ctype = wp.FILES[u]
        assert ctype == "image/png" and (s is None or "%dx%d" % _im(name).size == s), u


def test_badge_is_white_on_clear():
    """안드로이드 상태 막대는 투명도만 봄: 바탕이 차 있으면 흰 네모로 나옴."""
    im = _im("badge-96.png")
    assert im.getpixel((0, 0))[3] == 0 and im.getpixel((48, 10))[3] == 0
    assert {p[:3] for _, p in im.getcolors(96 * 96) if p[3] > 200} == {(255, 255, 255)}


def test_background_is_one_word(tmp_path):
    """바탕 (흰 · 검정) 바꾸기 = build_icons.py light | dark. 커밋된 파일 = BG 로 만든 것 그대로."""
    bi.build(bi.BG, tmp_path)
    made = sorted(p.name for p in tmp_path.iterdir())
    assert made == sorted(p.name for p in WEB.glob("*.png"))
    for n in made:
        assert Image.open(tmp_path / n).convert("RGBA").tobytes() == _im(n).tobytes(), n
    bi.build("dark", tmp_path)
    assert Image.open(tmp_path / "icon-180.png").convert("RGB").getpixel((90, 10)) == (18, 18, 18)
