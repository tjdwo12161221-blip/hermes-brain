"""가상 기기 「실물과 같이 맞춘 것」 (01/02) 누르기 검사 (개발용, 윈도우 파이썬 + Playwright, 창 없이 headless).
가짜 뇌 = tools/check_web_device.py 것. 실물 펌웨어와 같은 글 · 같은 시간 · 같은 조작인지 봄.

  py tools/check_web_same.py --out <캡처 폴더> [--sizes phone390,pc] [--only s1,s4]

보는 것: s1 갤러리 = 「열기」 를 눌러야 사진 · s2 뒤로 키 길게 0.5 초 · s3 잠금 60 초 뒤 꺼짐 · s4 불빛 (주황 하나) · s5 처음 키 안내 없음 ·
k1 설정 값 좌우 · k2 키 이름 · k3 화면 키 오래 · k4 한글 숫자 · k5 긴 이름 두 줄 · k6 말하는 중 화면 키 · k7 받은 말에 L1 · k8 끊긴 때 사진 L1 ·
k9 「새 녹음」 먼저 · k10 카메라 3 분 · k11 물음이 열린 세션 · k15 게임 켜는 중 · k16 뷰어 2 배 · k17 알림 끔 ·
n1 잠금 화면 (아이폰식 · 두 줄 카드) · n2 충전 중 화면 (모든 세션) · n3 화면 어둡게 · n4 답한 뒤 다음 물음으로 ·
n5 화면 모드 · n6 보내기 · 저장 실패 = 짧게 두 번 · n7 오류로 멈춘 세션 (불빛 · 잠금 카드) · n8 끝 불빛 = 그 뒤 세션들 ·
n9 멈춤 불빛 = 10 분 뒤 저절로 꺼짐 (카드는 남음) · n10 화면을 한 번도 안 누름 = 진동 안 부름 ·
n11 세션마다 색 (불빛 · 세션 칸 점 · 잠금 · 충전 중 카드 점 · 깜빡임 없음).
"""
import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_web_keys as ky  # noqa: E402
import check_web_msgs as ms  # noqa: E402
import check_web_twelve as tw  # noqa: E402
import check_web_walkie as w  # noqa: E402

A, B = w.A, w.B
ONLY = set()
TOAST = tw.TOAST
ORANGE = "rgb(232, 89, 12)"
LABEL = "(document.querySelector('#scr .view .gi .sl') || {}).textContent || ''"
PILL = "(document.querySelector('#scr .hvhd .hvpill') || {}).textContent || ''"
PUT = """async (n) => { for (let i = 0; i < n; i++) { const cv = document.createElement('canvas'); cv.width = 320; cv.height = 240;
  const g = cv.getContext('2d'); g.fillStyle = 'hsl(' + i * 70 + ' 60% 55%)'; g.fillRect(0, 0, 320, 240); await galAdd(cv) } }"""


def both(pg, shot, tag):
    """밝은 · 어두운 화면 둘 다 찍음."""
    was = pg.evaluate("S.theme")
    for t in ("light", "dark"):
        pg.evaluate("(t) => { toastT = null; S.theme = t; draw() }", t)
        shot(tag + "_" + t)
    pg.evaluate("(t) => { S.theme = t; draw() }", was)


def s1(pg, fx, run, shot):
    ks, ev = ky.Keys(pg), pg.evaluate
    tw.fresh(pg, fx, run)
    ms.go_tab(run, "cam")
    run.key("ArrowRight", 500)
    run.need(ev("tabNow().k") == "gal" and ev("stack.length") == 1, "좌우로 옴 = 첫 화면")
    run.need(ev("document.querySelectorAll('#scr .galgrid').length") == 0, "사진 격자가 바로 안 뜸")
    run.need(ev("GAL.ready === null"), "들어가기 전 = 안 불러옴")
    run.need(ev(LABEL) == "열기" and ev(PILL) == "", "「열기」 · 장수를 모르면 알약 없음 (%s · %s)" % (ev(LABEL), ev(PILL)))
    box = "(() => { const r = document.querySelector('#scr .view .gi .sic'); return [r.offsetWidth, r.offsetHeight, getComputedStyle(r).borderRadius].join() })()"
    gal = ev(box)
    run.need(ev("document.querySelector('#scr .sic.gal ellipse').getBoundingClientRect().width") > 5, "사진 그림이 보임")
    both(pg, shot, "s1_first")
    run.key("ArrowLeft", 500)
    run.need(ev("tabNow().k") == "cam" and ev(box) == gal, "첫 화면 짜임 = 카메라와 같음 (%s · %s)" % (gal, ev(box)))
    run.need(ev("document.querySelector('#scr .sic.cam circle').getBoundingClientRect().width") > 5, "카메라 그림이 보임")
    both(pg, shot, "s1_cam")
    ev(PUT, 7)
    run.key("ArrowRight", 500)
    run.need(ev(PILL) == "7장", "알약 = 장수 (%s)" % ev(PILL))
    both(pg, shot, "s1_first_n")
    ks.press("D")
    run.need(ev("tabNow().k") == "gal" and ev("stack.length") == 1, "위아래 = 그대로")
    ks.press("C", wait=400)
    run.need(ev("cur().v") == "gal" and ev("document.querySelectorAll('#scr .galgrid img').length") == 7, "가운데 = 사진 격자")
    both(pg, shot, "s1_grid")
    ks.press("R")
    run.need(ev("cur().sel") == 1, "안에서 오른쪽 = 한 장")
    nxt = ev("TABS[TABS.findIndex(t => t.k === 'gal') + 1].k")
    ks.press("kVoice", wait=300)
    run.need(ev("tabNow().k") == "gal" and ev("stack.length") == 1 and ev(LABEL) == "열기", "뒤로 = 첫 화면")
    for k, to in (("L", "cam"), ("R", nxt)):
        ms.go_tab(run, "gal")
        ks.press(k, wait=450)
        run.need(ev("tabNow().k") == to, "첫 화면에서 %s = 옆 칸 %s" % (k, to))
    ms.go_tab(run, "gal")
    ks.press("C", wait=400)
    ev("cur().sel = 6; draw()")
    ks.press("R", wait=450)
    run.need(ev("tabNow().k") == nxt, "맨 끝 사진에서 더 = 옆 칸")
    ks.press("L", wait=450)
    run.need(ev("tabNow().k") == "gal" and ev("stack.length") == 1, "다른 칸에 갔다 오면 첫 화면")
    ks.press("C", wait=400)
    ks.press("kVoice", 650, 350)
    ks.press("kVoice", 650, 350)
    run.need(ev("tabNow().k") == "gal" and ev("stack.length") == 1, "세션 칸에 갔다 와도 첫 화면 (%s)" % ev("tabNow().k"))
    # 새로 열고 갤러리에 안 들어간 채 찍어도 저장
    tw.fresh(pg, fx, run)
    ev(PUT, 1)
    pg.wait_for_timeout(300)
    tw.fresh(pg, fx, run)
    run.need(ev("galOpen().then(() => GAL.list.length)") == 8, "안 들어간 채 찍은 사진도 남음")


def s2(pg, fx, run, shot):
    ks, ev = ky.Keys(pg), pg.evaluate
    tw.fresh(pg, fx, run)
    run.need(ev("LAYER_MS") == 500, "0.5 초")
    ks.down("kVoice")
    pg.wait_for_timeout(430)
    run.need(ev("tabNow().k") == "muse", "0.43 초 = 아직 그대로")
    pg.wait_for_timeout(300)
    run.need(ev("tabNow().k") != "muse", "0.5 초 넘음 = 누른 채 앱 칸")
    ks.up()


def s3(pg, fx, run, shot):
    ev = pg.evaluate
    tw.fresh(pg, fx, run)
    seen = "[...document.querySelectorAll('#scr .lock > *')].filter(e => e.offsetWidth).length"
    for t in ("light", "dark"):
        ev("(t) => { S.theme = t; wakeScreen(); draw(); hvScreen() }", t)
        run.need(ev(seen) > 0, "잠금 화면 (%s)" % t)
        ev("sleepAt = Date.now() - 59000; draw()")
        run.need(ev(seen) > 0, "59 초 = 아직 보임 (%s)" % t)
        ev("sleepAt = Date.now() - 60001; draw()")
        st = ev("(() => { const s = getComputedStyle(document.querySelector('#scr .lock')); return s.backgroundColor + ' ' + s.backgroundImage })()")
        run.need(ev(seen) == 0 and st == "rgb(0, 0, 0) none", "60 초 = 꺼짐 (%s · %s)" % (t, st))
        shot("s3_off_" + t)
    ky.Keys(pg).press("kEsc", wait=300)
    run.need(ev("!sleeping"), "화면 키 = 다시 켜짐")


def s4(pg, fx, run, shot):
    ev = pg.evaluate
    tw.fresh(pg, fx, run)
    led = """(i) => { const h = document.getElementById(i), e = i === 'kL1' ? h.querySelector('i') : h, s = getComputedStyle(e);
      return { on: h.classList.contains('on'), c: i === 'kL1' ? s.borderTopColor : s.backgroundColor, o: s.opacity, a: s.animationName, t: s.transitionDuration } }"""
    first = ev("TABS.filter(t => t.sid).map(t => t.sid)")[0]
    for state, req, un, on in (("working", None, False, False), ("question", dict(w.ASK1), False, True), ("done", None, True, True), ("done", None, False, False)):
        ev("""([sid, state, req, un]) => { clearInterval(window.__p); HV.order = [sid]; const s = find(sid); s.state = state; s.req = req;
              window.__u = window.__u || unseen; unseen = x => x.id === sid && un; draw() }""", [first, state, req, un])
        pg.wait_for_timeout(550)
        x = ev(led, "h1")
        what = "%s%s" % (state, " · 안 본 답" if un else "")
        run.need(x["on"] == on and x["a"] == "none" and "0.4s" in x["t"], "%s = %s %r" % (what, "켜짐" if on else "꺼짐", x))
        run.need((x["c"] == ORANGE) == on, "%s 색 %r" % (what, x["c"]))
        shot("s4_led_%s%s" % (state, "_new" if un else ""))
    ev("unseen = window.__u; 0")
    ev("window.__n = tabNews; tabNews = () => 0; leds()")
    run.need(not ev(led, "kL1")["on"], "앱 칸 새 소식 없음 = L1 꺼짐")
    ev("tabNews = t => t.k === 'rec' ? 1 : 0; draw()")
    pg.wait_for_timeout(550)
    x = ev(led, "kL1")
    run.need(x["on"] and x["a"] == "none" and x["c"] == ORANGE and x["o"] == "1", "앱 칸 새 소식 = L1 주황 %r" % x)
    shot("s4_led_l1")
    ev("tabNews = () => 0; meet = { bad: '', q: [], live: { lines: [] } }; leds()")
    run.need(ev(led, "kL1")["on"], "회의 녹음 중 = L1 켜짐")
    ev("meet = null; leds()")
    run.need(not ev(led, "kL1")["on"], "녹음 끝 = L1 꺼짐")
    ev("tabNews = window.__n; 0")


def s5(pg, fx, run, shot):
    ks, ev = ky.Keys(pg), pg.evaluate
    ev("localStorage.removeItem('keysSeen')")
    tw.fresh(pg, fx, run)
    pg.wait_for_timeout(2600)
    run.need(ev("cur().v") != "help" and ev("typeof keysFirst") == "undefined", "처음 열어도 안내 없음")
    ev("stack = [stack[0], { v: 'help' }]; draw()")
    t = pg.locator("#scr .help").inner_text()
    run.need("화면 키" in t and "뒤로 키" in t and "불빛" in t, "조작 안내 화면은 그대로")
    both(pg, shot, "s5_help")
    ks.press("C")
    run.need(ev("stack.length") == 1, "가운데 = 닫기")


def k1(pg, fx, run, shot):
    ks, ev = ky.Keys(pg), pg.evaluate
    tw.fresh(pg, fx, run)
    ms.go_tab(run, "set")
    d = ev("""(() => { const c = curS(), d = SETTINGS.find(d => d.opts && d.opts.length >= 3); S[d.key] = d.opts[1][0]; c.edit = d.key; c.orig = S[d.key]; draw(); return { k: d.key, o: d.opts.map(o => o[0]) } })()""")
    val = lambda: ev("(k) => S[k]", d["k"])                 # noqa: E731
    ks.press("R")
    run.need(val() == d["o"][2] and ev("curS().edit") == d["k"], "오른쪽 = 다음 값 (%r)" % val())
    ks.press("L")
    ks.press("L")
    run.need(val() == d["o"][0], "왼쪽 = 앞 값 (%r)" % val())
    ks.press("L")
    run.need(val() == d["o"][0] and ev("tabNow().k") == "set", "첫 값에서 왼쪽 = 그대로")
    ks.press("D")
    run.need(val() == d["o"][1], "아래 = 그대로 다음 값")
    both(pg, shot, "k1_set_edit")
    ks.press("kVoice")
    run.need(not ev("curS().edit"), "뒤로 = 그만")
    ks.press("L", wait=450)
    run.need(ev("tabNow().k") != "set", "고르는 중이 아니면 좌우 = 옆 칸")


def k2(pg, fx, run, shot):
    ev = pg.evaluate
    tw.fresh(pg, fx, run)
    ev("(a) => { pendingSend = { sid: a, label: '시험', at: Date.now() + 3000 }; draw() }", A)
    run.need(pg.locator("#scr .undo .uh").inner_text() == "뒤로 키 = 취소", "3 초 세는 글")
    shot("k2_undo")
    ev("(a) => { pendingSend = null; stack = [stack[0]]; saidOpen(a, '버튼을 파란색으로') }", A)
    run.need("뒤로 키 = 버리기" in pg.locator("#scr").inner_text(), "말한 글 화면")
    shot("k2_said")
    ev("stack = [stack[0], { v: 'voice', phase: 'keep', why: 'PC 에 못 보냈어요', buf: new Int16Array(48000) }]; draw()")
    run.need("뒤로 키 = 버리기" in pg.locator("#scr").inner_text(), "못 보낸 녹음 화면")
    body = pg.locator("body").inner_text()
    ev("stack = [stack[0], { v: 'help' }]; draw()")
    body += pg.locator("#scr").inner_text()
    run.need("위 키" not in body and "아래 키" not in body, "「위 키」 · 「아래 키」 라는 글이 없음")


def k3(pg, fx, run, shot):
    ks, ev = ky.Keys(pg), pg.evaluate
    tw.fresh(pg, fx, run)
    ks.down("kEsc")
    pg.wait_for_timeout(1250)
    run.need(ev("!sleeping"), "누르고 있는 동안 = 켜져 있음")
    ks.up(250)
    run.need(ev("sleeping"), "오래 눌렀다 떼어도 끔")
    n = ev("HAPLOG.length")
    ks.press("kEsc", 1250, 250)
    run.need(ev("sleeping") and ev("HAPLOG.length") > n, "꺼진 때 1 초 = 안 켜고 진동")
    ks.press("kEsc", wait=250)
    run.need(ev("!sleeping"), "짧게 = 켜기")
    ks.down("kEsc")
    ev("sleepNow()")
    ks.up(250)
    run.need(ev("sleeping"), "누르는 사이 저절로 꺼짐 = 다시 안 켬")


def k4(pg, fx, run, shot):
    ev = pg.evaluate
    tw.fresh(pg, fx, run)
    for t, no in (("이", None), ("일", None), ("삼.", None), ("이 번", 2), ("이번", 2), ("사번.", 4), ("2", 2), ("2번", 2), ("3 번", 3), ("이걸로", None)):
        run.need(ev("(t) => matchNo(t)", t) == no, "「%s」 = %r (%r)" % (t, no, ev("(t) => matchNo(t)", t)))


def k5(pg, fx, run, shot):
    ev = pg.evaluate
    tw.fresh(pg, fx, run)
    lines = """(() => { const e = document.querySelector('#scr .mun'), r = document.createRange(); r.selectNodeContents(e);
      const lh = parseFloat(getComputedStyle(e).lineHeight) || parseFloat(getComputedStyle(e).fontSize) * 1.2;
      const st = document.querySelector('#scr .must').getBoundingClientRect(), m = e.getBoundingClientRect();
      return { n: Math.round(e.offsetHeight / lh), cut: e.scrollHeight > e.offsetHeight + 2, t: e.textContent, hit: m.right > st.left + 1 && m.bottom > st.top && m.top < st.bottom } })()"""
    for state in ("done", "working"):
        for name, n in (("표 고치기", 1), ("창고 리모델링 도면 검토와 견적", 2), ("아주 긴 세션 이름이 이어져서 두 줄에도 다 안 들어가는 창고 리모델링 도면 검토", 2)):
            tw.state(pg, fx, run, A, title=name, state=state)
            x = ev(lines)
            run.need(x["t"] == name and x["n"] == n and not x["hit"], "%s 「%s」 %r" % (state, name, x))
            if n == 2:
                both(pg, shot, "k5_name_%s_%d" % (state, len(name)))


def k6(pg, fx, run, shot):
    ks, ev = ky.Keys(pg), pg.evaluate
    tw.fresh(pg, fx, run)
    ks.press("D")
    pg.keyboard.down("l")
    pg.wait_for_timeout(600)
    run.need(ev("cur().v === 'voice' && cur().phase === 'rec'"), "말하는 중")
    n = ev("HAPLOG.length")
    ks.press("kEsc", wait=200)
    h = ev("(n) => HAPLOG.slice(n).map(x => x.n || x.name || x.k || JSON.stringify(x))", n)
    run.need(ev("!sleeping") and ev("cur().v") == "voice", "화면 키 = 안 꺼짐")
    run.need(len(h) == 1, "끝 진동 하나만 %r" % h)
    ks.press("kEsc", 1200, 200)
    run.need(ev("!sleeping"), "오래 눌러도 안 꺼짐")
    ev("voiceCancel = true")
    pg.keyboard.up("l")
    pg.wait_for_timeout(500)
    ev("stack = [stack[0]]; draw()")
    ks.press("kEsc", wait=250)
    run.need(ev("sleeping"), "말을 마치면 화면 키 = 끄기")


def k7(pg, fx, run, shot):
    ks, ev = ky.Keys(pg), pg.evaluate
    ms.msgs_state(fx)
    st = json.dumps(fx, ensure_ascii=False)
    was, run.fx0 = run.fx0, st
    pg.route("**/api/msgs?*", lambda r: r.fulfill(status=200, content_type="application/json",
             body=json.dumps(ms.MSGS.get(r.request.url.split("src=")[1].split("&")[0], []), ensure_ascii=False)))
    fails = {"n": 0}

    def voice(r):
        if fails["n"]:
            fails["n"] -= 1
            return r.fulfill(status=502, content_type="application/json", body='{"error": "시험"}')
        r.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "text": "두 시에 간다고 답 써 줘"}, ensure_ascii=False))
    pg.route("**/api/voice*", voice)
    try:
        tw.fresh(pg, fx, run)
        ms.go_tab(run, "tg")
        run.wait("msgRows('tg').length > 0", "텔레 목록")
        run.key("Enter", 500)
        run.need(ev("cur().v") == "msg", "받은 말 글")
        mid = ev("cur().id")
        pg.keyboard.down("l")
        pg.wait_for_timeout(700)
        run.need("떼면 넘길 때 붙일 한마디로" in pg.locator("#scr").inner_text(), "말하는 화면 글")
        shot("k7_talk")
        pg.keyboard.up("l")
        run.wait("cur().v === 'hand'", "세션 고르기로")
        run.need(ev("cur().kind === 'msgs' && cur().note === '두 시에 간다고 답 써 줘'") and ev("cur().ids") == [mid], "그 글 + 한마디 %r" % ev("[cur().ids, cur().note]"))
        both(pg, shot, "k7_hand")
        run.key("Enter", 300)
        ks.press("C", 950, wait=700)
        b = [json.loads(r["body"]) for r in run.posts("/api/msgs/hand")][-1:]
        run.need(b and b[0].get("ids") == [mid] and b[0].get("text") == "두 시에 간다고 답 써 줘" and b[0].get("sid"), "POST /api/msgs/hand %r" % b)
        # 못 보낸 녹음 → 가운데 = 다시 보내기 → 같은 길
        ms.go_tab(run, "tg")
        run.key("Enter", 500)
        fails["n"], run.offline = 1, True                   # 일부러 낸 502
        run.hold("l", 800)
        run.wait("cur().v === 'voice' && cur().phase === 'keep'", "못 보냄 = 녹음을 들고 있음")
        run.key("Enter", 500)
        run.wait("cur().v === 'hand' && cur().kind === 'msgs'", "다시 보내기 = 그 글에 붙임")
    finally:
        pg.unroute("**/api/msgs?*")
        pg.unroute("**/api/voice*")
        run.fx0, run.offline = was, False


def k8(pg, fx, run, shot):
    ks, ev = ky.Keys(pg), pg.evaluate
    tw.fresh(pg, fx, run)
    ks.press("D")
    ev(PUT, 1)
    ev("stack = [stack[0], { v: 'photo', id: GAL.list[0].id, sel: 0 }]; window.__d = devLink; devLink = () => 'off'; draw()")
    for hold in (900, 100):
        ev("toastT = null; draw()")
        ks.press("l1a", hold, 250)
        run.need(ev("cur().v") == "photo" and ev(TOAST) == "지금은 사진 메모를 못 붙여요", "끊긴 때 사진 L1 (%d ms) = %r" % (hold, ev(TOAST)))
    shot("k8_photo_off")
    ev("devLink = window.__d; toastT = null; draw()")
    ks.down("l1a")
    pg.wait_for_timeout(600)
    run.need(ev("cur().v") == "voice", "붙어 있으면 전처럼 메모")
    ev("voiceCancel = true")
    ks.up(500)


def k9(pg, fx, run, shot):
    ks, ev = ky.Keys(pg), pg.evaluate
    tw.fresh(pg, fx, run)
    on = "!!(homeItems()[stack[0].sel] || {}).meetItem"
    ms.go_tab(run, "rec")
    run.need(ev("homeItems().filter(x => x.rec).length") > 0 and ev(on), "들어오면 「새 녹음」")
    both(pg, shot, "k9_rec")
    ks.press("U")
    run.need(not ev(on), "위 = 카드로")
    k = ev("stack[0].key")
    ks.press("R", wait=450)
    ks.press("L", wait=450)
    run.need(ev(on), "옆 칸에 갔다 와도 「새 녹음」")
    ks.press("U")
    ks.press("kVoice", 650, 350)
    ks.press("kVoice", 650, 350)
    run.need(ev("tabNow().k") == "rec" and ev(on), "세션 칸에 갔다 와도 「새 녹음」")
    ks.press("U")
    pg.wait_for_timeout(2300)
    run.need(ev("stack[0].key") == k, "그 칸에 있는 동안 = 고른 줄 그대로")


def k10(pg, fx, run, shot):
    ks, ev = ky.Keys(pg), pg.evaluate
    tw.fresh(pg, fx, run)
    ms.go_tab(run, "cam")
    ks.press("C", wait=300)
    run.wait("!!camStream", "카메라 켜짐", 8000)
    ev("touchAt = Date.now() - 175000")
    ks.press("U")
    pg.wait_for_timeout(1300)
    run.need(ev("cur().v") == "cam", "손을 대면 다시 3 분")
    ev("touchAt = Date.now() - 179000; wakeScreen()")
    run.wait("cur().v === 'home'", "3 분 = 첫 화면", 4000)
    run.need(ev("tabNow().k") == "cam" and not ev("!!camStream"), "카메라 꺼짐")


def k11(pg, fx, run, shot):
    ks, ev = ky.Keys(pg), pg.evaluate
    tw.fresh(pg, fx, run)
    ev(PUT, 1)
    w.ask_on(fx, B, w.DANGER)
    run.wait("(find(%s).req || {}).kind === 'perm'" % json.dumps(B), "허락 물음")
    photos = lambda: len([r for r in run.log if r["path"] == "/api/photo"])       # noqa: E731
    ev("stack = [stack[0], { v: 'photo', id: GAL.list[0].id, sel: 0 }, { v: 'gsend', id: GAL.list[0].id, sel: 0, note: '' }]; draw()")
    i = ev("(b) => sessItems(cur()).findIndex(x => x.sid === b)", B)
    run.need(i >= 0, "물음이 열린 세션도 보임")
    ev("(i) => { cur().sel = i; draw() }", i)
    row = "document.querySelector('#scr .camops .op.sel')"
    run.need(ev(row + ".classList.contains('asks')") and ev("getComputedStyle(%s).color" % row) == "rgb(142, 142, 147)" and not ev(row + ".innerText").strip().endswith("길게"), "회색 줄 · 「길게」 없음")
    both(pg, shot, "k11_asks")
    for msec in (60, 900):
        ev("toastT = null; draw()")
        ks.press("C", msec, 200)
        run.need(ev(TOAST) == "답을 먼저 해 주세요" and ev("cur().v") == "gsend" and photos() == 0, "누름 %d ms = %r" % (msec, ev(TOAST)))
    shot("k11_toast")
    tw.state(pg, fx, run, B, state="done", req=None)
    run.need(ev(row + ".innerText").strip().endswith("길게"), "답한 뒤 = 보낼 수 있음")
    ks.press("C", 950, wait=900)
    run.need(photos() == 1, "길게 = 보냄")


def k15(pg, fx, run, shot):
    ks, ev = ky.Keys(pg), pg.evaluate
    tw.fresh(pg, fx, run)
    ms.go_tab(run, "game")
    ev("window.__e = emuStart; emuStart = async () => {}; gameStart('rom:x.gba')")
    pg.wait_for_timeout(300)
    run.need(ev("game && game.status") == "불러오는 중…", "켜는 중")
    ks.press("kEsc", wait=200)
    run.need(ev("!!game"), "화면 키 = 그대로")
    ks.press("kVoice", wait=400)
    run.need(not ev("!!game") and ev("tabNow().k") == "game" and ev("stack.length") == 1, "뒤로 키 = 그만두기")
    ev("emuStart = window.__e; 0")


def k16(pg, fx, run, shot):
    ks, ev = ky.Keys(pg), pg.evaluate
    tw.fresh(pg, fx, run)
    ev("""stack = [stack[0], { v: 'pdf', st: 'ok', pages: [{}, {}], p: 0, z: 2, x: 90, y: 0, PW: 720, PH: 900, vw: 360, vh: 500 }]; window.__w = draw; draw = () => {}""")
    ks.press("L")
    run.need(ev("cur().x") == 0, "2 배 왼쪽 = 옮김")
    for _ in range(3):
        ks.press("L")
    run.need(ev("cur().v") == "pdf" and ev("cur().x") == 0, "2 배 왼쪽 끝 = 안 닫힘")
    ev("draw = window.__w; stack = [stack[0]]; draw()")


def k17(pg, fx, run, shot):
    ev = pg.evaluate
    tw.fresh(pg, fx, run)
    w.ask_on(fx, B, w.ASK1)
    run.wait("queue().length > 0", "물음")
    for mode, want in (("off", 0), ("all", 1)):
        n = ev("""(m) => { S.alerts = m; REMIND.clear(); remindTick(); REMIND.forEach(x => { x.t -= 11 * 60000 }); const n = HAPLOG.length; toastT = null; remindTick();
                  return HAPLOG.slice(n).filter(h => h.why === 'remind').length + (toastT ? 10 : 0) }""", mode)
        run.need(n == want * 11, "알림 %s = 10 분 뒤 %s (%r)" % (mode, "울림" if want else "안 울림", n))


def ask(rid, q, *labels):
    return {"id": rid, "kind": "ask", "questions": [{"q": q, "header": "", "multi": False, "options": [{"label": x, "desc": ""} for x in labels or ("예", "아니요")]}]}


def crowd(pg, fx, run, rows, path="/device"):
    """가짜 뇌의 세션 목록을 통째로: [(번호, 제목, 상태, 그 밖)]. 탭 줄 순서 = 적은 순서. 끝난 세션 = 안 본 답 (old=1 이면 본 것)."""
    tw.fresh(pg, fx, run, path)
    st = fx["GET /api/state"]
    base = copy.deepcopy(w.sess(fx, A))
    out = []
    for sid, title, state, kw in rows:
        x = dict(copy.deepcopy(base), id=sid, title=title, state=state, req=None, text="", note="", outbox=[], since=None)
        x.update({k: v for k, v in kw.items() if k != "old"})
        out.append(x)
    st["sessions"] = out
    fx["GET /api/session"] = {x["id"]: {"id": x["id"], "feed": [{"me": "", "items": [{"t": x["text"], "final": True}] if x["text"] else []}], "more": False} for x in out}
    w.bump(fx, "crowd")
    run.wait("data && data.v === %s" % json.dumps(st["v"]), "세션 목록", 9000)
    pg.evaluate("""([ids, old]) => { HV.order = ids; HV.aik = ''; seen.clear(); find(ids[0]) && ids.forEach(i => { if (old.includes(i)) seen.add(qkey(find(i))) });
      hvSeenTick = () => {}; stack = [stack[0]]; draw() }""", [[r[0] for r in rows], [r[0] for r in rows if r[3].get("old")]])


CARDS = """[...document.querySelectorAll('#scr .lock .lc')].map(c => [c.querySelector('em').textContent, c.querySelector('b').textContent, c.querySelector('p').textContent])"""
MORE = "(document.querySelector('#scr .lock .lmore') || {}).textContent || ''"
LBOX = """(q) => { const e = document.querySelector('#scr .lock ' + q); if (!e) return null; const s = getComputedStyle(e); let x = 0, y = 0;
  for (let n = e; n && n.id !== 'scr'; n = n.offsetParent) { x += n.offsetLeft; y += n.offsetTop }
  return { x, y, w: e.offsetWidth, h: e.offsetHeight, fs: s.fontSize, fw: s.fontWeight, c: s.color, bg: s.backgroundColor, r: s.borderRadius, ls: s.letterSpacing } }"""
LONG = "아주 긴 세션 이름이라서 한 줄에 다 안 들어가는 것 · 평면 대안 비교 보고서"
DANGER_Q = {"id": "p:1", "kind": "perm", "tool": "Bash", "desc": "git push", "danger": False}
FIVE = [("c:1", "위키 정리", "done", {"text": "표를 고쳤어요.\n\n둘째 줄", "note": "메모"}),
        ("c:2", LONG, "question", {"req": ask("q:2", "표는 본문 끝에 둘까요, 부록으로 뺄까요? 분량이 길어서 여쭤봅니다")}),
        ("c:3", "배포", "question", {"req": DANGER_Q}),
        ("c:4", "견적표", "done", {"text": "**굵게** 시작\n▸ 요약: 옛 것\n▸ 요약: 견적 세 곳을 견줌\n▸ 다음: 하나 | 둘"}),
        ("c:5", "끝난 세션", "done", {"text": "다 봄", "old": 1}),
        ("c:6", "렌더", "working", {"note": "그림 그리는 중", "since": 300}),
        ("c:7", "받아 오기", "stalled", {"note": "오류 · 연결 끊김"})]


def n1(pg, fx, run, shot):
    """잠금 화면: 상태 줄 · 날짜 · 시계 · 두 줄 카드. 옛 초록 칸 · 안내 글 · 막대 · 그러데이션 없음."""
    ev = pg.evaluate
    crowd(pg, fx, run, FIVE)
    ev("devStat.battery = 76; devStat.charging = false; LINK.chg = false; S.theme = 'light'; hvScreen()")
    got = ev(CARDS)
    run.need(got == [["물음", LONG, FIVE[1][3]["req"]["questions"][0]["q"]], ["물음", "배포", "허락 요청: git push"], ["새 답", "위키 정리", "표를 고쳤어요."]], "카드 = 물음 먼저 셋 %r" % got)
    run.need(ev(MORE) == "외 2", "넘으면 외 N (멈춤도 셈) (%s)" % ev(MORE))
    run.need(ev("document.querySelectorAll('#scr .hvlock, #scr .lhint, #scr .lbar, #scr .hvbat, #scr .board').length") == 0, "옛 것 없음")
    d, c, k, b, p = (ev(LBOX, q) for q in (".ldate", ".lclock", ".lc", ".lc b", ".lc p"))
    run.need((d["y"], d["fs"], d["fw"]) == (78, "21px", "400"), "날짜 %r" % d)
    run.need((c["y"], c["fs"], c["fw"], c["ls"]) == (104, "108px", "700", "-3px"), "시계 %r" % c)
    run.need((k["x"], k["w"], k["r"]) == (14, 332, "20px") and (b["fs"], b["fw"], p["fs"], p["fw"]) == ("19px", "700", "15.5px", "400"), "카드 %r %r %r" % (k, b, p))
    bot = ev("(() => { const l = [...document.querySelectorAll('#scr .lock .lc')].pop(); return 640 - (l.offsetParent.offsetTop + l.offsetTop + l.offsetHeight) })()")
    run.need(bot == 26, "맨 아래 카드 = 아래에서 26 (%s)" % bot)
    for t, bg, fg, gr in (("light", "rgb(242, 242, 247)", "rgb(17, 17, 17)", "rgb(110, 110, 115)"), ("dark", "rgb(0, 0, 0)", "rgb(255, 255, 255)", "rgb(152, 152, 159)")):
        ev("(t) => { S.theme = t; draw() }", t)
        x = ev("""(() => { const g = q => getComputedStyle(document.querySelector('#scr ' + q)); const L = [...document.querySelectorAll('#scr .lock .lc em')].map(e => getComputedStyle(e).color);
                   return [g('.lock').backgroundColor, g('.lock').backgroundImage, g('.lock').color, g('.lmore').color, L[0], L[2], g('.lc').backgroundColor] })()""")
        run.need(x == [bg, "none", fg, gr, ORANGE, gr, "rgba(0, 0, 0, 0.06)" if t == "light" else "rgba(255, 255, 255, 0.13)"], "색 %s %r" % (t, x))
    ev("S.theme = 'light'; draw()")
    both(pg, shot, "n1_many")
    # 요약 줄 (맨 끝 것) · 답이 비면 메모 · 그것도 비면 「다 됨」
    texts = ev("['c:4'].map(i => lockText(find(i))).concat([{ state: 'done', text: '', note: '▸ 요약: 한 줄' }, { state: 'done', text: '▸ 다음: 가 | 나', note: '' }, { state: 'done', text: '## 머리\\n글', note: '' }, { state: 'question', note: '' }, { state: 'question', req: { kind: 'perm', tool: 'Bash' } }].map(lockText))")
    run.need(texts == ["견적 세 곳을 견줌", "한 줄", "다 됨", "머리", "질문 있음", "허락 요청: Bash"], "둘째 줄 글 %r" % texts)
    # 상태 줄: 왼쪽 PC · 오른쪽 와이파이 · 배터리
    s = ev(r"""(() => { const r = q => document.querySelector('#scr .lock .lks ' + q).getBoundingClientRect(), L = document.querySelector('#scr .lock').getBoundingClientRect(), z = L.width / 360;
      return [(r('.nb').left - L.left) / z, (L.right - r('.bt').right) / z, r('.lk').left > r('.nb').right, document.querySelector('#scr .lock .lks').innerText.replace(/\s+/g, ' ')] })()""")
    run.need(abs(s[0] - 22) < 1 and abs(s[1] - 20) < 1.5 and s[2] and s[3].split() == ["PC", "76%"], "상태 줄 %r" % s)
    ev("window.__bl = brainLink; brainLink = () => 'off'; draw()")
    run.need(ev("document.querySelector('#scr .lock .nb').innerText") == "PC 끊김", "끊김 글")
    i = ev("(() => { const s = getComputedStyle(document.querySelector('#scr .lock .nb i')), n = getComputedStyle(document.querySelector('#scr .lock .nb')); return [s.backgroundColor, s.borderTopStyle, n.color] })()")
    run.need(i == ["rgba(0, 0, 0, 0)", "solid", "rgb(110, 110, 115)"], "빈 고리 · 회색 %r" % i)
    both(pg, shot, "n1_off")
    ev("brainLink = window.__bl; window.__m = meetTick; meetTick = () => {}; meet = { t0: Date.now() - 760500, q: [], live: {} }; draw()")
    run.need(ev("document.querySelector('#scr .lock .lrec').innerText.trim()") == "녹음 12:40", "녹음 알약")
    both(pg, shot, "n1_rec")
    ev("meet.t0 = Date.now() - 3760500; draw()")
    run.need(ev("document.querySelector('#scr .lock .lrec').innerText.trim()") == "녹음 1:02:40", "한 시간부터")
    # 글자 크게 + 끊김 + 녹음 = 안 겹침 (넘치면 시계만)
    ev("meet.t0 = Date.now() - 760500; brainLink = () => 'off'; S.zoom = 1.3; layout(); draw()")
    fit = "(() => { const L = document.querySelector('#scr .lock'), r = q => L.querySelector(q).getBoundingClientRect(), t = L.querySelector('.lrec'); return [r('.lrec').right < r('.dst').left && r('.lrec').left > r('.nb').right, t.scrollWidth <= t.offsetWidth && t.offsetHeight < 30, t.innerText.trim(), r('.bt').right <= L.getBoundingClientRect().right] })()"
    run.need(ev(fit) == [True, True, "12:40", True], "크게 · 녹음 알약 %r" % ev(fit))
    shot("n1_rec_big")
    ev("window.__w = meetWhy; meetWhy = () => ''; try { window.__m() } finally { meetWhy = window.__w }")
    run.need(ev(fit) == [True, True, "12:40", True], "크게 · 초가 바뀐 뒤 %r" % ev(fit))
    ev("brainLink = window.__bl; S.zoom = 1; layout()")
    ev("meet = null; meetTick = window.__m; draw()")
    # 글자 크게 = 시계 안 덮음 · 안 넘침
    for z in (1.3, 1, 0.65):
        ev("(z) => { S.zoom = z; layout(); draw() }", z)
        x = ev("""(() => { const q = s => document.querySelector('#scr .lock ' + s), c = q('.lclock'), l = q('.lcards'); return [l.offsetTop >= c.offsetTop + c.offsetHeight, c.scrollWidth <= document.querySelector('#scr').offsetWidth,
                  document.querySelectorAll('#scr .lock .lc').length, (q('.lmore') || {}).textContent] })()""")
        run.need(x[0] and x[1] and x[2] + int((x[3] or "외 0").split()[1]) == 5, "글자 %s %r" % (z, x))
        shot("n1_zoom%s" % z)
    ev("S.zoom = 1; layout(); draw()")
    # 늘 어두운 화면 (카메라) 에서 꺼도 화면 모드를 따름
    ev("stack.push({ v: 'photo', id: 'x', sel: 0 }); draw()")
    run.need(ev("document.querySelector('#scr').classList.contains('light')"), "사진 화면에서 꺼도 밝은 잠금")
    ev("stack = [stack[0]]; draw()")
    crowd(pg, fx, run, FIVE[:2][1:])
    ev("devStat.battery = 76; devStat.charging = LINK.chg = false; hvScreen()")
    run.need(len(ev(CARDS)) == 1 and ev(MORE) == "", "물음 하나")
    both(pg, shot, "n1_one")
    ev("seen.add(qkey(find('c:2'))); draw()")
    run.need(ev(CARDS) == [], "열어 본 물음 = 안 나옴")
    both(pg, shot, "n1_calm")


def n2(pg, fx, run, shot):
    """충전 중 화면 = 같은 모양 + 모든 세션 넷까지 (물음 → 새 답 → 멈춤 → 일하는 중)."""
    ev = pg.evaluate
    crowd(pg, fx, run, FIVE)
    ev("devStat.battery = 60; devStat.charging = true; S.theme = 'light'; seen.add(qkey(find('c:2'))); hvScreen()")
    run.need(ev("BOARD.shown"), "충전 중 화면")
    got = [x[:2] for x in ev(CARDS)]
    run.need(got == [["물음", LONG], ["물음", "배포"], ["새 답", "위키 정리"], ["새 답", "견적표"]] and ev(MORE) == "외 2", "본 물음도 · 넷까지 %r %s" % (got, ev(MORE)))
    t = ev("document.querySelector('#scr .lock').innerText")
    run.need("상태판" not in t and "충전 중" not in t and "⚡60%" in t.replace(" ", ""), "글 %r" % t)
    both(pg, shot, "n2_many")
    ev("sleepAt = Date.now() - 61000; draw()")
    run.need(ev("document.querySelectorAll('#scr .lock .lc')[0].offsetHeight") > 0, "충전 중 = 60 초 뒤에도 보임")
    crowd(pg, fx, run, [FIVE[1], FIVE[5], FIVE[6], FIVE[4]])
    ev("devStat.battery = 60; devStat.charging = true; hvScreen()")
    got = ev(CARDS)
    run.need([x[0] for x in got] == ["물음", "멈춤", "일하는 중"] and got[1][2] == "오류 · 연결 끊김" and got[2][2].startswith("그림 그리는 중 · "), "멈춤 · 일하는 중 · 본 답은 없음 %r" % got)
    both(pg, shot, "n2_all")
    ev("MUSE.pick(find('c:2'), MUSE.opts(find('c:2')).list[0], true); draw()")
    run.need([x[0] for x in ev(CARDS)] == ["멈춤", "일하는 중"], "방금 답한 물음 = 뺌")
    ev("devStat.charging = false; input(); BOARD.manual = true; draw()")
    run.need(ev("BOARD.shown") and "닫기" not in ev("document.querySelector('#scr .lock').innerText"), "손으로 연 상태판 = 같은 모양")
    ky.Keys(pg).press("C", wait=200)
    run.need(not ev("BOARD.shown") and not ev("sleeping"), "아무 키 = 닫기")


def n3(pg, fx, run, shot):
    ks, ev = ky.Keys(pg), pg.evaluate
    tw.fresh(pg, fx, run)
    d = ev("SETTINGS.map(d => [d.key, d.label, (d.opts || []).map(o => o[1]).join(), d.def])")
    i = [x[0] for x in d].index("hapCh")
    run.need(d[i + 1][:2] == ["_calls", "숨긴 통화 상대"], "채널 진동 다음 = 숨긴 통화 상대 %r" % d[i + 1])
    run.need(d[i + 2] == ["dimMin", "화면 어둡게", "10분 뒤,30분 뒤,안 함", 10], "설정 줄 %r" % d[i + 2])
    ms.go_tab(run, "set")
    ev("curS().sel = SETTINGS.findIndex(d => d.key === 'dimMin'); draw()")
    both(pg, shot, "n3_row")
    ev("S.dimMin = 10; stack[0].tab = 0; draw()")
    dim = "document.body.classList.contains('dim')"
    br = "getComputedStyle(document.querySelector('#scrwrap')).filter"
    ev("lastInput = Date.now() - 599000; lastChange = Date.now(); poll()")
    run.need(not ev(dim), "10 분 전 = 그대로")
    for key in ("D", "R", "kVoice", "L1", "C"):
        ev("lastInput = Date.now() - 601000; lastChange = Date.now(); poll()")
        run.need(ev(dim) and ev(br) == "brightness(0.12)", "10 분 = 12%% (%s · %s)" % (key, ev(br)))
        if key == "D":
            shot("n3_dim")
        if key == "L1":
            run.hold("l", 300)
        else:
            ks.press(key, wait=120)
        run.need(not ev(dim), "%s = 밝아짐" % key)
    ev("lastInput = Date.now() - 601000; stack = [stack[0]]; stack[0].tab = 0; draw(); window.__t = tabNow().sid; poll()")
    ks.press("R", wait=400)
    run.need(ev("tabNow().sid !== window.__t"), "어두울 때 누른 키도 먹음")
    ev("gameStart('stars'); lastInput = Date.now() - 601000; poll()")
    run.need(not ev(dim), "게임 = 안 어두움")
    ev("gameStop(true); S.dimMin = 0; lastInput = Date.now() - 6010000; poll()")
    run.need(not ev(dim), "안 함")
    fx["GET /api/settings"] = {"dimMin": 30}
    ev("loadSettings()")
    run.wait("S.dimMin === 30", "저장된 값을 씀")


def n4(pg, fx, run, shot):
    """물음에 답하면 확인 글이 사라질 때 다음 물음 세션으로."""
    ks, ev = ky.Keys(pg), pg.evaluate
    q = lambda n: ("c:%d" % n, "세션 %d" % n, "question", {"req": ask("q:%d" % n, "%d 번 물음" % n, "하나", "둘")})  # noqa: E731
    sid = "tabNow().sid"
    answer = "(i) => { const s = find(i); MUSE.pick(s, MUSE.opts(s).list[0], %s, %s) }"

    def start(at, rows):
        crowd(pg, fx, run, rows)
        ev("(a) => { stack = [stack[0]]; stack[0].tab = TABS.findIndex(t => t.sid === a); draw() }", at)

    rows = [q(1), q(2), ("c:3", "세션 3", "working", {}), q(4)]
    start("c:2", rows)
    ev(answer % ("true", "false"), "c:2")
    pg.wait_for_timeout(1100)
    run.need(ev(sid) == "c:2", "「보냄」 이 떠 있는 동안 = 그 자리")
    ev("window.__s = 0; window.__h = hvSlide; hvSlide = (...a) => { window.__s = a[0]; window.__h(...a) }; window.__n = HAPLOG.length")
    run.wait("tabNow().sid === 'c:4'", "1.5 초 뒤 = 오른쪽 가장 가까운 물음", 1500)
    run.need(ev("window.__s") == 1 and ev("HAPLOG.length === window.__n") and ev("stack.length") == 1, "옆으로 밀림 · 진동 없음 · 안 쌓임")
    ev("(i) => { const s = find(i); MUSE.pick(s, MUSE.opts(s).list[0], false, true) }", "c:4")
    pg.wait_for_timeout(2200)
    run.need(ev(sid) == "c:4" and ev("!!pendingSend"), "되돌리기 띠 3 초 동안 = 그 자리")
    run.wait("tabNow().sid === 'c:1'", "오른쪽에 없으면 맨 왼쪽부터", 2500)
    ev(answer % ("true", "false"), "c:1")
    pg.wait_for_timeout(2200)
    run.need(ev(sid) == "c:1", "더 없으면 그 자리")
    # 취소 · 다시 물어봐 · 딴 데로 감 · 꺼짐 · 거절
    start("c:2", rows)
    ev(answer % ("false", "true"), "c:2")
    ks.press("kVoice", wait=300)
    pg.wait_for_timeout(3600)
    run.need(ev(sid) == "c:2", "취소 = 안 넘어감")
    ev("(i) => { const s = find(i); MUSE.pick(s, { act: 'again' }, true) }", "c:2")
    pg.wait_for_timeout(2000)
    run.need(ev(sid) == "c:2", "「다시 물어봐」 = 안 넘어감")
    start("c:2", rows)
    ev(answer % ("true", "false"), "c:2")
    ks.press("L", wait=300)
    at = ev(sid)
    pg.wait_for_timeout(1900)
    run.need(at != "c:2" and ev(sid) == at, "그새 딴 데로 감 = 그대로")
    start("c:2", rows)
    ev(answer % ("true", "false"), "c:2")
    ev("hvScreen()")
    pg.wait_for_timeout(1900)
    ev("HV.jump = null; input()")
    pg.wait_for_timeout(400)
    run.need(ev(sid) == "c:2", "화면을 끔 = 안 넘어감")
    start("c:2", rows)
    fx["POST /api/answer"] = {"ok": False, "error": "이미 닫힌 물음"}
    ev(answer % ("true", "false"), "c:2")
    pg.wait_for_timeout(2200)
    run.need(ev(sid) == "c:2", "답이 거절됨 = 안 넘어감")
    fx.pop("POST /api/answer")
    # 누르고 있으면 뗄 때까지
    start("c:2", rows)
    ev(answer % ("true", "false"), "c:2")
    ks.down("C")
    pg.wait_for_timeout(450)
    pg.wait_for_timeout(1500)
    run.need(ev(sid) == "c:2", "누르고 있는 동안 = 기다림")
    ks.up()
    # 넘어갈 세션이 그새 닫힘 = 그때 줄에서 다시
    start("c:2", rows)
    ev(answer % ("true", "false"), "c:2")
    w.sess(fx, "c:4").update(state="done", req=None, text="끝")
    w.bump(fx, "t")
    ev("poll()")
    run.wait("tabNow().sid === 'c:1'", "그새 닫힌 물음은 건너뜀", 3000)
    # 허락 · 말로 답
    start("c:1", [("c:1", "허락", "question", {"req": DANGER_Q}), q(2)])
    ev("(i) => { const s = find(i); MUSE.pick(s, { act: 'allow' }, true) }", "c:1")
    run.wait("tabNow().sid === 'c:2'", "허락도", 3000)
    # 말로 답 (L1): 되돌리기 띠 3 초 뒤
    start("c:2", rows)
    fx["POST /api/voice"]["text"] = "1번"
    ks.press("D", wait=300)
    run.hold("l", 1000)
    run.wait("!!pendingSend", "말로 고름")
    run.need(ev(sid) == "c:2", "띠가 떠 있는 동안 = 그 자리")
    run.wait("tabNow().sid === 'c:4'", "말로 답해도", 4500)
    # 다음 후보 (끝난 세션) = 안 넘어감
    nx = {"id": "n:1", "kind": "next", "options": ["하나 더", "그만"]}
    start("c:1", [("c:1", "끝남", "done", {"req": nx, "text": "끝", "old": 1}), q(2)])
    ev(answer % ("true", "false"), "c:1")
    pg.wait_for_timeout(2200)
    run.need(ev(sid) == "c:1", "다음 후보 고르기 = 안 넘어감")


def n5(pg, fx, run, shot):
    """설정 「화면 모드」: 누르면 바로 바뀜 · PC 에 적음 · 잠금 · 충전 중 화면도 · 다시 열어도 그대로."""
    ks, ev = ky.Keys(pg), pg.evaluate
    light = "document.querySelector('#scr').classList.contains('light')"
    lock = "getComputedStyle(document.querySelector('#scr .lock')).backgroundColor"
    crowd(pg, fx, run, FIVE)
    run.need(ev("S.theme") == "light" and ev(light), "처음 = 밝은")
    L = ev("SETTINGS.map(d => d.key)")
    i = L.index("theme")
    run.need(L[i - 1:i + 2] == ["dimMin", "theme", "board"], "줄 자리 %r" % L)
    ms.go_tab(run, "set")
    ev("curS().sel = SETTINGS.findIndex(d => d.key === 'theme'); draw()")
    shot("n5_row_light")
    ks.press("C", wait=300)
    run.need(ev("S.theme") == "dark" and not ev(light) and ev("valText(SETTINGS.find(d => d.key === 'theme'))") == "어두운", "누르면 어두운")
    run.wait("PCS.theme === 'dark'", "PC 에 적음")
    shot("n5_row_dark")
    ev("stack[0].tab = 0; draw()")
    shot("n5_home_dark")
    ev("devStat.battery = 76; devStat.charging = LINK.chg = false; hvScreen()")
    run.need(ev(lock) == "rgb(0, 0, 0)", "잠금 화면 = 어두운 %s" % ev(lock))
    shot("n5_lock_dark")
    ev("devStat.charging = true; draw()")
    run.need(ev("BOARD.shown") and ev(lock) == "rgb(0, 0, 0)", "충전 중 화면 = 어두운")
    shot("n5_board_dark")
    ev("devStat.charging = false; input(); S.theme = 'light'; draw()")
    fx["GET /api/settings"] = {"theme": "dark"}
    ev("loadSettings()")
    run.wait("S.theme === 'dark'", "PC 에 적힌 값을 씀")
    run.need(not ev(light), "적힌 값대로 그림")
    ev("setSetting('theme', 'light')")
    fx["GET /api/settings"] = {"theme": "light"}


def n6(pg, fx, run, shot):
    ev = pg.evaluate
    crowd(pg, fx, run, FIVE)
    ev("navigator.vibrate = () => true; window.__f = window.fetch; 0")
    hap = "HAPLOG.slice(window.__n).map(h => h.name + ':' + h.why)"

    def go(what, js, want, answer=None):
        ev("""(a) => { toastT = null; OUTQ.list = []; window.__n = HAPLOG.length;
              window.fetch = (u, o) => o && o.method === 'POST' ? (a ? Promise.resolve(new Response(JSON.stringify(a[1]), { status: a[0], headers: { 'Content-Type': 'application/json' } })) : Promise.reject(new TypeError('x'))) : window.__f(u, o) }""", answer)
        ev(js)
        pg.wait_for_timeout(500)
        got = ev(hap)
        run.need([x for x in got if x != "tick:"] == want if want else "double:fail" not in got, "%s %r" % (what, got))

    bad = [400, {"ok": False, "error": "안 돼요"}]
    one = "doSend({ tell: true, sid: 'c:1', text: '가', msg: '보냄 · 가' }); 0"
    go("말 보내기 거절", one, ["double:fail"], bad)
    go("말 보내기 끊김", one, ["double:fail"])
    go("말 보내기 됨", one, None, [200, {"ok": True, "how": "sent"}])
    run.need(ev(hap) == ["tick:"], "됨 = 한 번 %r" % ev(hap))
    go("설정 저장", "setSetting('sound', false); 0", ["double:fail"], bad)
    go("끝나면 알림", "bellSet(find('c:1')); 0", ["double:fail"], bad)
    go("자주 쓰는 말", "phrEdit({ add: '가' }, '넣었어요'); 0", ["double:fail"], bad)
    go("통화 숨기기", "callHide('김철수', true); 0", ["double:fail"], bad)
    go("녹음한 말", "const c = { v: 'voice', phase: 'rec', target: 'c:1', buf: new Int16Array(8) }; stack.push(c); voiceSend(c); 0", ["double:fail"])
    ev("stack = [stack[0]]; draw()")
    go("답장", "const d = { v: 'dsend', id: 'd1' }; dSend(d, { id: 'd1' }); 0", ["double:fail"], bad)
    ev("window.fetch = window.__f; S.sound = true; window.__n = HAPLOG.length; edge()")
    run.need(ev(hap) == ["soft:"], "끝에 닿음 = 그대로 약하게 한 번")


LEDS = "[1, 2, 3].map(i => +document.getElementById('h' + i).classList.contains('on'))"


def n7(pg, fx, run, shot):
    ev = pg.evaluate
    why = "클로드 사용 한도를 다 썼어요 · 풀리면 「이어서 해 줘」 라고 보내 보세요"
    rows = [("c:1", "도면 정리", "stalled", {"note": why}), ("c:2", "견적표", "stalled", {"note": "멈춤"}), ("c:3", "렌더", "working", {"since": 300})]
    crowd(pg, fx, run, rows)
    run.need(ev(LEDS) == [1, 0, 0], "오류로 멈춤 = 켜짐 · 내가 멈춤 = 꺼짐 %r" % ev(LEDS))
    ev("devStat.battery = 76; devStat.charging = LINK.chg = false; hvScreen()")
    run.need(ev(CARDS) == [["멈춤", "도면 정리", why]], "잠금 카드 %r" % ev(CARDS))
    pg.wait_for_timeout(500)
    both(pg, shot, "n7_lock")
    ev("seen.add(qkey(find('c:1'))); draw()")
    run.need(ev(CARDS) == [] and ev(LEDS) == [1, 0, 0], "열어 봄 = 카드만 빠지고 불빛은 그대로 (물음과 같음)")
    # 다시 일하다 같은 까닭으로 또 멈춤 = 새로 알림
    s = fx["GET /api/state"]["sessions"]

    def to(tag, **kw):
        s[0].update(kw)
        w.bump(fx, tag)
        run.wait("data.v === %s" % json.dumps(fx["GET /api/state"]["v"]), tag, 9000)
    to("n7w", state="working", note="")
    run.need(ev(LEDS) == [0, 0, 0], "다시 일함 = 꺼짐")
    ev("window.__n = HAPLOG.length")
    to("n7s", state="stalled", note=why)
    run.need(ev(LEDS) == [1, 0, 0] and ev("HAPLOG.slice(window.__n).some(h => h.name === 'triple' && h.why === 'alert')"), "또 멈춤 = 다시 켜짐 · 진동")
    ev("sleeping || hvScreen(); draw()")
    run.need(ev(CARDS)[0][0] == "멈춤", "또 멈춤 = 카드도 다시")
    ev("wakeScreen(); autoOff = 0; acked.add(qkey(find('c:1'))); draw()")
    run.need(ev(LEDS) == [0, 0, 0], "「알림 끄기」 = 꺼짐")
    # 내가 멈추기를 누름 = 기기도 안 울림
    to("n7w2", state="working", note="")
    ev("window.__n = HAPLOG.length; hvScreen()")
    to("n7m", state="stalled", note="멈춤")
    run.need(ev(LEDS) == [0, 0, 0] and ev("sleeping") and ev("!HAPLOG.slice(window.__n).some(h => h.why === 'alert')") and ev(CARDS) == [], "내가 멈춤 = 불빛 · 진동 · 카드 없음")


def n8(pg, fx, run, shot):
    ev = pg.evaluate
    work = lambda n: ("c:%d" % n, "세션 %d" % n, "working", {"since": 60})                            # noqa: E731
    q = lambda n: ("c:%d" % n, "세션 %d" % n, "question", {"req": ask("q:%d" % n, "%d 번 물음" % n)})     # noqa: E731
    stop = ("c:6", "세션 6", "stalled", {"note": "클로드 로그인이 풀렸어요"})
    crowd(pg, fx, run, [work(1), work(2), work(3), work(4), work(5), stop])
    run.need(ev(LEDS) == [0, 0, 1], "뒤 세션이 멈춤 = 끝 불빛 %r" % ev(LEDS))
    pg.wait_for_timeout(500)
    shot("n8_last_led")
    crowd(pg, fx, run, [work(1), work(2), work(3), work(4), ("c:5", "세션 5", "done", {"text": "새 답"})])
    run.need(ev(LEDS) == [0, 0, 0], "뒤 세션의 새 답 · 일하는 중 = 안 켬 %r" % ev(LEDS))
    crowd(pg, fx, run, [work(1), q(2), work(3), q(4), q(5), q(6)])
    run.need(ev("TABS.filter(t => t.sid).slice(0, 4).every(t => find(t.sid).state === 'question')") and ev(LEDS) == [1, 1, 1], "물음은 앞으로 옴 = 셋 다 %r" % ev(LEDS))


def n9(pg, fx, run, shot):
    """멈춤 불빛 = 기기가 안 때부터 10 분. 잠금 · 충전 중 화면의 카드는 그대로 · 다시 일하다 또 멈추면 새로 10 분 · 끝 불빛도."""
    ev = pg.evaluate
    why = "클로드 로그인이 풀렸어요"
    skip = "(m) => { const t = window.__now || (window.__now = Date.now); window.__add = (window.__add || 0) + m * 60000; Date.now = () => t.call(Date) + window.__add; leds() }"
    card = "lockCards(%s).filter(c => c[0] === '멈춤').map(c => c[1].id)"
    work = lambda n: ("c:%d" % n, "세션 %d" % n, "working", {"since": 60})                            # noqa: E731
    for name, rows, on in (("앞 불빛", [("c:9", "도면", "stalled", {"note": why}), work(2)], [1, 0, 0]),
                           ("끝 불빛", [work(1), work(2), work(3), work(4), ("c:9", "도면", "stalled", {"note": why})], [0, 0, 1])):
        crowd(pg, fx, run, rows)
        s = next(x for x in fx["GET /api/state"]["sessions"] if x["id"] == "c:9")

        def to(tag, **kw):
            s.update(kw)
            w.bump(fx, tag)
            run.wait("data.v === %s" % json.dumps(fx["GET /api/state"]["v"]), tag, 9000)
        run.need(ev(LEDS) == on, "%s: 멈춤 = 켜짐 %r" % (name, ev(LEDS)))
        ev("seen.add(qkey(find('c:9'))); draw()")
        ev(skip, 9.5)
        to("n9a", title="도면 2")                            # 그 사이 새 상태가 와도 시각은 그대로
        run.need(ev(LEDS) == on, "%s: 열어 봄 · 9 분 30 초 = 그대로 켜짐" % name)
        ev("seen.clear()")
        ev(skip, 0.5)
        run.need(ev(LEDS) == [0, 0, 0], "%s: 10 분 = 꺼짐 %r" % (name, ev(LEDS)))
        run.need(ev(card % "") == ["c:9"] and ev(card % "true") == ["c:9"], "%s: 카드는 그대로 (잠금 %r · 충전 %r)" % (name, ev(card % ""), ev(card % "true")))
        to("n9b", state="working", note="", since=5)
        to("n9c", state="stalled", note=why, since=None)
        run.need(ev(LEDS) == on, "%s: 또 멈춤 = 새로 켜짐" % name)
        ev(skip, 9.5)
        run.need(ev(LEDS) == on, "%s: 새로 10 분" % name)
        ev(skip, 1)
        run.need(ev(LEDS) == [0, 0, 0], "%s: 또 10 분 = 꺼짐" % name)
    crowd(pg, fx, run, [("c:1", "견적", "question", {"req": ask("q:1", "물음")}), work(2)])
    ev(skip, 30)
    run.need(ev(LEDS) == [1, 0, 0], "물음 불빛 = 안 꺼짐")


def n10(pg, fx, run, shot):
    """못 보낸 말이 남은 채 새로 엶 → 저절로 다시 보냄. 아직 화면을 안 눌렀으면 진동을 안 부름 (브라우저가 막고 오류를 남김), 누른 뒤엔 부름."""
    ev = pg.evaluate
    pg.add_init_script("""Object.defineProperty(navigator, 'userActivation', { configurable: true, get: () => ({ hasBeenActive: !!window.__tap, isActive: false }) });
      Object.defineProperty(navigator, 'vibrate', { configurable: true, writable: true, value: v => { (window.__vib = window.__vib || []).push(v); return true } })""")
    crowd(pg, fx, run, FIVE)
    ev("localStorage.setItem('hermesOutq', JSON.stringify([{ cid: 'n10cid', path: '/api/tell', sid: 'c:1', label: '가', body: { sid: 'c:1', text: '가', cid: 'n10cid' } }]))")
    pg.goto(run.base + "/device")
    run.wait("HAPLOG.length && !OUTQ.list.length", "쌓인 말을 보냄", 9000)
    run.need(ev("!window.__vib"), "안 눌렀음 = 진동 안 부름 %r" % ev("window.__vib || 0"))
    ev("window.__tap = true; hap('tick')")
    run.need(ev("(window.__vib || []).length") == 1, "누른 뒤 = 진동")



def n11(pg, fx, run, shot):
    """세션마다 색 (1.6.28): 앞 불빛 셋 = 그 세션의 색 · 끝 불빛이 뒤 세션을 대신하면 그 세션의 색 · 색 없음 · 모르는 키 = 주황 · L1 = 주황."""
    ev = pg.evaluate
    rgb = {"orange": ORANGE, "blue": "rgb(47, 111, 237)", "green": "rgb(46, 158, 91)", "purple": "rgb(139, 92, 246)", "pink": "rgb(230, 73, 128)", "yellow": "rgb(242, 183, 5)"}
    lit = """[1, 2, 3].map(i => { const h = document.getElementById('h' + i), s = getComputedStyle(h);
      return h.classList.contains('on') ? [s.backgroundColor, s.boxShadow.includes(s.backgroundColor), s.animationName] : null })"""
    on = lambda c: [rgb[c], True, "none"]                                                            # noqa: E731
    dot = """(q) => [...document.querySelectorAll('#scr ' + q + ' .sesd')].map(e => { const s = getComputedStyle(e); return [s.backgroundColor, e.offsetWidth, e.offsetHeight, s.animationName] })"""
    why = "클로드 로그인이 풀렸어요"
    work = lambda n, c: ("c:%d" % n, "세션 %d" % n, "working", {"since": 60, "color": c})                # noqa: E731
    q = lambda n, t, c: ("c:%d" % n, t, "question", {"req": ask("q:%d" % n, "표는 어디에 둘까요?"), "color": c})   # noqa: E731
    crowd(pg, fx, run, [q(1, "견적 비교", "blue"), ("c:2", "위키 정리", "done", {"text": "표를 고쳤어요.", "color": "green"}), ("c:3", "배포 준비", "stalled", {"note": why, "color": "pink"})])
    pg.wait_for_timeout(600)
    run.need(ev(lit) == [on("blue"), on("green"), on("pink")], "물음 · 새 답 · 멈춤 = 세션 색 %r" % ev(lit))
    run.need(ev(dot, ".muhd") == [[rgb["blue"], 12, 12, "none"]], "세션 칸 점 %r" % ev(dot, ".muhd"))
    both(pg, shot, "n11_led")
    ev("devStat.battery = 76; devStat.charging = LINK.chg = false; seen.clear(); hvScreen()")
    run.need(ev(dot, ".lock .lc") == [[rgb[c], 10, 10, "none"] for c in ("blue", "green", "pink")], "잠금 카드 점 %r" % ev(dot, ".lock .lc"))
    both(pg, shot, "n11_lock")
    for c, t in (("purple", "보라"), ("yellow", "노랑"), (None, "색 없음"), ("red", "모르는 키"), ("constructor", "이상한 키")):
        crowd(pg, fx, run, [work(1, "blue"), work(2, "green"), work(3, "pink"), work(4, "orange"), ("c:5", "세션 5", "stalled", {"note": why, "color": c})])
        pg.wait_for_timeout(600)
        run.need(ev(lit) == [None, None, on(c if c in rgb else "orange")], "끝 불빛 = 뒤 세션의 색 (%s) %r" % (t, ev(lit)))
        if c == "purple":
            shot("n11_last")
    s = fx["GET /api/state"]["sessions"]                      # 셋째 세션도 물으면 제 색이 먼저
    s[2].update(state="stalled", note=why)
    w.bump(fx, "n11a")
    run.wait("data.v === %s" % json.dumps(fx["GET /api/state"]["v"]), "n11a", 9000)
    pg.wait_for_timeout(600)
    run.need(ev(lit) == [None, None, on("pink")], "셋째 제 색이 먼저 %r" % ev(lit))
    s[2].update(color="blue")                                 # 폰 앱에서 바꿈 → 바로
    w.bump(fx, "n11b")
    run.wait("data.v === %s" % json.dumps(fx["GET /api/state"]["v"]), "n11b", 9000)
    pg.wait_for_timeout(600)
    run.need(ev(lit) == [None, None, on("blue")], "바꾼 색이 바로 %r" % ev(lit))
    crowd(pg, fx, run, [q(1, "견적 비교", "yellow"), ("c:2", "위키 정리", "done", {"text": "", "ask": "", "old": 1, "color": "green"}), work(3, "purple"), ("c:4", "배포 준비", "stalled", {"note": why, "color": "pink"})])
    ev("BOARD.manual = true; draw()")
    run.need([x[0] for x in ev(dot, ".lock.all .lc")] == [rgb["yellow"], rgb["pink"], rgb["purple"]], "충전 중 카드 점 %r" % ev(dot, ".lock.all .lc"))
    pg.wait_for_timeout(600)
    both(pg, shot, "n11_board")
    fx["GET /api/session"]["c:2"]["feed"] = []
    ev("BOARD.manual = false; stack[0].tab = 1; feeds['c:2'] = { feed: [], more: false }; draw()")
    run.need(ev("document.querySelector('#scr .mu').classList.contains('hvempty')") and ev(dot, ".muhd")[0][:3] == [rgb["green"], 20, 20], "빈 세션 칸 점 %r" % ev(dot, ".muhd"))
    both(pg, shot, "n11_empty")
    ev("stack[0].tab = 0; land = true; layout(); draw()")
    pg.wait_for_timeout(1500)
    run.need(ev(dot, ".muhd")[0][:3] == [rgb["yellow"], 12, 12], "가로 세션 칸 점")
    shot("n11_land")
    ev("land = false; layout(); draw()")


ALL = {f.__name__: f for f in (s1, s2, s3, s4, s5, k1, k2, k3, k4, k5, k6, k7, k8, k9, k10, k11, k15, k16, k17, n1, n2, n3, n4, n5, n6, n7, n8, n9, n10, n11)}


def main(argv=None):
    tw.ALL = ALL                                            # 고르기 (--only) · 멈춤 잡기는 12 가지 검사와 같은 것
    return tw.main(argv)


if __name__ == "__main__":
    sys.exit(main())
