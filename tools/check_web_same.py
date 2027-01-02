"""가상 기기 「실물과 같이 맞춘 것」 (01/02) 누르기 검사 (개발용, 윈도우 파이썬 + Playwright, 창 없이 headless).
가짜 뇌 = tools/check_web_device.py 것. 실물 펌웨어와 같은 글 · 같은 시간 · 같은 조작인지 봄.

  py tools/check_web_same.py --out <캡처 폴더> [--sizes phone390,pc] [--only s1,s4]

보는 것: s1 갤러리 = 「열기」 를 눌러야 사진 · s2 뒤로 키 길게 0.5 초 · s3 잠금 60 초 뒤 꺼짐 · s4 불빛 (주황 하나) · s5 처음 키 안내 없음 ·
k1 설정 값 좌우 · k2 키 이름 · k3 화면 키 오래 · k4 한글 숫자 · k5 긴 이름 두 줄 · k6 말하는 중 화면 키 · k7 받은 말에 L1 · k8 끊긴 때 사진 L1 ·
k9 「새 녹음」 먼저 · k10 카메라 3 분 · k11 물음이 열린 세션 · k15 게임 켜는 중 · k16 뷰어 2 배 · k17 알림 끔.
"""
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


ALL = {f.__name__: f for f in (s1, s2, s3, s4, s5, k1, k2, k3, k4, k5, k6, k7, k8, k9, k10, k11, k15, k16, k17)}


def main(argv=None):
    tw.ALL = ALL                                            # 고르기 (--only) · 멈춤 잡기는 12 가지 검사와 같은 것
    return tw.main(argv)


if __name__ == "__main__":
    sys.exit(main())
