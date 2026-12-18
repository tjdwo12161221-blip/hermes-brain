"""가상 기기 화면 (/device) 누르기 검사 (개발용, 윈도우 파이썬 + Playwright): tools/check_web.py 와 같은 가짜 뇌 ·
같은 CSP 머리말로 띄우고 바깥 화면 (React) 과 기기 (device.js) 를 실제로 눌러 봄. 창은 안 띄움 (headless).

  py tools/check_web_device.py --out <캡처 폴더> [--sizes pc,phone,small] [--schemes light,dark] [--compare <옛 hermes/web 폴더>]

가짜 자료 = tests/fixtures/web_fake.json (공용 약속) 위에 web-src/dev/device_fake.json 을 덮어씀.
보는 것: 세션 탭 ↔ 기기 칸 (양쪽으로) · 대화 (GET /api/session, X-Hermes-Web: 1) · 글 보내기 (Enter · Shift+Enter ·
3 초 막대 → POST /api/tell) · 새 세션 (POST /api/new) · 글 칸 키가 기기로 안 감 · 기기 L 키 → 글 칸 · 허락 물음 카드
(취소 → 안 보냄, 거부 → POST /api/answer) · 질문 칩 · 다음 후보 칩 (→ POST /api/tell) · 폰 = 기기 위 · 옆 칸 아래 · 가로 스크롤 없음 · 누를 곳 44 px ·
CSP 위반 · 콘솔 오류 · 페이지 오류 0. --compare = 기기 상자 그림을 옛 빌드와 비교 (그림 차이 비율).
하나라도 틀리면 종료 코드 1.
"""
import argparse
import copy
import io
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_web as cw  # noqa: E402

ROOT = cw.ROOT
DEV_FX = ROOT / "web-src" / "dev" / "device_fake.json"
TAB = '[role="tab"][data-sid="%s"]'
SNAP = "window.HermesDevice.snapshot()"
UNDO_S = 3.6                                         # 기기 보내기 막대 3 초 + 여유


def fixtures(base_path, extra_path):
    fx = json.loads(Path(base_path).read_text(encoding="utf-8"))
    ex = json.loads(Path(extra_path).read_text(encoding="utf-8"))
    for k, v in ex.items():
        if isinstance(v, dict) and isinstance(fx.get(k), dict):
            fx[k] = dict(fx[k], **v)
        else:
            fx[k] = v
    return fx


class Run:
    def __init__(self, pg, name):
        self.pg, self.name, self.bad, self.reqs = pg, name, [], []
        pg.on("request", self._req)

    def _req(self, r):
        if "/api/" in r.url:
            self.reqs.append({"method": r.method, "url": r.url, "headers": r.headers, "body": r.post_data})

    def need(self, ok, what):
        if not ok:
            self.bad.append(what)
        return ok

    def wait(self, js, what, timeout=6000, arg=None):
        # 식 글은 함수로 감쌈 (Playwright 가 식 글을 eval 로 돌려 CSP 위반이 생김)
        try:
            self.pg.wait_for_function("() => (%s)" % js, arg=arg, timeout=timeout)
            return True
        except Exception:
            self.bad.append("시간 안에 안 됨: " + what)
            return False

    def posts(self, path):
        return [r for r in self.reqs if r["method"] == "POST" and r["url"].split("?")[0].endswith(path)]


def brain_asks(fx, key, state="question"):
    """가짜 뇌: 세션 하나에 물음 (fx[key] = {sid, req}) 을 붙이고 판 번호를 바꿈 → 기기가 다음 poll 에 받음"""
    q = fx[key]
    st = fx["GET /api/state"]
    for s in st["sessions"]:
        if s["id"] == q["sid"]:
            s.update(state=state, req=q["req"])
    st["v"] = "fake-" + key
    return q


def small_targets(pg):
    return pg.evaluate("""() => [...document.querySelectorAll('#hd-side button, #hd-side [role=tab], #hd-side textarea')]
      .filter(e => e.offsetParent).map(e => [e.getAttribute('aria-label') || e.innerText.trim().slice(0, 12) || e.tagName,
        Math.round(e.getBoundingClientRect().width), Math.round(e.getBoundingClientRect().height)])
      .filter(([, w, h]) => w < 44 || h < 44)""")


def check_page(pg, fx, run, size, shots, shot):
    phone = size != "pc"
    pg.goto(run.base + "/device")
    run.wait("document.querySelector('#hd-head [data-conn=on]')", "머리 「뇌 연결됨」")
    run.wait("document.querySelectorAll('#hd-side [role=tab]').length === 3", "세션 탭 셋 (새 세션 + 둘)")
    snap = pg.evaluate(SNAP)
    run.need(snap["current"] == "" and [t["id"] for t in snap["tabs"]] == ["claude:aaa", "claude2:bbb"], "다리: 처음 칸 · 칸 목록 %r" % snap)
    run.need(snap["tabs"][1]["acct"] == "회사" and snap["tabs"][0]["kind"] == "claude", "다리: kind · acct")
    run.need(pg.locator(TAB % "").get_attribute("aria-selected") == "true", "처음 = 새 세션 탭")
    run.need("회사" in pg.locator(TAB % "claude2:bbb").inner_text(), "탭에 계정 이름 (회사)")
    run.need(pg.locator("#hd-head").inner_text().startswith("Hermes"), "머리 글")
    shot("1_start")

    # 탭 → 기기 칸 · 대화 (같은 fetch 감싸기)
    pg.locator(TAB % "claude:aaa").click()
    run.wait("window.HermesDevice.snapshot().current === 'claude:aaa'", "탭 → 기기 칸 (Hermes 디자인)")
    run.wait("document.querySelector('#scr').innerText.includes('Hermes 디자인')", "기기 화면 제목")
    run.wait("document.querySelector('[data-slot=message-list]').innerText.includes('버튼 색을 바꿨어요.')", "대화 목록 (굵게 표시 지움)")
    run.need(pg.locator("[data-slot=message-list] [data-role=working]").count() == 1, "일하는 중 표시")
    got = [r for r in run.reqs if "/api/session?id=claude%3Aaaa&n=20" in r["url"]]
    run.need(got and all(r["headers"].get("x-hermes-web") == "1" for r in got), "대화 요청 X-Hermes-Web: 1")

    # 글 칸: 기기 키로 안 감 · Shift+Enter 줄 바꿈 · Enter 보내기 → 3 초 막대 → /api/tell
    ta = pg.locator("[data-slot=prompt-input] textarea")
    ta.click()
    ta.press("l")
    ta.press("ArrowRight")
    run.need(pg.evaluate("!document.getElementById('kL1').dataset.down") and pg.evaluate(SNAP)["current"] == "claude:aaa",
             "글 칸 키 (L · →) 가 기기로 감")
    ta.fill("")
    ta.type("첫 줄")
    ta.press("Shift+Enter")
    ta.type("둘째 줄")
    run.need(ta.input_value() == "첫 줄\n둘째 줄", "Shift+Enter = 줄 바꿈")
    ta.press("Enter")
    run.wait("!!document.querySelector('[data-slot=pending-bar]')", "보내기 막대")
    run.need(ta.input_value() == "" and pg.evaluate(SNAP)["pending"], "보낸 뒤 글 칸 비움 · 다리 pending")
    shot("2_chat")
    pg.wait_for_timeout(UNDO_S * 1000)
    tell = run.posts("/api/tell")
    run.need(len(tell) == 1 and json.loads(tell[0]["body"]) == {"sid": "claude:aaa", "text": "첫 줄\n둘째 줄"}
             and tell[0]["headers"].get("x-hermes-web") == "1", "POST /api/tell %r" % tell)

    # 기기 → 탭 (Esc 로 글 칸 나간 뒤 기기 키 →) · 기기 L → 글 칸
    ta.press("Escape")
    run.need(pg.evaluate("document.activeElement !== document.querySelector('[data-slot=prompt-input] textarea')"), "Esc = 글 칸 나감")
    pg.keyboard.press("ArrowRight")
    run.wait("document.querySelector('[role=tab][data-sid=\"claude2:bbb\"]').getAttribute('aria-selected') === 'true'", "기기 → 탭 (설계 검토)")
    pg.keyboard.press("l")
    run.wait("document.activeElement === document.querySelector('[data-slot=prompt-input] textarea')", "기기 L → 글 칸")
    run.need(ta.input_value() == "", "L 글자가 글 칸에 안 들어감")
    ta.press("Escape")

    # 새 세션: 탭 → 단추로 보내기 → /api/new
    pg.locator(TAB % "").click()
    run.wait("window.HermesDevice.snapshot().current === ''", "새 세션 탭 → 기기 맨 앞 칸")
    ta.fill("새 일 하나")
    pg.locator("[data-slot=prompt-input] button[type=submit]").click()
    run.wait("document.querySelector('[data-slot=prompt-input] textarea').value === ''", "새 세션 보낸 뒤 비움")
    pg.wait_for_timeout(500)
    new = run.posts("/api/new")
    run.need(len(new) == 1 and json.loads(new[0]["body"]) == {"text": "새 일 하나"}, "POST /api/new %r" % new)

    # 허락 물음 (confirmation 꼴): 가짜 뇌가 세션 하나에 perm 을 붙임 → 카드 · 기기 선택지 → 취소 (안 보냄) → 거부 (보냄)
    p = brain_asks(fx, "perm")
    pg.locator(TAB % p["sid"]).click()
    run.wait("!!document.querySelector('[data-slot=prompt-card]')", "허락 카드")
    card = pg.locator("[data-slot=prompt-card]")
    txt = card.inner_text() if card.count() else ""
    run.need("Bash 허락 요청" in txt and "npm run build" in txt and "빌드가 되는지 확인" in txt, "허락 카드 글 %r" % txt)
    opts = dict((int(b.get_attribute("data-option")), b.inner_text().strip()) for b in card.locator("button[data-option]").all())
    run.need([opts.get(i) for i in range(3)] == ["허용", "항상 허용 · Bash", "거부"], "허락 단추 %r" % opts)
    run.need(card.locator("button").last.get_attribute("data-option") == "0", "confirmation 꼴: 허용 단추가 끝")
    if phone:
        run.need(not small_targets(pg), "허락 카드 44 px %r" % small_targets(pg))
    run.need(pg.locator("#scr .hvopts").count() == 1, "기기 화면에도 선택지")
    shot("3_perm")
    ta.fill("지금 말고")
    ta.press("Enter")
    pg.wait_for_timeout(300)
    run.need(ta.input_value() == "지금 말고" and not pg.evaluate(SNAP)["pending"], "허락 기다릴 땐 글을 안 보냄 (글 남김)")
    ta.fill("")
    card.locator('button[data-option="0"]').click()
    run.wait("!!document.querySelector('[data-slot=pending-bar]') && !document.querySelector('[data-slot=prompt-card]')", "허용 → 막대")
    pg.locator("[data-slot=pending-bar] button").click()
    run.wait("!!document.querySelector('[data-slot=prompt-card]') && !document.querySelector('[data-slot=pending-bar]')", "취소 → 카드 다시")
    pg.wait_for_timeout(UNDO_S * 1000)
    run.need(not run.posts("/api/answer"), "취소했는데 /api/answer 를 보냄")
    pg.locator("[data-slot=prompt-card] button", has_text="거부").click()
    pg.wait_for_timeout(UNDO_S * 1000)
    ans = run.posts("/api/answer")
    run.need(len(ans) == 1 and json.loads(ans[0]["body"]) == {"id": p["req"]["id"], "behavior": "deny", "always": False},
             "POST /api/answer %r" % ans)

    # 질문 (ask) = Item + 선택지 칩
    q = brain_asks(fx, "ask")
    run.wait("document.querySelector('[data-slot=prompt-card][data-kind=ask]')", "질문 카드")
    chips = [c.inner_text().strip() for c in pg.locator("[data-slot=prompt-card][data-kind=ask] [data-slot=suggestion]").all()]
    run.need(chips == [o["label"] for o in q["req"]["questions"][0]["options"]], "질문 칩 %r" % chips)
    shot("4_ask")

    # 다음 후보 (next) = 글 칸 위 suggestion 칩 → 고르면 그 글을 보냄 (/api/tell)
    n = brain_asks(fx, "next", state="done")
    pg.locator(TAB % n["sid"]).click()
    run.wait("document.querySelectorAll('[data-slot=prompt-card][data-kind=next] [data-slot=suggestion]').length === %d" % len(n["req"]["options"]), "다음 후보 칩")
    if phone:
        run.need(not small_targets(pg), "다음 후보 칩 44 px %r" % small_targets(pg))
    shot("5_next")
    pick = n["req"]["options"][1]
    pg.locator("[data-slot=prompt-card][data-kind=next] [data-slot=suggestion]", has_text=pick).click()
    pg.wait_for_timeout(UNDO_S * 1000)
    tell = [json.loads(r["body"]) for r in run.posts("/api/tell")]
    run.need(len(tell) == 2 and tell[1].get("sid") == n["sid"] and tell[1].get("text") == pick, "다음 후보 → POST /api/tell %r" % tell)

    # 자리 · 손가락
    box = pg.evaluate("""() => { const r = id => document.getElementById(id).getBoundingClientRect();
      return { dev: r('p2-devbox'), side: r('hd-side'), keys: r('hd-keys'),
               sw: document.documentElement.scrollWidth, iw: innerWidth } }""")
    if size == "pc":
        run.need(box["dev"]["right"] <= box["side"]["left"] and box["keys"]["top"] >= box["dev"]["bottom"], "PC = 기기 왼쪽 · 옆 칸 오른쪽 · 키 안내 기기 아래")
    else:
        run.need(box["dev"]["bottom"] <= box["side"]["top"] <= box["keys"]["top"], "폰 = 기기 위 · 옆 칸 · 키 안내 차례")
        run.need(not small_targets(pg), "44 px 안 되는 누를 곳 %r" % small_targets(pg))
    run.need(box["sw"] <= box["iw"], "가로 스크롤 (%s > %s)" % (box["sw"], box["iw"]))


def compare(b, old_dir, new_base, fx_base, out):
    """기기 상자 그림: 옛 빌드 ↔ 새 빌드 (같은 가짜 자료 · 같은 배경). → [(크기, 단계, 다른 점 비율)]"""
    from PIL import Image, ImageChops
    srv, old_base = cw.serve(copy.deepcopy(fx_base), Path(old_dir))
    res = []
    try:
        for size in ("pc", "phone", "small"):
            w, h = cw.SIZES[size]
            for i, keys in enumerate(([], ["Tab"], ["ArrowRight", "ArrowRight"])):
                pics = []
                for base in (old_base, new_base):
                    ctx = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=1, has_touch=size != "pc", is_mobile=size != "pc")
                    pg = ctx.new_page()
                    pg.goto(base + "/device")
                    pg.wait_for_timeout(1200)
                    for k in keys:
                        pg.keyboard.press(k)
                        pg.wait_for_timeout(300)
                    pg.wait_for_timeout(500)
                    pg.evaluate("for (const e of [document.documentElement, document.body]) e.style.background = '#f5f5f7'")
                    pics.append(Image.open(io.BytesIO(pg.locator("#p2-devbox").screenshot(animations="disabled"))).convert("RGB"))
                    ctx.close()
                a, c = pics
                if a.size != c.size:
                    res.append((size, i, 1.0))
                    continue
                d = ImageChops.difference(a, c).convert("L").point(lambda v: 255 if v > 40 else 0)
                n = d.histogram()[255]
                res.append((size, i, n / (a.size[0] * a.size[1])))
                if n:                                         # 옛 | 새 | 다른 점
                    im = Image.new("RGB", (a.size[0] * 3, a.size[1]), "white")
                    for k, x in enumerate((a, c, Image.merge("RGB", (d, d, d)))):
                        im.paste(x, (a.size[0] * k, 0))
                    im.save(out / ("compare_%s_%d.png" % (size, i)))
    finally:
        srv.shutdown()
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--fixtures", default=str(ROOT / "tests" / "fixtures" / "web_fake.json"))
    ap.add_argument("--extra", default=str(DEV_FX))
    ap.add_argument("--web", default=str(cw.webapp.WEB_DIR))
    ap.add_argument("--sizes", default="pc,phone,small")
    ap.add_argument("--schemes", default="light,dark")
    ap.add_argument("--compare", help="옛 hermes/web 폴더 (기기 상자 그림 비교)")
    a = ap.parse_args(argv)
    from playwright.sync_api import sync_playwright
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    fx0 = fixtures(a.fixtures, a.extra)
    fx = copy.deepcopy(fx0)
    srv, base = cw.serve(fx, Path(a.web))
    report, total = [], 0
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True)
            for scheme in a.schemes.split(","):
                for size in a.sizes.split(","):
                    fx.clear()
                    fx.update(copy.deepcopy(fx0))
                    w, h = cw.SIZES[size]
                    ctx = b.new_context(viewport={"width": w, "height": h}, color_scheme=scheme, device_scale_factor=2,
                                        has_touch=size != "pc", is_mobile=size != "pc")
                    ctx.add_init_script(cw.INIT)
                    pg = ctx.new_page()
                    errs = []
                    pg.on("console", lambda m, e=errs: e.append("console %s: %s" % (m.type, m.text)) if m.type in ("error", "warning") else None)
                    pg.on("pageerror", lambda x, e=errs: e.append("pageerror: %s" % x))
                    run = Run(pg, "%s_%s" % (scheme, size))
                    run.base = base
                    names = []

                    def shot(tag, pg=pg, run=run, names=names):
                        n = "%s_%s.png" % (run.name, tag)
                        pg.screenshot(path=str(out / n), full_page=True)
                        names.append(n)
                    try:
                        check_page(pg, fx, run, size, (), shot)
                    except Exception as e:
                        run.bad.append("멈춤: %s" % str(e).splitlines()[0][:200])
                    csp = pg.evaluate("window.__csp") or []
                    ctx.close()
                    n = len(run.bad) + len(csp) + len(errs)
                    total += n
                    report.append({"scheme": scheme, "size": size, "fails": run.bad, "csp": csp, "errors": errs, "shots": names})
            fx.clear()
            fx.update(copy.deepcopy(fx0))                     # 허락 물음 붙인 것 되돌림 → 옛 빌드와 같은 자료
            cmp = compare(b, a.compare, base, fx0, out) if a.compare else []
            b.close()
    finally:
        srv.shutdown()
    for r in report:
        print("%-5s %-5s 틀림 %d · CSP %d · 오류 %d · %s" % (r["scheme"], r["size"], len(r["fails"]), len(r["csp"]), len(r["errors"]), " ".join(r["shots"])))
        for x in (r["fails"] + r["csp"] + r["errors"])[:8]:
            print("    ", x[:240])
    for size, i, frac in cmp:
        bad = frac > 0.002
        total += bad
        print("기기 상자 비교 %-5s 단계 %d  다른 점 %.3f%%%s" % (size, i, frac * 100, "  ← 너무 다름" if bad else ""))
    (out / "report_device.json").write_text(json.dumps({"runs": report, "compare": cmp}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("합계: 문제 %d 건" % total)
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
