"""앱 아이콘 만들기 (1.6.24): web-src/icons 의 원본 (1024) → hermes/web/*.png.

큰 것 (홈 화면 · 바탕화면 · 설치 · 알림) = 글자 로고 A · 작은 것 (탭 · 작업 표시줄, 40 이하) = 점 다섯 B.
바탕 바꾸기: py tools/build_icons.py dark   (그리고 아래 BG 도 같은 말로)
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
SRC, WEB = ROOT / "web-src" / "icons", ROOT / "hermes" / "web"
BG = "light"                                   # 지금 바탕: light (흰) · dark (검정)
SMALL, BIG = (16, 24, 32, 40), (192, 512)
GLYPH = (100, 240, 924, 784)                   # 원본에서 글자 · 점이 든 자리 (테두리 · 둥근 모서리 밖)
DOT, STEP = .116, .165                         # B 의 점 지름 · 간격 (한 변 = 1)


def dots(im, size, dot, step, colors):
    """점 다섯을 화면 칸에 딱 맞춰 그림 (원본을 줄이기만 하면 16 px 에서 번져 선처럼 보임)."""
    k = 16
    x0, y0 = (size - 4 * step - dot) // 2, (size - dot) // 2
    for i, c in enumerate(colors):
        m = Image.new("L", (dot * k, dot * k), 0)
        ImageDraw.Draw(m).ellipse((0, 0, dot * k - 1, dot * k - 1), fill=255)
        m = m.resize((dot, dot), Image.BOX) if dot > 2 else Image.new("L", (dot, dot), 255)
        im.paste(Image.new("RGBA", (dot, dot), c), (x0 + i * step, y0), m)


def build(bg, out):
    a, b = (Image.open(SRC / ("collo_icon_%s_%s_1024.png" % (k, bg))).convert("RGBA") for k in "AB")
    paper, ink, orange = b.getpixel((512, 100)), b.getpixel((512, 512)), b.getpixel((343, 512))
    save = lambda im, name: im.save(Path(out) / name, optimize=True)
    for s in BIG:
        save(a.resize((s, s), Image.LANCZOS), "icon-%d.png" % s)
    full = Image.new("RGBA", a.size, paper)    # 모서리까지 꽉 찬 것: 아이폰 · 안드로이드가 스스로 둥글게 깎음
    full.paste(a.crop(GLYPH), GLYPH[:2])
    save(full.resize((180, 180), Image.LANCZOS), "icon-180.png")
    save(full.resize((512, 512), Image.LANCZOS), "icon-maskable-512.png")
    b.paste(paper, GLYPH)
    for s in SMALL:
        t = b.resize((s, s), Image.LANCZOS)
        dots(t, s, round(s * DOT), round(s * STEP), [orange if i == 1 else ink for i in range(5)])
        save(t, "icon-%d.png" % s)
    badge = Image.new("RGBA", (96, 96), (255, 255, 255, 0))   # 안드로이드 상태 막대: 투명도만 봄 → 흰 점
    dots(badge, 96, 14, 19, [(255, 255, 255, 255)] * 5)
    save(badge, "badge-96.png")


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else BG, WEB)
