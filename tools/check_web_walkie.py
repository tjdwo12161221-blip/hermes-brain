"""가상 기기 1.5 「AI 무전기」 누르기 검사 (개발용, 윈도우 파이썬 + Playwright, 창 없이 headless).
tools/check_web_device.py 의 가짜 뇌 (47660~47669) 위에 새 상태 (outbox · ch · danger · 여러 질문) 를 붙여 가며 기기 키로 눌러 봄.

  py tools/check_web_walkie.py --out <캡처 폴더> [--sizes phone390,pc]
  py tools/check_web_walkie.py --serve        # 보기용 예시: 가짜 뇌만 띄우고 주소를 찍음 (브라우저는 안 띄움, Ctrl+C = 끝)

보는 것: 2 수신 확인 (sent → got = 진동 got · 내 말 ✓) · 3 보낼 말 줄 → 목록 → 길게 = POST /api/outbox/cancel · 4 일하는 중 L1 →
「대기열에 / 멈추고 먼저」 → POST /api/cut · 5 채널 진동 (ch 3 = ch3 두 번) · 11 위험 허락 (빨간 카드 · 짧게 · 0.9 초 = 안 보냄,
1.7 초 = 보냄 · 옆 칸 허용 = 막힘) · 9 질문 둘 → 고른 답 → 고치기 → 길게 = answers 한 번 · 10 다시 쉽게 = {again: true} ·
6 10 분 지난 물음 = 다시 진동 한 번 · 7 꺼진 화면 화면 키 길게 = pocket (n 번) · 0 = pocket0, 화면 안 켬 · 짧게 = 켬 (1.6.10) ·
8 손가락 누르고 있기 (짧게 = 안 보냄) · 12 연결 끊김 → 못 보낸 말 → 다시 붙으면 같은 cid 로 한 번. CSP 위반 · 페이지 오류 0.
"""
import argparse
import copy
import json
import sys
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_web as cw  # noqa: E402
import check_web_device as cd  # noqa: E402

SIZES = {"phone390": (390, 844), "pc": (1280, 900), "small": (344, 882)}
A, B = "claude:aaa", "claude2:bbb"
HOLD_OK, HOLD_RED = 1000, 1800                       # 0.7 초 · 1.5 초 막대 + 여유

DANGER = {"id": "claude2:bbb:t9-1", "kind": "perm", "tool": "Bash", "desc": "git push --force origin main",
          "why": "원격 기록을 덮어씀 · 되돌리기 어려움", "about": "기능 가지를 올림", "danger": True}
ASK1 = {"id": "claude2:bbb:t8-1", "kind": "ask", "questions": [
    {"q": "표는 어디에 둘까요?", "header": "표", "multi": False,
     "options": [{"label": "본문 끝", "desc": ""}, {"label": "부록", "desc": ""}]}]}


def walkie_state(fx):
    """보기용 예시 상태: ch · outbox (sent 하나 · queued 하나). 답 = how · mid"""
    st = fx["GET /api/state"]
    now = st.get("now", 1765500000.0)
    for s in st["sessions"]:
        s["ch"] = 1 if s["id"] == A else 3
    a = next(s for s in st["sessions"] if s["id"] == A)
    a["outbox"] = [{"mid": "m1", "text": "버튼 색 바꿔 줘", "at": now - 20, "st": "sent"},
                   {"mid": "m2", "text": "끝나면 문서도 고쳐 줘", "at": now - 5, "st": "queued"}]
    fx["POST /api/tell"] = {"ok": True, "how": "queued", "mid": "m9"}
    fx["POST /api/cut"] = {"ok": True, "how": "sent", "mid": "m10"}
    fx["POST /api/outbox/cancel"] = {"ok": True}
    st["v"] = "walkie-0"
    return st


def sess(fx, sid):
    return next(s for s in fx["GET /api/state"]["sessions"] if s["id"] == sid)


def bump(fx, tag):
    fx["GET /api/state"]["v"] = "walkie-%s-%d" % (tag, time.time() * 1000)


def ask_on(fx, sid, req, state="question"):
    s = sess(fx, sid)
    s.update(state=state, req=copy.deepcopy(req))
    bump(fx, req["id"])


def body(r):
    return json.loads(r["body"] or "{}")


def check_walkie(pg, fx, run, shot):
    voice = fx["POST /api/voice"]["text"]
    walkie_state(fx)
    pg.goto(run.base + "/device?chat=1")
    run.wait(cd.scr_has("Hermes 디자인"), "기기 처음 칸 = 첫 세션")
    run.wait("(document.querySelector('#scr .hvobx') || {}).innerText === undefined ? false : document.querySelector('#scr .hvobx').innerText.includes('보낼 말 1')",
             "3 보낼 말 1 줄")
    shot("w1_outbox")

    # 2 수신 확인: m1 sent → got = 「톡」 (got) · 내 말 옆 ✓
    sess(fx, A)["outbox"][0]["st"] = "got"
    bump(fx, "got")
    run.wait("HAPLOG.some(h => h.name === 'got')", "2 got 진동")
    run.wait("!!document.querySelector('#scr .mufeed .me .hvok')", "2 내 말 옆 ✓")
    run.need(pg.evaluate("HAPLOG.filter(h => h.name === 'got').length") == 1, "2 got 진동 한 번")

    # 3 보낼 말 목록: 휠로 맨 아래 줄 → 가운데 = 목록 → 길게 = 취소
    for _ in range(10):
        if pg.evaluate("!!document.querySelector('#scr .hvobx.sel')"):
            break
        run.key("ArrowDown", 150)
    run.need(pg.evaluate("!!document.querySelector('#scr .hvobx.sel')"), "3 휠로 보낼 말 줄 고름")
    run.key("Enter", 300)
    run.wait(cd.scr_has("끝나면 문서도 고쳐 줘") + " && " + cd.scr_has("대기"), "3 보낼 말 목록")
    shot("w2_outbox_list")
    sess(fx, A)["outbox"] = sess(fx, A)["outbox"][:1]          # 뇌도 뺌 (다음 poll)
    run.key("h", 600)
    c = run.posts("/api/outbox/cancel")
    run.need(len(c) == 1 and body(c[0]) == {"sid": A, "mid": "m2"}, "3 POST /api/outbox/cancel %r" % [r["body"] for r in c])
    run.wait("!document.querySelector('#scr .hvobx') && " + cd.scr_has("Hermes 디자인"), "3 취소 → 목록 닫힘 · 줄 없어짐")

    # 4 끼어들기: 일하는 세션에서 L1 → 「언제 넣을까」 → 멈추고 먼저 → 3 초 막대 → POST /api/cut
    run.hold("l", 1300)
    run.wait(cd.scr_has("언제 넣을까") + " && " + cd.scr_has("멈추고 먼저"), "4 대기열에 / 멈추고 먼저", 8000)
    shot("w3_cut")
    run.key("ArrowDown", 200)
    run.key("Enter", 300)
    pg.wait_for_timeout(cd.UNDO_S * 1000)
    cut = run.posts("/api/cut")
    b = body(cut[0]) if cut else {}
    run.need(len(cut) == 1 and b.get("sid") == A and b.get("text") == voice and len(b.get("cid") or "") >= 6, "4 POST /api/cut %r" % b)
    run.need(not run.posts("/api/tell"), "4 멈추고 먼저인데 /api/tell")

    # 5 · 11 위험 허락: bbb (ch 3) 에 danger → 부르기 = ch3 두 번 · 빨간 카드 · 옆 칸 허용 막힘 · 짧게 / 0.9 초 = 안 보냄 · 1.7 초 = 보냄
    ask_on(fx, B, DANGER)
    run.wait("HAPLOG.some(h => h.name === 'ch3' && h.rep === 2 && h.why === 'alert')", "5 채널 진동 ch3 × 2", 8000)
    run.key("ArrowRight", 500)
    run.wait("!!document.querySelector('#scr .hvcard.danger') && " + cd.scr_has("위험") + " && " + cd.scr_has(DANGER["why"]) + " && " + cd.scr_has(DANGER["about"]),
             "11 위험 카드 (빨강 · 위험 · why · about)")
    card = pg.locator("[data-slot=prompt-card] button[data-option='0']")
    if card.count():
        card.first.click()
        pg.wait_for_timeout(400)
        run.need(not pg.evaluate(cd.SNAP)["pending"], "11 옆 칸 허용이 막히지 않음")
    pg.evaluate("document.activeElement && document.activeElement.blur()")
    run.key("Enter", 400)
    run.hold("Enter", 900)
    pg.wait_for_timeout(300)
    run.need(not run.posts("/api/answer"), "8 짧게 · 0.9 초인데 보냄 (위험 = 1.5 초)")
    pg.keyboard.down("Enter")
    pg.wait_for_timeout(900)
    run.need(pg.evaluate("!!document.querySelector('#scr .hvopt.hc.red .hvhb')"), "11 빨간 막대")
    shot("w4_danger_hold")
    pg.wait_for_timeout(HOLD_RED - 900)
    pg.keyboard.up("Enter")
    run.wait("document.querySelectorAll('#scr .hvopts').length === 0", "11 보낸 뒤 선택지 닫힘")
    ans = run.posts("/api/answer")
    b = body(ans[0]) if ans else {}
    run.need(len(ans) == 1 and {k: v for k, v in b.items() if k != "cid"} == {"id": DANGER["id"], "behavior": "allow", "always": False}
             and b.get("cid"), "11 POST /api/answer 허용 %r" % b)
    run.need(pg.evaluate("HAPLOG.some(h => h.name === 'confirm')"), "8 다 차면 confirm 진동")

    # 9 질문 둘 → 하나씩 → 고른 답 → 첫 줄 고치기 → 길게 = answers 한 번
    q = fx["ask"]["req"]
    q0, q1 = q["questions"]
    ask_on(fx, B, q)
    run.wait(cd.scr_has(q0["q"]) + " && " + cd.scr_has("다시 쉽게 물어봐"), "9 첫 질문 · 10 다시 쉽게 줄")
    run.key("Enter", 300)                              # 1안 → 다음 질문 (질문이 둘이라 바로 안 보냄)
    run.wait(cd.scr_has(q1["q"]), "9 둘째 질문")
    run.key("Enter", 200)                              # ☑ 평면
    for _ in range(3):
        run.key("ArrowDown", 150)
    run.key("Enter", 400)                              # 다 골랐어 → 고른 답
    run.wait(cd.scr_has("고른 답") + " && " + cd.scr_has("1안") + " && " + cd.scr_has("평면"), "9 고른 답 화면")
    shot("w5_review")
    run.need(not run.posts("/api/answer")[1:], "9 고른 답 전에 보냄")
    run.key("ArrowUp", 150)
    run.key("ArrowUp", 150)
    run.key("Enter", 300)                              # 첫 줄 = 첫 질문 고치기
    run.wait(cd.scr_has(q0["q"]), "9 첫 질문으로 돌아감")
    run.key("ArrowDown", 150)
    run.key("Enter", 400)                              # 2안 → 둘째는 답했으니 바로 고른 답
    run.wait(cd.scr_has("고른 답") + " && " + cd.scr_has("2안"), "9 고친 고른 답")
    run.hold("Enter", HOLD_OK)
    pg.wait_for_timeout(400)
    ans = run.posts("/api/answer")
    b = body(ans[1]) if len(ans) > 1 else {}
    run.need(len(ans) == 2 and b.get("id") == q["id"] and b.get("answers") == {q0["q"]: "2안", q1["q"]: "평면"} and b.get("cid"),
             "9 POST /api/answer answers %r" % b)

    # 10 다시 쉽게: 질문 하나 → 맨 끝 줄 길게
    ask_on(fx, B, ASK1)
    run.wait(cd.scr_has(ASK1["questions"][0]["q"]), "10 질문 하나")
    run.key("ArrowDown", 150)
    run.key("ArrowDown", 150)
    r = pg.locator("#padc").bounding_box()                # 휠 가운데를 손가락 (포인터) 으로 누르고 있기
    pg.mouse.move(r["x"] + r["width"] / 2, r["y"] + r["height"] / 2)
    pg.mouse.down()
    pg.wait_for_timeout(HOLD_OK)
    pg.mouse.up()
    pg.wait_for_timeout(400)
    ans = run.posts("/api/answer")
    b = body(ans[2]) if len(ans) > 2 else {}
    run.need(len(ans) == 3 and b.get("id") == ASK1["id"] and b.get("again") is True and b.get("cid"), "10 POST /api/answer again %r" % b)

    # 6 10 분 넘게 열린 물음 = 다시 진동 한 번 (물음 하나에 한 번)
    pg.evaluate("for (const x of REMIND.values()) x.t -= 11 * 60 * 1000")
    run.wait("HAPLOG.some(h => h.why === 'remind')", "6 다시 진동", 6000)
    pg.wait_for_timeout(4500)
    n = pg.evaluate("HAPLOG.filter(h => h.why === 'remind').length")
    run.need(n == 1, "6 다시 진동은 한 번 (%d)" % n)
    run.need(pg.evaluate("HAPLOG.filter(h => h.why === 'remind')[0].name") == "ch3", "6 다시 진동 = 그 세션 채널")

    # 7 주머니 확인: 화면 끔 → 화면 키 1 초 = pocket 1 번 (화면 안 켬) · 물음 없음 = pocket0 · 짧게 = 켬 (1.6.10)
    run.key("Escape", 300)
    run.need(pg.evaluate("sleeping"), "7 화면 꺼짐")
    run.hold("Escape", 1200)
    last = pg.evaluate("HAPLOG[HAPLOG.length - 1]")
    run.need(last["name"] == "pocket" and last["rep"] == 1 and pg.evaluate("sleeping"), "7 pocket × 1 · 화면 그대로 %r" % last)
    s = sess(fx, B)
    s.update(state="done")
    s.pop("req", None)
    bump(fx, "calm")
    pg.wait_for_timeout(2600)                          # 끝남 알림이 화면을 켬 → 다시 끔
    if not pg.evaluate("sleeping"):
        run.key("Escape", 300)
    run.hold("Escape", 1200)
    last = pg.evaluate("HAPLOG[HAPLOG.length - 1]")
    run.need(last["name"] == "pocket0" and pg.evaluate("sleeping"), "7 pocket0 · 화면 그대로 %r" % last)
    shot("w6_lock")
    r = pg.locator("#kEsc").bounding_box()
    pg.mouse.move(r["x"] + r["width"] / 2, r["y"] + r["height"] / 2)
    pg.mouse.down()
    pg.wait_for_timeout(80)
    pg.mouse.up()
    pg.wait_for_timeout(300)
    run.need(not pg.evaluate("sleeping"), "7 화면 키 짧게 = 켬")

    # 8 손가락: 다음 후보 줄 짧게 누름 = 안 보냄 · 누르고 있기 = 보냄 (/api/tell)
    nx = fx["next"]["req"]
    ask_on(fx, A, nx, state="done")
    run.key("ArrowLeft", 500)
    run.wait("document.querySelectorAll('#scr .hvopts.nx .hvopt').length === %d" % len(nx["options"]), "8 다음 후보 줄")
    opt = pg.locator("#scr .hvopts.nx .hvopt").nth(1)
    opt.click()
    pg.wait_for_timeout(400)
    run.need(len(run.posts("/api/tell")) == 0, "8 짧게 눌렀는데 보냄")
    r = opt.bounding_box()
    pg.mouse.move(r["x"] + r["width"] / 2, r["y"] + r["height"] / 2)
    pg.mouse.down()
    pg.wait_for_timeout(450)
    shot("w7_touch_hold")
    pg.wait_for_timeout(HOLD_OK - 450)
    pg.mouse.up()
    pg.wait_for_timeout(400)
    tell = run.posts("/api/tell")
    b = body(tell[0]) if tell else {}
    run.need(len(tell) == 1 and b.get("sid") == A and b.get("text") == nx["options"][1] and b.get("cid"), "8 손가락 길게 → /api/tell %r" % b)

    # 12 끊김: /api/tell 이 안 닿음 → 못 보낸 말 1 → 다시 붙으면 같은 cid 로 한 번
    s = sess(fx, A)
    s.pop("req", None)
    bump(fx, "calm2")
    pg.wait_for_timeout(2600)
    run.offline = True
    pg.route("**/api/tell", lambda route: route.abort())
    run.hold("l", 1300)
    run.wait("!!window.HermesDevice.snapshot().pending", "12 말하기 → 보내기 막대", 8000)
    pg.wait_for_timeout(cd.UNDO_S * 1000 + 600)
    run.wait("(document.querySelector('#scr .hvobx') || {innerText: ''}).innerText.includes('못 보낸 말 1')", "12 못 보낸 말 1")
    q = pg.evaluate("JSON.parse(localStorage.getItem('hermesOutq') || '[]')")
    run.need(len(q) == 1 and q[0]["path"] == "/api/tell" and q[0]["body"]["text"] == voice, "12 쌓인 말 %r" % q)
    shot("w8_offline")
    cid = q[0]["cid"] if q else ""
    srv_n = len([x for x in run.log if x["path"] == "/api/tell"])
    pg.unroute("**/api/tell")
    run.wait("!document.querySelector('#scr .hvobx')", "12 다시 붙음 → 보냄 · 줄 없어짐", 8000)
    got = [json.loads(x["body"]) for x in run.log if x["path"] == "/api/tell"][srv_n:]
    run.need(len(got) == 1 and got[0].get("cid") == cid and got[0].get("text") == voice, "12 뇌가 받은 말 (같은 cid 한 번) %r" % got)
    run.need(pg.evaluate("JSON.parse(localStorage.getItem('hermesOutq') || '[]').length") == 0, "12 쌓인 말 비움")
    run.offline = False

    # 옆 칸 다리: 「다시 쉽게」 는 기기 화면만 · danger 가 다리에 실림
    ask_on(fx, B, ASK1 | {"id": "claude2:bbb:t8-2"})
    run.key("ArrowRight", 500)
    run.wait(cd.scr_has(ASK1["questions"][0]["q"]), "다리: 질문")
    p = pg.evaluate(cd.SNAP)["prompt"]
    run.need(p and "again" not in p["acts"] and p["options"] == ["본문 끝", "부록"], "다리 prompt 선택지 %r" % p)
    # 옆 칸 답 (다리 answer) = from: "panel" · 3 초 막대 그대로. 기기 화면 답엔 from 없음 (위에서 본 것)
    n0 = len(run.posts("/api/answer"))
    pg.evaluate("window.HermesDevice.answer(%s, %s, 1)" % (json.dumps(B), json.dumps("claude2:bbb:t8-2")))
    pg.wait_for_timeout(cd.UNDO_S * 1000)
    ans = run.posts("/api/answer")[n0:]
    b = body(ans[0]) if ans else {}
    run.need(len(ans) == 1 and b.get("from") == "panel" and b.get("answers") == {ASK1["questions"][0]["q"]: "부록"}, "옆 칸 답 from panel %r" % b)
    run.need(all("from" not in body(r) for r in run.posts("/api/answer")[:n0]), "기기 화면 답에 from 이 붙음")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("--sizes", default="phone390,pc")
    ap.add_argument("--serve", action="store_true", help="보기용 예시 가짜 뇌만 띄움")
    a = ap.parse_args(argv)
    fx0 = cd.fixtures(cd.ROOT / "tests" / "fixtures" / "web_fake.json", cd.DEV_FX)
    if a.serve:
        fx = copy.deepcopy(fx0)
        walkie_state(fx)
        ask_on(fx, B, DANGER)
        srv, base = cd.serve(fx, Path(cw.webapp.WEB_DIR))
        print("보기용 예시 (위험 허락 · 채널 · 보낼 말):", base + "/device", " · Ctrl+C = 끝")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            srv.shutdown()
        return 0
    from playwright.sync_api import sync_playwright
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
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
                errs = []
                run = cd.Run(pg, size)
                run.base, run.log, run.offline = base, srv.log, False

                def con(m, e=errs, run=run):
                    if m.type not in ("error", "warning") or m.text.startswith(cd.KNOWN_WARN) or cd.known_fail(m):
                        return
                    if run.offline and m.text.startswith("Failed to load resource"):
                        return                           # 12 일부러 끊은 /api/tell
                    e.append("console %s: %s" % (m.type, m.text))
                pg.on("console", con)
                pg.on("pageerror", lambda x, e=errs: e.append("pageerror: %s" % x))
                srv.log.clear()

                def shot(tag, pg=pg, size=size):
                    pg.locator("#p2-devbox").screenshot(path=str(out / ("%s_%s.png" % (size, tag))))
                try:
                    check_walkie(pg, fx, run, shot)
                except Exception as e:
                    run.bad.append("멈춤: %s" % str(e).splitlines()[0][:200])
                csp = pg.evaluate("window.__csp") or []
                ctx.close()
                n = len(run.bad) + len(csp) + len(errs)
                total += n
                print("%-8s 틀림 %d · CSP %d · 오류 %d" % (size, len(run.bad), len(csp), len(errs)))
                for x in (run.bad + csp + errs)[:20]:
                    print("    ", x[:240])
            b.close()
    finally:
        srv.shutdown()
    print("합계: 문제 %d 건" % total)
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
