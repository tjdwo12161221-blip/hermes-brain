"""가상 기기 「화면 키 · 갤러리 · 알림」 누르기 검사 (개발용, 윈도우 파이썬 + Playwright, 창 없이 headless).
12/31 실물 기기를 써 보고 정한 네 가지를 펌웨어와 같게 맞췄는지 봄. 가짜 뇌 = tools/check_web_device.py 것.

  py tools/check_web_keys.py --out <캡처 폴더> [--sizes phone390,pc]

보는 것: 1 꺼진 화면 = 화면 키만 (짧게 = 켜기 · 1 초 길게 = 안 켜고 진동 · 다른 키 · L1 은 안 먹음 · 누른 채 꺼진 키도) · 상태판 ·
길게 확정 중에 화면을 끄면 안 보냄 · 2 갤러리 위아래 = 줄 · 좌우 = 한 장 · 3 잠깐 뜨는 알림 = 위쪽 진한 띠 (자리 · 색 · 나누기 · ✓ !) ·
4 잠금 화면 알림 = 큰 초록 칸 두 줄 · 5 뒤로 키 = 짧게 뒤로 · 0.5 초 길게 세션 칸 ↔ 앱 칸 (01/01 · 01/02). CSP 위반 · 페이지 오류 0.
"""
import argparse
import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_web as cw  # noqa: E402
import check_web_device as cd  # noqa: E402
import check_web_walkie as wk  # noqa: E402

SIZES = {"phone390": (390, 844), "pc": (1280, 900)}
OFF, SEL = "sleeping", "cur().sel || 0"

# 기기 화면 (360 × 640) 안 값으로 잰 자리 · 모양
BOX = """(q) => { const e = document.querySelector('#scr ' + q); if (!e) return null; const s = getComputedStyle(e);
  return { x: e.offsetLeft, y: e.offsetTop, w: e.offsetWidth, h: e.offsetHeight, r: s.borderRadius, bg: s.backgroundColor, bd: s.borderTopWidth + ' ' + s.borderTopColor,
           fs: s.fontSize, fw: s.fontWeight, c: s.color, t: e.innerText, lh: s.lineHeight } }"""
TOAST = "(a) => { toast(...a); return null }"


class Keys:
    """기기 그림 위 키를 손가락 (마우스) 으로 누름"""
    AT = {"C": (.5, .5), "U": (.5, .12), "D": (.5, .88), "L": (.12, .5), "R": (.88, .5)}

    def __init__(self, pg):
        self.pg = pg

    def down(self, k):
        q, (fx, fy) = ("#pad", self.AT[k]) if k in self.AT else ("#" + k, (.5, .5))
        r = self.pg.locator(q).bounding_box()
        self.pg.mouse.move(r["x"] + r["width"] * fx, r["y"] + r["height"] * fy)
        self.pg.mouse.down()

    def up(self, wait=150):
        self.pg.mouse.up()
        self.pg.wait_for_timeout(wait)

    def press(self, k, ms=60, wait=150):
        self.down(k)
        self.pg.wait_for_timeout(ms)
        self.up(wait)


def check_screen_key(pg, fx, run, shot):
    ks, ev = Keys(pg), pg.evaluate
    on = lambda: ev("wakeScreen(); autoOff = 0; draw()")                                    # noqa: E731
    off = lambda: ev("BOARD.manual = false; wakeScreen(); draw(); hvScreen()")  # noqa: E731

    ks.press("kEsc", wait=300)
    run.need(ev(OFF), "1 화면 키 = 끄기")
    n, dep = ev("HAPLOG.length"), ev("stack.length")
    for k, ms in (("C", 60), ("C", 800), ("U", 60), ("D", 700), ("L", 60), ("R", 60), ("kVoice", 60), ("kVoice", 800), ("l1a", 60), ("l1a", 900)):
        ks.press(k, ms)
        run.need(ev(OFF), "1 꺼진 화면에서 %s (%d ms) = 안 먹음" % (k, ms))
        ev("sleeping || hvScreen()")
    for k in ("Enter", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Tab", "Backspace", "h", "l"):
        run.key(k, 80)
        run.need(ev(OFF), "1 꺼진 화면에서 글쇠 %s = 안 먹음" % k)
        ev("sleeping || hvScreen()")
    pg.locator("#pad").hover()
    pg.mouse.wheel(0, 120)
    pg.wait_for_timeout(100)
    run.need(ev(OFF), "1 꺼진 화면에서 휠 = 안 먹음")
    run.need(ev("HAPLOG.length") == n and ev("stack.length") == dep and not ev("toastT"), "1 안 먹는 키 = 진동 · 화면 · 알림도 없음")

    off()
    ks.press("kEsc", 1250, 200)
    last = ev("HAPLOG[HAPLOG.length - 1] || {}")
    run.need(ev(OFF) and str(last.get("name", "")).startswith("pocket"), "1 화면 키 길게 = 안 켜고 진동 %r" % last)
    ks.press("kEsc", 60, 250)
    run.need(not ev(OFF), "1 화면 키 짧게 = 켜기")
    run.key("Escape", 200)
    run.need(ev(OFF), "1 Esc 글쇠 = 끄기")
    run.hold("Escape", 1250)
    pg.wait_for_timeout(150)
    run.need(ev(OFF), "1 Esc 글쇠 길게 = 진동만")
    run.key("Escape", 200)
    run.need(not ev(OFF), "1 Esc 글쇠 짧게 = 켜기")

    # 누른 채 화면이 꺼진 키 = 끝까지 버림 (꺼진 채로도, 다시 켠 뒤에도)
    for k in ("C", "D", "kVoice"):
        on()
        ks.down(k)
        pg.wait_for_timeout(80)
        run.key("Escape", 900)
        run.need(ev(OFF), "1 %s 누른 채 꺼짐 = 길게 · 반복이 안 켬" % k)
        ks.up()
        run.need(ev(OFF), "1 %s 누른 채 꺼짐 = 뗌이 안 켬" % k)
    on()
    ev("stack = [stack[0]]; stack.push({ v: 'settings', sel: 0 }); draw()")
    ks.down("D")
    pg.wait_for_timeout(80)
    a = ev(SEL)
    run.key("Escape", 100)
    run.key("Escape", 100)
    pg.wait_for_timeout(900)
    run.need(not ev(OFF) and ev(SEL) == a, "1 끄고 켠 뒤 누르던 키가 되살아나지 않음 %r → %r" % (a, ev(SEL)))
    ks.up()
    ev("stack = [stack[0]]; draw()")

    # 글: 잠금 화면 · 조작 안내
    off()
    t = pg.locator("#scr .lock").inner_text()
    run.need("화면 키 = 열기" in t and "화면 키 길게 = 답 기다리는 수만큼 진동" in t and "아무 키" not in t and "짧게" not in t, "1 잠금 화면 글 %r" % t)
    on()
    ev("stack.push({ v: 'help' }); draw()")
    run.need("꺼진 때 짧게 = 켜기, 길게 = 답 기다리는 수만큼 진동 (다른 키는 안 먹음)" in pg.locator("#scr .help").inner_text(), "1 조작 안내 글")
    ev("stack.pop(); draw()")

    # 충전 중 상태판: 꺼진 채 = 화면 키만 · 켜진 채 = 아무 키 (화면 키도) 닫기만
    ev("devStat.charging = true")
    off()
    hint = lambda: pg.locator("#scr .bhint").inner_text() if ev("BOARD.shown") else ""  # noqa: E731
    run.need(hint() == "충전 중 상태판 · 화면 키 = 열기", "1 꺼진 채 상태판 글 %r" % hint())
    shot("k1_board_off")
    ks.press("C")
    ks.press("l1a", 500)
    run.need(ev("sleeping && BOARD.shown"), "1 꺼진 채 상태판 = 다른 키 안 먹음")
    ks.press("kEsc", 1250)
    run.need(ev("sleeping && BOARD.shown") and ev("HAPLOG[HAPLOG.length - 1].name").startswith("pocket"), "1 꺼진 채 상태판 화면 키 길게 = 진동만")
    ks.press("kEsc")
    run.need(not ev("sleeping || BOARD.shown"), "1 꺼진 채 상태판 화면 키 짧게 = 열기")
    for k in ("D", "C", "kVoice", "kEsc"):
        ev("BOARD.manual = true; draw()")
        run.need(ev("BOARD.shown") and hint() == "아무 키 = 닫기", "1 켜진 상태판 글 %r" % hint())
        ks.press(k)
        run.need(not ev("sleeping || BOARD.shown"), "1 켜진 상태판 = %s 가 닫기만" % k)
    # PC 글쇠 Tab · Backspace (아래 키 길게 · 짧게) 도 닫기만 (뒤로 나가지 않음)
    for k in ("Tab", "Backspace"):
        ev("stack = [stack[0]]; stack.push({ v: 'settings', sel: 0 }); BOARD.manual = true; draw()")
        n = ev("stack.length")
        run.key(k, 200)
        run.need(not ev("BOARD.shown") and ev("stack.length") == n, "1 켜진 상태판 = PC %s 이 닫기만" % k)
    ev("BOARD.manual = false; if (stack.length > 1) stack.pop(); devStat.charging = false; draw()")

    # 길게 확정 막대가 차는 중에 화면을 끄면 안 보냄
    wk.ask_on(fx, wk.A, fx["next"]["req"], state="done")
    ev("hvGo(%r)" % wk.A)
    run.wait("document.querySelectorAll('#scr .hvopts.nx .hvopt').length > 0", "1 다음 후보 줄")
    ev("BOARD.manual = true; draw()")
    run.key("h", 200)
    run.need(not ev("BOARD.shown"), "1 켜진 상태판 = PC h (가운데 길게) 가 닫기만")
    ev("BOARD.manual = false; draw()")
    # 상태판이 막 뜰 때가 된 순간 가운데를 눌러도 막대 위를 안 덮음 (누름 = 쓰는 중)
    ev("devStat.charging = true; addEventListener('pointerdown', () => { lastInput = Date.now() - 60000 }, { capture: true, once: true })")
    ks.down("C")
    pg.wait_for_timeout(200)
    run.need(ev("!!HC.on && !BOARD.shown"), "1 막대가 차는 동안 상태판이 안 덮음")
    ks.up(300)
    ev("devStat.charging = false; draw()")
    m = len(run.posts("/api/tell")) + len(run.posts("/api/answer"))
    ks.down("C")
    pg.wait_for_timeout(200)
    run.need(ev("!!HC.on"), "1 막대 차는 중")
    run.key("Escape", 1000)
    ks.up(3600)
    run.need(ev(OFF) and len(run.posts("/api/tell")) + len(run.posts("/api/answer")) == m, "1 막대 차는 중에 끄면 안 보냄")
    on()


def check_back(pg, fx, run, shot):
    """아래 키 (01/01): 짧게 = 뒤로 · 칸 첫 화면이면 끝 진동만 · 0.5 초 길게 = 어디서든 세션 칸 ↔ 앱 칸 · 하던 것 (세는 글 · 보내는 줄) 은 누르자마자 취소."""
    ks, ev = Keys(pg), pg.evaluate
    KIND, DEP = "TABS[stack[0].tab || 0].k", "stack.length"
    last = lambda: str((ev("HAPLOG[HAPLOG.length - 1] || {}") or {}).get("name", ""))  # noqa: E731

    def at(kind, *push):
        """kind 칸 첫 화면 + 위에 쌓을 화면"""
        ev("([k, p]) => { if (sleeping) input(); BOARD.manual = false; pendingSend = null; const h = stack[0]; h.tab = TABS.findIndex(t => t.k === k); h.key = null; h.sel = 0;"
           " stack = [h, ...p]; draw() }", [kind, list(push)])
        pg.wait_for_timeout(60)

    run.need(pg.locator("#kVoice b").text_content() == "뒤로", "5 키 글자 = 뒤로")
    # 칸 첫 화면: 짧게 = 그대로 (끝 진동)
    for kind in ("muse", "rec", "set"):
        at(kind)
        ks.press("kVoice", 60, 250)
        run.need(ev(KIND) == kind and ev(DEP) == 1 and not ev(OFF), "5 %s 칸 첫 화면 짧게 = 칸 그대로 (지금 %s)" % (kind, ev(KIND)))
        run.need(last() == "soft" or last() == "edge", "5 첫 화면 짧게 = 끝 진동 %r" % last())
    # 길게 = 누른 채 0.5 초에 바뀜 · 떼도 더 안 바뀜
    at("muse")
    ks.down("kVoice")
    pg.wait_for_timeout(250)
    run.need(ev(KIND) == "muse", "5 0.25 초 = 아직 그대로")
    pg.wait_for_timeout(330)
    run.need(ev(KIND) != "muse", "5 0.5 초 길게 = 누른 채 앱 칸으로")
    ks.up(250)
    run.need(ev(KIND) != "muse" and ev(DEP) <= 2, "5 뗌 = 더 안 바뀜")
    ks.press("kVoice", 660, 250)
    run.need(ev(KIND) == "muse", "5 다시 길게 = 세션 칸으로")
    # 안쪽 화면: 짧게 = 한 단계 · 길게 = 접고 바로 전환
    at("set", {"v": "help"})
    ks.press("kVoice", 60, 200)
    run.need(ev(KIND) == "set" and ev(DEP) == 1, "5 안쪽 짧게 = 한 단계 뒤로")
    at("set", {"v": "help"})
    ks.press("kVoice", 660, 250)
    run.need(ev(KIND) == "muse" and ev(DEP) == 1, "5 안쪽 길게 = 접고 세션 칸 (지금 %s · %s 단)" % (ev(KIND), ev(DEP)))
    # 설정 값 고르는 중: 짧게 = 되돌리고 그 줄 · 길게 = 되돌리고 전환
    for ms, want in ((60, "set"), (660, "muse")):
        at("set")
        ev("(() => { const c = curS(), k = 'repeatMs'; c.edit = k; c.orig = S[k]; S[k] = 999; draw() })()")
        ks.press("kVoice", ms, 250)
        run.need(ev(KIND) == want and ev("S.repeatMs") != 999, "5 값 고르는 중 %d ms = 되돌림 · %s" % (ms, want))
    # 갤러리 = 뒤로 가면 「열기」 줄 · 카메라 = 「켜기」 줄 (01/02)
    at("gal", {"v": "gal", "sel": 0})
    ks.press("kVoice", 60, 250)
    run.need(ev(KIND) == "gal" and ev(DEP) == 1, "5 갤러리 짧게 = 첫 화면 (지금 %s)" % ev("cur().v"))
    at("cam", {"v": "cam"})
    ks.press("kVoice", 60, 250)
    run.need(ev(KIND) == "cam" and ev(DEP) == 1 and not ev("camStream"), "5 카메라 짧게 = 끄고 켜기 줄로")
    # 같이 누르고 있던 방향 = 그 누름은 끝
    at("set")
    run.key("ArrowDown", 60)
    ks.down("D")
    pg.wait_for_timeout(100)
    ev("document.getElementById('kVoice').dispatchEvent(new PointerEvent('pointerdown', { pointerId: 9, bubbles: true, cancelable: true }))")
    pg.wait_for_timeout(500)
    a = ev(SEL)
    pg.wait_for_timeout(450)
    run.need(ev(KIND) == "muse" and ev(SEL) == a, "5 전환 뒤 누르던 방향이 안 이어짐")
    ev("document.getElementById('kVoice').dispatchEvent(new PointerEvent('pointerup', { pointerId: 9, bubbles: true }))")
    ks.up()
    # 하던 것 = 누르자마자 취소만 (칸 · 화면 그대로, 길게 눌러도)
    wk.ask_on(fx, wk.A, fx["next"]["req"], state="done")
    ev("hvGo(%r)" % wk.A)
    run.wait("document.querySelectorAll('#scr .hvopts.nx .hvopt').length > 0", "5 다음 후보 줄")
    n = len(run.posts("/api/answer"))
    ks.down("C")
    pg.wait_for_timeout(200)
    run.need(ev("!!HC.on"), "5 보내는 줄 막대가 참")
    ev("document.getElementById('kVoice').dispatchEvent(new PointerEvent('pointerdown', { pointerId: 9, bubbles: true, cancelable: true }))")
    run.need(not ev("HC.on"), "5 누르자마자 보내는 줄 끊음")
    pg.wait_for_timeout(700)
    run.need(ev(KIND) == "muse" and len(run.posts("/api/answer")) == n, "5 끊은 키 = 안 보냄 · 칸 그대로")
    ev("document.getElementById('kVoice').dispatchEvent(new PointerEvent('pointerup', { pointerId: 9, bubbles: true }))")
    ks.up()
    at("muse")
    ev("(() => { pendingSend = { sid: %r, label: '시험', until: Date.now() + 3000 }; draw() })()" % wk.A)
    ks.down("kVoice")
    run.need(not ev("pendingSend"), "5 세는 중 = 누르자마자 취소")
    pg.wait_for_timeout(660)
    ks.up(200)
    run.need(ev(KIND) == "muse", "5 취소한 키 = 길게여도 칸 그대로")
    # PC 글쇠: Backspace = 뒤로 · Tab = 전환
    at("set", {"v": "help"})
    run.key("Backspace", 150)
    run.need(ev(KIND) == "set" and ev(DEP) == 1, "5 Backspace = 뒤로")
    at("set", {"v": "help"})
    run.key("Tab", 300)
    run.need(ev(KIND) == "muse", "5 Tab = 바로 전환")
    at("set", {"v": "help"})
    t = pg.locator("#scr .help").inner_text()
    run.need("뒤로 키" in t and "길게 = 세션 칸 ↔ 앱 칸" in t and "Backspace = 뒤로" in t and "아래 키" not in t, "5 조작 안내 글")
    shot("k5_help")
    ev("stack = [stack[0]]; draw()")


def check_gallery(pg, run, shot):
    ks, ev = Keys(pg), pg.evaluate
    ev("""async () => { await galOpen(); for (let i = 0; i < 8; i++) { const cv = document.createElement('canvas'); cv.width = 320; cv.height = 240;
        const g = cv.getContext('2d'); g.fillStyle = 'hsl(' + i * 45 + ' 60% 55%)'; g.fillRect(0, 0, 320, 240); await galAdd(cv) } }""")
    gal_go(run)
    run.wait("cur().v === 'gal' && GAL.list.length === 8", "2 사진 8 장")

    def walk(frm, k, to, what):
        ev("cur().sel = %d; draw()" % frm)
        ks.press(k)
        got = ev("cur().v === 'gal' ? cur().sel : -1")
        run.need(got == to, "2 %s: %d → %s (나온 것 %s)" % (what, frm, to, got))
    # 0 1 2 / 3 4 5 / 6 7
    for frm, k, to, what in ((0, "D", 3, "아래 = 아랫줄"), (4, "D", 7, "아래 = 아랫줄"), (5, "D", 7, "아랫줄에 그 칸이 없으면 마지막"), (6, "D", 6, "마지막 줄 = 안 움직임"),
                             (7, "D", 7, "마지막 줄 = 안 움직임"), (7, "U", 4, "위 = 윗줄"), (3, "U", 0, "위 = 윗줄"), (2, "U", 2, "맨 윗줄 = 안 움직임"),
                             (1, "R", 2, "오른쪽 = 한 장"), (2, "R", 3, "오른쪽 = 한 장"), (3, "L", 2, "왼쪽 = 한 장")):
        walk(frm, k, to, what)
    shot("k2_gal")
    ev("cur().sel = 1; draw()")
    ks.press("C", 800, 200)
    run.need(ev("!!cur().multi"), "2 여러 장 고르기")
    walk(1, "D", 4, "여러 장 고르기 아래 = 아랫줄")
    ev("cur().multi = null; draw()")
    for frm, k in ((0, "L"), (7, "R")):
        gal_go(run)
        pg.wait_for_timeout(250)
        ev("cur().sel = %d; draw()" % frm)
        ks.press(k, wait=500)
        run.need(ev("tabNow().k") != "gal", "2 끝에서 더 (%s) = 옆 칸" % k)


def wk_go(run, k):
    run.pg.evaluate("(k) => { const i = TABS.findIndex(t => t.k === k); stack = [stack[0]]; stack[0].tab = i; stack[0].sel = 0; stack[0].key = null; draw() }", k)


def gal_go(run):
    """갤러리 칸 → 가운데 = 들어가기"""
    wk_go(run, "gal")
    run.key("Enter", 250)


def check_toast(pg, run, shot):
    ev = pg.evaluate
    ink = {"bg": "rgb(28, 28, 30)", "bd": "1px rgb(58, 58, 60)", "r": "16px", "x": 8, "y": 32, "w": 344}

    def up(*a):
        ev(TOAST, list(a))
        return ev(BOX, ".toast")

    def part(q):
        return ev(BOX, ".toast " + q)
    for theme in ("light", "dark"):
        ev("(t) => { S.theme = t; draw() }", theme)
        b = up("갤러리에 저장 · 8장", 1)
        run.need(b and all(b[k] == v for k, v in ink.items()), "3 띠 자리 · 색 (%s) %r" % (theme, b))
        shot("k3_toast_ok_" + theme)
    ev("S.theme = 'light'; draw()")
    t, s, i = part(".tt"), part(".ts"), part(".ti")
    run.need(t and (t["t"], t["fs"], t["fw"], t["c"]) == ("갤러리에 저장", "21px", "700", "rgb(255, 255, 255)"), "3 제목 %r" % t)
    run.need(s and (s["t"], s["fs"], s["c"]) == ("8장", "17px", "rgb(199, 199, 204)") and abs(float(s["lh"][:-2]) - 22.1) < .2, "3 까닭 %r" % s)
    run.need(i and (i["t"], i["bg"], i["w"], i["h"]) == ("✓", "rgb(48, 209, 88)", 30, 30), "3 됨 표시 %r" % i)
    run.need(i and i["x"] == 13 and t["x"] == 13 + 30 + 12, "3 표시와 글 사이 12 (%r · %r)" % (i and i["x"], t and t["x"]))
    up("못 찍었어요 · 저장할 곳이 없어요 (108 · FF 00)", 2, 4000)
    s, c, i = part(".ts"), part(".tc"), part(".ti")
    run.need(s and s["t"] == "저장할 곳이 없어요" and c and (c["t"], c["fs"], c["c"]) == ("108 · FF 00", "13px", "rgb(142, 142, 147)"), "3 못 함 까닭 · 점검 글 %r %r" % (s, c))
    run.need(i and (i["t"], i["bg"]) == ("!", "rgb(255, 69, 58)"), "3 못 함 표시 %r" % i)
    shot("k3_toast_bad")
    pg.wait_for_timeout(2500)
    run.need(ev("!!toastT"), "3 시간을 준 알림 = 4 초")
    b = up("보냄 · 긴 말 " + "아주 긴 까닭이 이어지면 세 줄까지만 보이고 나머지는 줄임표로 끝나야 합니다 " * 3)
    s = part(".ts")
    run.need(part(".ti") is None, "3 앞 알림의 ✓ · ! 표시가 안 남음")
    run.need(s and s["h"] in (66, 67), "3 까닭 = 세 줄까지 %r" % (s and s["h"]))
    shot("k3_toast_long")
    b = up("나누는 점이 없는 아주 긴 알림 글이 한 줄에서 잘리지 않고 세 줄까지 내려가며 보여야 합니다 그다음은 줄임표")
    t = part(".tt")
    run.need(part(".ts") is None and t["h"] > 60 and b["h"] < 120, "3 점 없는 긴 글 = 제목 세 줄까지 %r" % t)
    shot("k3_toast_long_title")
    up("폰 · PC 에서 연결해 주세요")
    run.need(part(".tt")["t"] == "폰 · PC 에서 연결해 주세요" and part(".ts") is None, "3 앞이 한 글자 = 안 나눔")
    up("연결 풀림 · 다시 맞추기 (PC 에서 짝 QR)")
    run.need(part(".ts")["t"] == "다시 맞추기 (PC 에서 짝 QR)" and part(".tc") is None, "3 보통 알림의 괄호 = 까닭에 그대로")
    pg.wait_for_timeout(1900)
    run.need(ev(BOX, ".toast") is None, "3 보통 알림 = 1.5 초 뒤 사라짐")
    # 실제 길: 카메라 찍기 = 됨 표시
    wk_go(run, "cam")
    run.key("Enter", 600)
    run.wait("(() => { const v = document.querySelector('#camLayer video'); return v && v.videoWidth > 0 })()", "3 가짜 카메라", 8000)
    run.key("Enter", 350)
    run.wait("(document.querySelector('#scr .toast .ti') || {}).innerText === '✓'", "3 찍기 = 됨 ✓", 2000)
    shot("k3_cam")
    ev("window.__ga = galAdd; galAdd = async () => null")
    pg.wait_for_timeout(1500)
    run.key("Enter", 350)
    run.wait("(document.querySelector('#scr .toast .ti') || {}).innerText === '!'", "3 못 찍음 = 못 함 !", 2000)
    ev("galAdd = window.__ga; stack = [stack[0]]; draw()")
    pg.wait_for_timeout(1700)


def check_lock(pg, run, shot):
    ev = pg.evaluate
    ev("wakeScreen(); window.__un = unseen; unseen = s => s.id === %r; draw(); hvScreen()" % wk.A)
    name = ev("TABS.find(t => t.sid === %r).n" % wk.A)
    b, l1, l2 = ev(BOX, ".hvlock"), ev(BOX, ".hvlock .ln"), ev(BOX, ".hvlock .lc")
    run.need(b and (b["x"], b["y"], b["w"], b["r"], b["bg"]) == (14, 318, 332, "20px", "rgb(48, 199, 94)"), "4 초록 칸 자리 %r" % b)
    run.need(l1 and (l1["t"], l1["fs"], l1["fw"], l1["c"]) == (name, "24px", "700", "rgb(255, 255, 255)"), "4 첫 줄 = 세션 이름 %r" % l1)
    run.need(l2 and (l2["t"], l2["fs"], l2["fw"]) == ("새 답 1", "17px", "700"), "4 둘째 줄 %r" % l2)
    shot("k4_lock_one")
    ev("unseen = () => true; draw()")
    names, n = ev("TABS.filter(t => t.k === 'muse').map(t => t.n)"), ev("TABS.filter(t => t.k === 'muse').length")
    l1, l2 = ev("document.querySelector('#scr .hvlock .ln')?.textContent"), ev("document.querySelector('#scr .hvlock .lc')?.textContent")
    run.need(n > 1 and l1 == " · ".join(names) and l2 == "새 답 %d" % n, "4 여럿 = 이름을 · 로 이음 %r %r" % (l1, l2))
    ev("TABS.filter(t => t.k === 'muse').forEach(t => { t.n0 = t.n; t.n = '아주 긴 세션 이름 열여섯' }); draw()")
    b2 = ev(BOX, ".hvlock")
    run.need(b2 and b and b2["h"] == b["h"], "4 이름이 넘쳐도 한 줄 (…) %r" % b2)
    shot("k4_lock_many")
    ev("sleepAt = Date.now() - 61000; draw()")
    run.need(ev("!!document.querySelector('#scr .lock.dim .hvlock')"), "4 60 초 뒤 같이 어두워짐")
    shot("k4_lock_dim")
    ev("TABS.filter(t => t.n0).forEach(t => { t.n = t.n0 }); unseen = () => false; draw()")
    run.need(ev(BOX, ".hvlock") is None, "4 새 답 없음 = 칸 없음")
    ev("unseen = window.__un; wakeScreen(); draw()")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--sizes", default="phone390,pc")
    a = ap.parse_args(argv)
    from playwright.sync_api import sync_playwright
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    fx0 = cd.fixtures(str(cw.ROOT / "tests" / "fixtures" / "web_fake.json"), str(cd.DEV_FX))
    fx = copy.deepcopy(fx0)
    srv, base = cd.serve(fx, Path(cw.webapp.WEB_DIR))
    total = 0
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True, args=cd.MEDIA_ARGS)
            for size in a.sizes.split(","):
                fx.clear()
                fx.update(copy.deepcopy(fx0))
                w, h = SIZES[size]
                ctx = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=2, has_touch=size != "pc", is_mobile=size != "pc")
                ctx.grant_permissions(["camera", "microphone"], origin=base)
                ctx.add_init_script(cw.INIT)
                pg = ctx.new_page()
                errs, run = [], cd.Run(pg, size)
                run.base, run.log = base, srv.log
                pg.on("console", lambda m, e=errs: e.append("console %s: %s" % (m.type, m.text))
                      if m.type in ("error", "warning") and not m.text.startswith(cd.KNOWN_WARN) and not cd.known_fail(m) else None)
                pg.on("pageerror", lambda x, e=errs: e.append("pageerror: %s" % x))

                def shot(tag, pg=pg, size=size):
                    pg.locator("#scrwrap").screenshot(path=str(out / ("%s_%s.png" % (size, tag))))
                pg.goto(base + "/device")
                pg.wait_for_timeout(900)
                pg.locator("#start").click() if pg.locator("#start").is_visible() else None
                run.wait("TABS.some(t => t.k === 'muse')", "세션 칸")
                for f in (lambda: check_screen_key(pg, fx, run, shot), lambda: check_gallery(pg, run, shot),
                          lambda: check_toast(pg, run, shot), lambda: check_lock(pg, run, shot), lambda: check_back(pg, fx, run, shot)):
                    try:
                        f()
                    except Exception as e:
                        run.bad.append("멈춤: %s" % str(e).splitlines()[0][:200])
                        pg.mouse.up()
                csp = pg.evaluate("window.__csp") or []
                ctx.close()
                total += len(run.bad) + len(csp) + len(errs)
                print("%-8s 틀림 %d · CSP %d · 오류 %d" % (size, len(run.bad), len(csp), len(errs)))
                for x in (run.bad + csp + errs)[:60]:
                    print("    ", x[:260])
            b.close()
    finally:
        srv.shutdown()
    print("합계: 문제 %d 건" % total)
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
