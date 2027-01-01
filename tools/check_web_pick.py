"""가상 기기 1.6.15 누르기 검사 (개발용, 윈도우 파이썬 + Playwright, 창 없이 headless). 가짜 뇌 = tools/check_web_device.py 것.

  py tools/check_web_pick.py --out <캡처 폴더> [--sizes phone390,pc]

보는 것: 1 처음 한 번 키 안내 (L1 = 말하기 · 아무 키 = 닫기 · 다시 열면 안 나옴 · L1 누르면 닫히고 바로 녹음) ·
2 옆 칸에서 질문 둘에 답함 → 「고른 답」 확인 → 고치기 → 보내기 = POST /api/answer 한 번 · 확인 전엔 안 보냄 ·
3 사진 보낼 세션 = 5 개 + 「더 보기」 → 전부 · 4 객관식으로 고른 답 = 내 말풍선 (기기 · 옆 칸) · 5 화면 글에 「뇌」 없음 ·
6 「▸ 다음」 후보 4 개 (20 자) = 기기 (세로 · 가로) 네 줄 · 옆 칸 칩 넷이 안 잘리고 다 보임. CSP 위반 · 페이지 오류 0.
"""
import argparse
import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_web as cw  # noqa: E402
import check_web_device as cd  # noqa: E402
import check_web_keys as ck  # noqa: E402
import check_web_walkie as wk  # noqa: E402

SIZES = {"phone390": (390, 844), "pc": (1280, 900), "small": (344, 882)}
CARD = "document.querySelector('[data-slot=prompt-card][data-kind=ask]')"
GUIDE = "cur().v === 'help' && !!cur().first"
MORE = "claude:more%d"


class Keys(ck.Keys):
    """대화 칸이 있는 폰 화면은 기기가 아래로 밀려 있을 수 있음 → 보이게 한 뒤 누름"""
    def down(self, k):
        self.pg.locator("#pad").scroll_into_view_if_needed()
        super().down(k)


def photos(run):
    return [r for r in run.log if r["path"] == "/api/photo"]


def check_guide(pg, run, shot):
    """context 는 INIT 의 keysSeen 없이 열림 = 처음 온 브라우저"""
    ev, ks = pg.evaluate, Keys(pg)
    run.wait(GUIDE, "1 처음 = 키 안내")
    t = pg.locator("#scr .help").inner_text()
    run.need(all(x in t for x in ("L1", "누른 채 말하기", "위아래", "좌우", "뒤로")), "1 안내 글 %r" % t)
    run.need(ev("(() => { const h = document.querySelector('#scr .help'), v = h.closest('.view') || h.parentNode; return h.scrollHeight <= v.clientHeight + 1 })()"), "1 안내가 한 화면에 다 들어감")
    shot("p1_guide")
    ks.press("C", wait=300)
    run.need(not ev(GUIDE) and ev("stack.length") == 1, "1 가운데 = 닫기")
    pg.reload()
    run.wait("TABS.some(t => t.k === 'muse')", "1 다시 열기")
    pg.wait_for_timeout(700)
    run.need(not ev(GUIDE), "1 두 번째엔 안 나옴")
    for k in ("U", "D", "L", "R", "kVoice"):
        ev("stack = [stack[0], { v: 'help', first: true }]; draw()")
        tab = ev("stack[0].tab || 0")
        ks.press(k, wait=250)
        run.need(ev("stack.length") == 1 and ev("stack[0].tab || 0") == tab, "1 안내에서 %s = 닫기만" % k)
    ev("stack = [stack[0], { v: 'help', first: true }]; draw()")
    pg.locator("#scr .help").click()
    pg.wait_for_timeout(200)
    run.need(ev("stack.length") == 1, "1 화면을 눌러도 닫힘")
    ev("stack = [stack[0], { v: 'help', first: true }]; draw()")
    ks.down("l1a")
    pg.wait_for_timeout(700)
    run.need(ev("cur().v") == "voice", "1 안내에서 L1 = 닫히고 바로 녹음 %r" % ev("cur().v"))
    ev("voiceCancel = true")
    ks.up(400)
    ev("recStop && rec && recStop(); stack = [stack[0]]; draw()")


def check_review(pg, fx, run, shot):
    ev = pg.evaluate
    q = fx["ask"]["req"]
    q0, q1 = q["questions"]
    pg.locator(cd.TAB % wk.B).click()
    wk.ask_on(fx, wk.B, q)
    run.wait("%s && %s.innerText.includes(%s)" % (CARD, CARD, json.dumps(q0["q"])), "2 옆 칸 첫 질문")
    opt = lambda i: pg.locator("[data-slot=prompt-card] button[data-option='%d']" % i).first   # noqa: E731
    opt(0).click()
    run.wait("%s.innerText.includes(%s)" % (CARD, json.dumps(q1["q"])), "2 둘째 질문")
    opt(0).click()
    pg.wait_for_timeout(200)
    opt(len(q1["options"])).dblclick()                 # 「다 골랐어」 를 두 번 눌러도 확인 화면에서 멈춤
    run.wait("%s && %s.dataset.review === '1'" % (CARD, CARD), "2 옆 칸 = 고른 답 확인")
    pg.wait_for_timeout(700)
    t = pg.locator("[data-slot=prompt-card]").inner_text()
    run.need("1안" in t and "평면" in t and "보내기" in t, "2 고른 답이 다 보임 %r" % t)
    run.need(not run.posts("/api/answer") and not ev(cd.SNAP)["pending"], "2 확인 전에 보냄")
    run.need(ev("!!document.querySelector('#scr .hvcard.rv')"), "2 기기 화면도 같은 확인 화면")
    shot("p2_review", True)
    opt(0).click()                                      # 첫 줄 = 고치기
    run.wait("%s.innerText.includes(%s)" % (CARD, json.dumps(q0["q"])), "2 줄 누르기 = 그 질문으로")
    opt(1).click()
    run.wait("%s && %s.dataset.review === '1' && %s.innerText.includes('2안')" % (CARD, CARD, CARD), "2 고친 답")
    pg.wait_for_timeout(700)
    opt(2).click()                                      # 보내기
    pg.wait_for_timeout(cd.UNDO_S * 1000 + 300)
    ans = run.posts("/api/answer")
    b = wk.body(ans[0]) if ans else {}
    run.need(len(ans) == 1 and b.get("answers") == {q0["q"]: "2안", q1["q"]: "평면"}, "2 POST /api/answer %r" % b)
    # 질문 하나 = 전처럼 바로 (확인 화면 없음)
    wk.ask_on(fx, wk.B, wk.ASK1)
    run.wait("%s && %s.innerText.includes(%s)" % (CARD, CARD, json.dumps(wk.ASK1["questions"][0]["q"])), "2 질문 하나")
    opt(1).click()
    pg.wait_for_timeout(cd.UNDO_S * 1000 + 300)
    ans = run.posts("/api/answer")
    run.need(len(ans) == 2 and wk.body(ans[1]).get("answers") == {wk.ASK1["questions"][0]["q"]: "부록"}, "2 질문 하나 = 바로 보냄")
    s = wk.sess(fx, wk.B)
    s.update(state="done")
    s.pop("req", None)
    wk.bump(fx, "b-done")


def check_photo(pg, fx, run, shot):
    ev, ks = pg.evaluate, Keys(pg)
    a = wk.sess(fx, wk.A)
    fx["GET /api/state"]["sessions"] += [dict({k: v for k, v in a.items() if k not in ("req", "outbox")}, id=MORE % i, title="옛 일 %d" % i, state="done") for i in range(1, 8)]
    wk.bump(fx, "more")
    run.wait("all().length >= 9", "3 세션 아홉")
    ev("""async () => { await galOpen(); const cv = document.createElement('canvas'); cv.width = 320; cv.height = 240;
        cv.getContext('2d').fillRect(0, 0, 320, 240); await galAdd(cv); stack = [stack[0], { v: 'photo', id: GAL.list[0].id, sel: 0, menu: true }]; draw() }""")
    n = ev("all().filter(x => !(x.req && x.req.kind === 'perm')).length")
    rows = "[...document.querySelectorAll('#scr .camops .op')].map(o => o.innerText.replace(/\\n/g, ' '))"
    ks.press("C", wait=300)
    run.wait("cur().v === 'gsend'", "3 세션 고르기")
    L = ev(rows)
    run.need(len(L) == 6 and "더 보기" in L[5], "3 다섯 + 더 보기 %r" % L)
    for _ in range(5):
        ks.press("D")
    shot("p3_more")
    ks.press("C", wait=300)
    L = ev(rows)
    run.need(len(L) == n and not any("더 보기" in x for x in L), "3 전부 보임 (%d / %d)" % (len(L), n))
    run.need(ev("cur().v === 'gsend' && cur().sel") == 5, "3 고른 줄 = 여섯째 (새로 나온 첫 줄)")
    run.need(not photos(run), "3 더 보기인데 사진을 보냄")
    for _ in range(20):
        if ev("cur().sel") == n - 1:
            break
        ks.press("D", wait=60)
    shot("p3_all")
    run.need(ev("""(() => { const o = document.querySelector('#scr .camops .op.sel').getBoundingClientRect(), v = document.querySelector('#scr .camops').getBoundingClientRect();
        return o.top >= v.top - 1 && o.bottom <= v.bottom + 1 })()"""), "3 마지막 줄이 화면 안")
    want = ev("sessItems(cur())[cur().sel].sid")
    # 고르는 사이 세션 차례가 바뀌어도 고른 세션으로
    wk.sess(fx, MORE % 1)["state"] = "working"
    wk.bump(fx, "order")
    pg.wait_for_timeout(1300)
    ks.press("C", 850, wait=600)                         # 1.6.20 0.7 초 길게
    ph = photos(run)
    run.need(len(ph) == 1 and ph[0]["query"].get("sid") == [want], "3 고른 세션으로 보냄 %r · %r" % (want, [r["query"] for r in ph]))
    ev("stack = [stack[0]]; draw()")
    fx["GET /api/state"]["sessions"] = [s for s in fx["GET /api/state"]["sessions"] if ":more" not in s["id"]]
    wk.bump(fx, "less")


def check_picked(pg, fx, run, shot):
    f = fx["GET /api/session"][wk.A]["feed"]
    fx["GET /api/session"][wk.A]["feed"] = [{"me": "↳ 고른 답 · 한국어판, 러시아어판 · A3", "items": [{"t": "그렇게 만들게요.", "final": True}]},
                                            {"me": "↳ 자동 알림 · 검토 끝남", "items": [{"t": "확인했어요.", "final": True}]}] + f
    pg.goto(run.base + "/device?chat=1")
    run.wait("TABS.some(t => t.k === 'muse')", "4 다시 열기")
    pg.locator(cd.TAB % wk.A).click()
    run.wait("[...document.querySelectorAll('#scr .mufeed .me')].some(e => e.innerText.includes('한국어판'))", "4 기기 대화")
    got = pg.evaluate("[...document.querySelectorAll('#scr .mufeed .me')].map(e => [e.className, e.innerText])")
    mine = [x for x in got if "한국어판" in x[1]]
    run.need(len(mine) == 1 and "sys" not in mine[0][0].split() and "↳" not in mine[0][1], "4 기기 = 내 말풍선 %r" % mine)
    auto = [x for x in got if "자동 알림" in x[1]]
    run.need(len(auto) == 1 and "sys" in auto[0][0].split(), "4 자동 알림은 그대로 회색 한 줄 %r" % auto)
    me = pg.locator("[data-slot=message-list] [data-role=me]").filter(has_text="한국어판")
    run.wait("[...document.querySelectorAll('[data-slot=message-list] [data-role=me]')].some(e => e.innerText.includes('한국어판'))", "4 옆 칸 = 내 말풍선")
    run.need(me.count() == 1 and "↳" not in me.inner_text() and "고른 답" in me.inner_text(), "4 옆 칸 글 %r" % (me.inner_text() if me.count() else ""))
    run.need(pg.locator("[data-slot=message-list] [data-role=machine]").filter(has_text="자동 알림").count() == 1, "4 옆 칸 자동 알림은 그대로")
    shot("p4_picked", True)


NEXT4 = ["폰에서 새 세션 화면 먼저 써 보기", "알림 소리 두 가지 나란히 들어 보기", "첫 화면을 대화 목록으로 바꿔 보기", "이번 주에 남은 일 세 가지만 보기"]


def check_next4(pg, fx, run, shot):
    pg.locator(cd.TAB % wk.A).click()
    wk.ask_on(fx, wk.A, {"id": "n4", "kind": "next", "options": NEXT4}, state="done")
    rows = """(() => { const V = document.querySelector('#scr').getBoundingClientRect(); return [...document.querySelectorAll('#scr .hvopts.nx .hvopt')].map(e => { const r = e.getBoundingClientRect();
        return r.top >= V.top - 1 && r.bottom <= V.bottom + 1 && r.left >= V.left - 1 && r.right <= V.right + 1 && ![e, ...e.querySelectorAll('*')].some(x => x.scrollWidth > x.clientWidth + 1) }) })()"""
    for land in (False, True):
        pg.evaluate("v => { land = v; layout(); draw() }", land)
        pg.wait_for_timeout(1400)
        run.wait("document.querySelectorAll('#scr .hvopts.nx .hvopt').length === 4", "6 기기 후보 네 줄 (가로 %s)" % land)
        ks = Keys(pg)
        for _ in range(6):
            ks.press("D", wait=150)
        run.need(pg.evaluate(rows) == [True] * 4, "6 기기 후보 네 줄이 다 보임 (가로 %s) %r" % (land, pg.evaluate(rows)))
    pg.evaluate("land = false; layout(); draw()")
    pg.wait_for_timeout(1400)
    got = pg.evaluate("""(() => { const c = document.querySelector('[data-slot=bottom-slot]').getBoundingClientRect();
        return [...document.querySelectorAll('[data-slot=prompt-card][data-kind=next] [data-slot=suggestion]')].map(e => { const r = e.getBoundingClientRect(); return [e.innerText, r.left >= c.left - 1 && r.right <= c.right + 1 && r.top >= c.top && r.bottom <= c.bottom] }) })()""")
    run.need(got == [[x, True] for x in NEXT4], "6 옆 칸 칩 넷이 칸 안에 다 보임 %r" % got)
    shot("p6_next4", True)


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
                srv.log.clear()
                w, h = SIZES[size]
                ctx = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=2, has_touch=size != "pc", is_mobile=size != "pc")
                ctx.grant_permissions(["camera", "microphone"], origin=base)
                ctx.add_init_script(cw.INIT.replace(cw.SEEN, ""))
                pg = ctx.new_page()
                pg.set_default_timeout(6000)
                errs, run = [], cd.Run(pg, size)
                run.base, run.log = base, srv.log
                pg.on("console", lambda m, e=errs: e.append("console %s: %s" % (m.type, m.text))
                      if m.type in ("error", "warning") and not m.text.startswith(cd.KNOWN_WARN) and not cd.known_fail(m) else None)
                pg.on("pageerror", lambda x, e=errs: e.append("pageerror: %s" % x))

                def shot(tag, page=False, pg=pg, size=size):
                    f = str(out / ("%s_%s.png" % (size, tag)))
                    pg.screenshot(path=f) if page else pg.locator("#scrwrap").screenshot(path=f)
                pg.goto(base + "/device?chat=1")
                run.wait("TABS.some(t => t.k === 'muse')", "세션 칸")
                for f in (lambda: check_guide(pg, run, shot), lambda: check_review(pg, fx, run, shot),
                          lambda: check_photo(pg, fx, run, shot), lambda: check_picked(pg, fx, run, shot), lambda: check_next4(pg, fx, run, shot)):
                    try:
                        f()
                    except Exception as e:
                        run.bad.append("멈춤: %s" % str(e).splitlines()[0][:200])
                        pg.mouse.up()
                    run.need("뇌" not in pg.evaluate("document.body.innerText"), "5 화면에 「뇌」")
                    pg.evaluate("stack = [stack[0]]; draw()")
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
