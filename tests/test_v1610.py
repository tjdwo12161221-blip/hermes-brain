"""1.6.10: 가상 기기를 새 기기 펌웨어에 맞춤 — 화면 키 · 갤러리 줄 단위 · 알림 띠 · 잠금 화면 칸.
누르기까지는 tools/check_web_keys.py (브라우저). 여기는 글로 볼 수 있는 것만."""
import re
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "hermes" / "web"
JS = (WEB / "device.js").read_text(encoding="utf-8")
CSS = (WEB / "device.css").read_text(encoding="utf-8")


def test_screen_off_only_screen_key():
    assert JS.count("sleeping = true") == 1                 # 화면이 꺼지는 길은 sleepNow 하나 (누른 채 꺼진 키를 가려냄)
    assert "function keyLive(at) { return !sleeping && at === offN }" in JS
    assert JS.count("scrKey.down()") == 2 and JS.count("scrKey.up()") == 2      # 화면 키 · PC Esc 가 같은 길
    assert "if (this.was && sleeping) { this.held = true; pocket() }" in JS                   # 길게 = 안 켜고 진동


def test_screen_key_words():
    for old in ("화면 키 짧게 = 답", "화면 키 길게 · 아무 키", '"화면 끄기 · 켜기"'):
        assert old not in JS
    for old in ('"화면 키 = 열기"', "화면 키 길게 = 답 기다리는 수만큼 진동\"", "충전 중 상태판 · "):   # 01/02 잠금 화면 · 충전 중 화면 = 안내 글 없음
        assert old not in JS


def test_gallery_moves_by_row():
    assert "const GCOLS = 3;" in JS
    assert 'if (c.v === "gal") { galMove(c, d, true); return }' in JS
    assert "galMove(c, d); return }" in JS                  # 좌우 = 한 장씩


def test_toast_band_and_lock_box():
    m = re.search(r"^\.toast \{([^}]*)\}", CSS, re.M)
    assert m and "top: 32px" in m[1] and "bottom" not in m[1] and "#1c1c1e" in m[1]
    assert "#scr.light .toast" not in CSS                   # 밝은 화면에서도 같은 색
    assert "toastT = null; toastK = 0" in JS and not re.search(r"toastT = null;(?! toastK = 0)", JS)
    assert "hvlock" not in JS + CSS and re.search(r"\.lcards \{[^}]*left: 14px; right: 14px; bottom: 26px", CSS)   # 01/02 두 줄 카드
