"""제어 앱 첫 화면의 기기 그림 (web-src/src/app/assets/device.webp) 을 지금 가상 기기에서 다시 찍음.

기기 모양 · 키 글자 · 화면이 바뀌면 이것을 돌리고 web-src 를 빌드. 가짜 뇌 + 예시 대화만 씀.
    python tools/make_device_img.py
"""
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import check_web as cw
import check_web_device as cd

OUT = ROOT / "web-src" / "src" / "app" / "assets" / "device.webp"
WIDTH = 560                                              # 첫 화면에서 256 px 로 보임 (2 배 + 여유)
SID = "claude2:bbb"
FEED = [{"me": "1층 평면 다시 봐 줘", "items": [{"t": "1층 평면에서 고칠 곳 세 군데를 찾았어요.\n- 계단 폭\n- 화장실 문\n- 창고 환기창", "final": True}]},
        {"me": "도면 검토해 줘", "items": [{"t": "검토 끝났어요. 큰 문제는 없어요.", "final": True}]}]


def main():
    from PIL import Image
    from playwright.sync_api import sync_playwright
    fx = cd.fixtures(ROOT / "tests" / "fixtures" / "web_fake.json", cd.DEV_FX)
    fx["GET /api/session"][SID]["feed"] = FEED
    srv, base = cd.serve(fx, Path(cw.webapp.WEB_DIR))
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True)
            c = b.new_context(viewport={"width": 1440, "height": 1000}, color_scheme="light", device_scale_factor=3)
            c.add_init_script(cw.INIT)
            pg = c.new_page()
            pg.goto(base + "/device")
            pg.wait_for_function("() => window.HermesDevice && window.HermesDevice.snapshot().tabs.length > 1")
            pg.evaluate("i => window.HermesDevice.select(i)", SID)
            pg.wait_for_function("() => document.querySelector('#scr').innerText.includes('창고 환기창')")
            # 몸통만: 왼쪽 위로 튀어나온 L1 과 바탕은 뺌 (모서리는 투명)
            pg.evaluate("""() => { document.querySelectorAll('html, body, .hd-page, .hd-dev, .p2-devbox').forEach(e => e.style.setProperty('background', 'transparent', 'important'));
              document.getElementById('kL1').style.visibility = 'hidden' }""")
            pg.wait_for_timeout(1200)
            png = pg.locator("#dev").screenshot(omit_background=True)
            b.close()
    finally:
        srv.shutdown()
    im = Image.open(io.BytesIO(png)).convert("RGBA")
    im = im.resize((WIDTH, round(im.height * WIDTH / im.width)), Image.LANCZOS)
    im.save(OUT, "WEBP", quality=88, method=6)
    print("%s %s %d B" % (OUT.relative_to(ROOT), im.size, OUT.stat().st_size))


if __name__ == "__main__":
    main()
