"""통화 상대 숨기기 누르기 검사 (1.6.26): 진짜 웹 서버 (빈 자료 폴더, 포트 47660~47669, 다 막혔으면 빈 번호) + 창 없는 크롬.

python tools/check_web_callhide.py --out 폴더 [--sizes phone390,pc]
가상 기기: 통화 카드 맨 끝 줄 → 두 번 눌러 숨김 → 첫 화면 · 설정 「숨긴 통화 상대」 → 두 번 눌러 다시 보이기 · 안 됐을 때 되돌림.
웹앱 녹음 목록: 맨 아래 「숨긴 통화 N」 접힘 → 펼침 → 다시 보이기. 하나라도 틀리면 끝 코드 1.
"""
import argparse
import datetime
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_web as cw  # noqa: E402
import check_web_meet as cm  # noqa: E402

KIM, LONG = "김철수", "이영희 설비 협력업체 현장 담당 부장님 (새 번호)"
SIZES = {"phone390": (390, 844), "small": (360, 640), "pc": (1280, 900)}
ROWS = "[...document.querySelectorAll('#scr .choices .op')].map(o => o.textContent)"
LST = "[...document.querySelectorAll('#scr .ops .op')].map(o => o.textContent)"
HIDE, SURE = "이 사람 통화 숨기기", "한 번 더 누르면 「김철수」 통화 숨김"


def server(tmp):
    for port in (*range(47660, 47670), 0):               # 0 = 빈 번호 (check_web_device.py 와 같은 까닭)
        s = cm.Server.__new__(cm.Server)
        s.tmp, s.port = tmp, port
        try:
            s.up()
            return s
        except OSError:
            continue
    raise SystemExit("47660~47669 포트가 다 쓰는 중")


def card(s, n, kind, who="", status="ready"):
    at = datetime.datetime.now().replace(microsecond=0) - datetime.timedelta(minutes=60 - n)
    mid = at.strftime("%y%m%d_%H%M%S")
    d = s.apps.dir("recordings")
    d.mkdir(parents=True, exist_ok=True)
    f = "%s_%s.m4a" % ("통화 녹음" if kind == "통화" else "폰 녹음", mid)
    (d / f).write_bytes(b"m" * 4000)
    s.apps._save({"id": mid, "kind": kind, "who": who, "at": at.isoformat(), "dur": 65 + n, "status": status, "step": "", "file": f,
                  "title": who or "현장 회의", "err": "소리 파일이 없어요" if status == "failed" else "", "added": at.isoformat()})
    return mid


def check(c, p, s, shot):
    ev, need = p.evaluate, c.need
    s.apps.brain.full = {}
    k1, k2 = card(s, 1, "통화", KIM), card(s, 2, "통화", KIM)
    m, lo, no = card(s, 3, "폰 녹음"), card(s, 4, "통화", LONG), card(s, 5, "통화")
    bad = card(s, 6, "통화", KIM, "failed")
    names = lambda: s.apps.cfg.get("hidden_calls")       # noqa: E731
    recs = "data.recs.map(r => r.id)"

    def key(*ks):
        for k in ks:
            p.keyboard.press(k)
            p.wait_for_timeout(160)

    def opened(mid):
        ev("(id) => { stack = [stack[0]]; stack[0].tab = TABS.findIndex(t => t.k === 'rec'); openRec(id); draw() }", mid)
        p.wait_for_timeout(300)

    def last():
        """맨 끝 줄까지."""
        n = ev(ROWS + ".length")
        for _ in range(20):
            if ev("cur().zone === 'opts' && cur().opt === %d" % (n - 1)):
                break
            key("ArrowDown")

    p.goto(c.base + "/device")
    p.wait_for_timeout(500)
    ev("document.getElementById('start').click(); localStorage.setItem('helpSeen', '1'); stack.length = 1")
    c.wait("data && data.recs.length === 6")
    ev("window.__beeps = 0; window.__b0 = beep; beep = (t, ...a) => { if (String(t) === '523,784') window.__beeps++; return __b0(t, ...a) }; 0")
    # 줄이 있는 카드 · 없는 카드
    for mid, want in ((m, False), (no, False), (k1, True), (bad, True)):
        opened(mid)
        r = ev(ROWS)
        need((r[-1] == HIDE) == want and HIDE not in r[:-1], "%s 카드 줄 %r" % (mid[-6:], r))
    opened(k2)
    r = ev(ROWS)
    need(r == ["세션에 넘기기", "☐ 같이 넘기기에 넣기", "그냥 둬", HIDE], "줄 차례 %r" % r)
    ev("RPICK.add(%s); 0" % json.dumps(k2))
    last()
    shot("1_card")
    key("Enter")
    need(ev(ROWS)[-1] == SURE and not names() and ev("cur().v") == "rec", "한 번 = 묻기만 %r" % ev(ROWS)[-1])
    shot("2_sure")
    key("ArrowUp", "ArrowDown")
    need(ev(ROWS)[-1] == HIDE, "움직이면 풀림")
    key("Enter", "Enter")
    need(ev("stack.length === 1 && toastT") == "그 사람 통화는 안 보여요", "두 번 = 첫 화면 · 알림 %r" % ev("toastT"))
    shot("3_hidden")
    c.wait("JSON.stringify(data.hidden_calls) === '[\"김철수\"]' && data === prev")
    need(names() == [KIM] and ev(recs) == [no, lo, m], "그 사람 카드만 다 빠짐")
    need(ev("RPICK.size") == 0, "같이 넘기기에 고른 것도 빠짐")
    # 설정 줄 → 목록
    ev("stack = [stack[0]]; stack[0].tab = TABS.findIndex(t => t.k === 'set'); SETC.sel = SETTINGS.findIndex(d => d.key === '_calls'); draw()")
    need(ev("SETTINGS.map(d => d.label).slice(6, 9)") == ["채널 진동", "숨긴 통화 상대", "화면 어둡게"], "설정 줄 자리")
    p.wait_for_timeout(1700)
    shot("4_setting")
    s.apps.callhide({"name": LONG, "on": True})
    c.wait("data.hidden_calls.length === 2")
    key("Enter")
    need(ev(LST) == [KIM + "다시 보이기", LONG + "다시 보이기"], "목록 %r" % ev(LST))
    shot("5_list")
    need(ev("[...document.querySelectorAll('#scr .ops .op')].every(o => o.scrollWidth <= o.clientWidth + 1)"), "긴 이름도 줄 안에")
    key("Enter")
    need(ev(LST)[0] == KIM + "한 번 더 = 다시 보이기" and names() == [KIM, LONG], "한 번 = 묻기만")
    shot("6_sure")
    p.locator("#scr .ops .op").nth(1).click()
    need(ev(LST) == [KIM + "다시 보이기", LONG + "한 번 더 = 다시 보이기"] and len(names()) == 2, "다른 사람을 손가락으로 = 그 사람부터 다시 물음")
    key("ArrowUp")
    need(ev(LST)[1] == LONG + "다시 보이기", "움직이면 풀림")
    key("Enter", "Enter")
    need(ev("toastT") == "「김철수」 통화 다시 보여요" and ev(LST) == [LONG + "다시 보이기"], "먼저 지움 · 알림 %r" % ev("toastT"))
    shot("7_shown")
    c.wait("data === prev && data.recs.length === 5")
    need(names() == [LONG] and ev("cur().k") == "calls", "PC 에도 · 목록 화면 그대로")
    key("Enter", "Enter")
    p.wait_for_timeout(1800)
    need(ev(LST) == [] and names() == [], "다 풀면 빈 목록")
    shot("8_empty")
    key("Enter", "ArrowDown")
    key("Backspace")
    need(ev("stack.length") == 1, "뒤로 = 설정")
    need(ev("window.__beeps") == 0, "숨기기 · 다시 보이기로 새 녹음 소리가 안 남")
    # PC 가 못 바꿈 = 까닭 · 되돌아옴
    c.wait("data === prev && data.recs.length === 6")
    p.route("**/api/callhide", lambda r: r.fulfill(status=409, content_type="application/json",
                                                   body=json.dumps({"ok": False, "how": "", "error": "숨긴 사람은 64명까지예요"}, ensure_ascii=False)))
    opened(k1)
    last()
    key("Enter", "Enter")
    c.wait("toastT === '숨긴 사람은 64명까지예요'")
    c.wait("data === prev && data.recs.length === 6 && !data.hidden_calls.length")
    need(names() == [], "못 바꿈 = 까닭 · 카드가 돌아옴")
    p.unroute("**/api/callhide")
    # 보고 있던 카드를 다른 곳에서 숨김
    opened(k1)
    s.apps.callhide({"name": KIM, "on": True})
    c.wait("data.hidden_calls.length === 1")
    need("녹음 카드가 치워짐" in ev("document.getElementById('scr').textContent"), "보던 카드 = 치워짐")
    # 웹앱 녹음 목록
    p.goto(c.base + "/#recs")
    b = p.locator("button:has-text('숨긴 통화 3')")
    b.wait_for()
    rows = p.locator("button[aria-expanded]:has-text(':')")
    need(b.get_attribute("aria-expanded") == "false" and rows.count() == 3 and p.locator("text=" + KIM).count() == 0, "접혀 있음")
    b.scroll_into_view_if_needed()
    p.wait_for_timeout(400)
    page = lambda tag: p.screenshot(path=str(c.out / ("%s_%s.png" % (c.name, tag))))     # noqa: E731
    page("9_web_closed")
    b.click()
    p.wait_for_timeout(400)
    need(rows.count() == 6, "펼치면 셋 다 보임 %d" % rows.count())
    show = p.locator("[aria-label='김철수 통화 다시 보이기']")
    show.scroll_into_view_if_needed()
    need(show.bounding_box()["height"] >= 44 and b.bounding_box()["height"] >= 44, "누를 곳 44 px")
    need(ev("document.documentElement.scrollWidth <= innerWidth"), "옆으로 안 넘침")
    page("10_web_open")
    p.click("[data-slot=toggle-group-item]:text-is('녹음만')")
    need(b.count() == 0, "녹음만 = 숨긴 통화 줄 없음")
    p.click("[data-slot=toggle-group-item]:text-is('전체')")
    b.click()
    show.click()
    p.wait_for_selector("text=「김철수」 통화 다시 보여요")
    b.wait_for(state="detached")
    need(names() == [] and rows.count() == 6, "다시 보이기 = 목록으로 돌아옴")
    page("11_web_shown")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--sizes", default="phone390,pc")
    a = ap.parse_args()
    from playwright.sync_api import sync_playwright
    out, bad = Path(a.out), 0
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True, args=cm.ARGS)
        for size in a.sizes.split(","):
            print("== " + size, flush=True)
            w, h = SIZES[size]
            s = server(Path(tempfile.mkdtemp(prefix="hermes_callhide_")))
            c = cm.Case.__new__(cm.Case)
            c.name, c.out, c.bad, c.s, c.base = size, out, [], s, "http://127.0.0.1:%d" % s.port
            ctx = b.new_context(viewport={"width": w, "height": h}, is_mobile=size != "pc", has_touch=size != "pc", device_scale_factor=2)
            ctx.add_cookies([{"name": "hermes_web_%d" % s.port, "value": cm.KEY, "url": c.base}])
            ctx.add_init_script(cw.INIT)
            p = c.p = ctx.new_page()
            p.set_default_timeout(6000)
            p.on("pageerror", lambda e, c=c: c.bad.append("pageerror %s" % e))
            try:
                check(c, p, s, lambda tag, p=p, size=size: p.locator("#p2-devbox").screenshot(path=str(out / ("%s_%s.png" % (size, tag)))))
            except Exception as e:
                c.bad.append("멈춤 %s" % str(e)[:400])
                p.screenshot(path=str(out / ("%s_FAIL.png" % size)))
            c.bad += ["CSP %s" % x for x in p.evaluate("window.__csp") or []]
            [print("  !! " + x[:300]) for x in c.bad]
            bad += len(c.bad)
            ctx.close()
            s.down()
        b.close()
    print("합계: 문제 %d 건" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
