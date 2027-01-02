"""가상 기기 1.6 누르기 검사 (개발용, 윈도우 파이썬 + Playwright, 창 없이 headless): 텔레 · 메일 칸 · 보낼 준비 · 넘기기 · 연결 표시.
tools/check_web_device.py 의 가짜 뇌 (47660~47669) 위에 msgs · drafts 를 붙여 기기 키로 눌러 봄. GET /api/msgs 는 src 별로 답함.

  py tools/check_web_msgs.py --out <캡처 폴더> [--sizes phone390,pc]
  py tools/check_web_msgs.py --serve        # 보기용 예시: 가짜 뇌만 띄우고 주소를 찍음 (브라우저는 안 띄움, Ctrl+C = 끝)

보는 것: 상태줄 (뇌 연결 · 와이파이 아이콘) · 텔레 · 메일 칸 (1.6.1 연결 전에도 보임 → 연결 시트) · 새 수 배지 · 목록 → 가운데 = 전문 (POST /api/msgs/seen) ·
길게 = 고르기 · 넘기기 화면 (세션 → L1 한마디 → 짧게 = 안 보냄 · 0.7 초 = POST /api/msgs/hand) · 새 받은 말 = 진동 msg 한 번 ·
새 보낼 준비 = 그 세션 채널 진동 + 세션 칸 아래 줄 → 보내기 1.5 초 (짧게 = 안 보냄) · 실패 = 한 줄 · 버리기 0.7 초 ·
녹음 두 개 고르기 → POST /api/recs/hand · 사진 두 장 → POST /api/photo (sid 없음) 두 번 → POST /api/gal/hand ·
뇌 끊김 10 초 → link_lost 한 번 → 다시 붙음 → link_back · msgs 없는 뇌 (404) 에서도 안 깨짐. CSP 위반 · 페이지 오류 0.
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

SIZES = {"phone390": (390, 844), "pc": (1280, 900)}
A, B = "claude:aaa", "claude2:bbb"
HOLD_OK, HOLD_RED = 1000, 1800

NOW = time.time()
MSGS = {
    "tg": [
        {"id": "tg-3", "src": "tg", "chat": "현장 단톡", "from": "김 소장", "text": "내일 타설 7시로 당겨요\n자재 반입은 6시 반", "at": NOW - 120, "new": True, "files": []},
        {"id": "tg-2", "src": "tg", "chat": "설계 협의", "from": "박 과장", "text": "도면 받았습니다", "at": NOW - 3600, "new": False,
         "files": [{"name": "평면도.pdf", "size": 120000}]},
        {"id": "tg-1", "src": "tg", "chat": "설계 협의", "from": "박 과장", "text": "회의는 3시", "at": NOW - 86400 * 2, "new": False, "files": []}],
    "mail": [
        {"id": "ml-1", "src": "mail", "chat": "", "from": "견적 담당", "subject": "외장 판넬 견적", "text": "첨부한 견적 확인 부탁드립니다.\n" + "세부 내역 줄\n" * 40,
         "at": NOW - 600, "new": False, "files": [{"name": "견적.xlsx", "size": 30000}]}],
}
DRAFT = {"id": "d-1", "src": "tg", "to_label": "현장 단톡", "text": "네, 7시로 맞추겠습니다.", "sid": B, "at": NOW}
REC2 = {"id": "261219_140000", "kind": "회의", "who": "", "at": "2026-12-19T14:00:00", "dur": 95, "status": "ready", "step": "", "title": "",
        "gist": [], "todos": [], "decisions": [], "session": "", "sent_to": "", "err": ""}


def msgs_state(fx):
    st = fx["GET /api/state"]
    for s in st["sessions"]:
        s["ch"] = 1 if s["id"] == A else 3
    st["msgs"] = {"on": ["tg", "mail"], "new": {"tg": 1, "mail": 0}, "v": "m-0"}
    st["drafts"] = []
    st["recs"] = st.get("recs", [])[:1] + [copy.deepcopy(REC2)]
    fx.setdefault("GET /api/rec", {})[REC2["id"]] = dict(REC2, lines=[])
    fx["POST /api/msgs/hand"] = {"ok": True, "how": "sent", "mid": "h1"}
    fx["POST /api/recs/hand"] = {"ok": True, "how": "sent", "mid": "h2"}
    fx["POST /api/gal/hand"] = {"ok": True, "how": "sent", "mid": "h3"}
    fx["POST /api/msgs/seen"] = {"ok": True, "error": None}
    st["v"] = "msgs-0"
    return st


def bump(fx, tag):
    fx["GET /api/state"]["v"] = "msgs-%s-%d" % (tag, time.time() * 1000)


def body(r):
    return json.loads(r["body"] or "{}")


def nocid(b):
    b = dict(b)
    b.pop("cid", None)
    return b


def go_tab(run, k, n=12):
    """앱 칸 줄에서 k 칸까지 → 키로 이동 (세션 칸이면 전환 먼저)"""
    pg = run.pg
    if pg.evaluate("tabNow().k") == "muse":
        run.key("Tab", 500)
    for _ in range(n):
        if pg.evaluate("tabNow().k") == k:
            return True
        here = pg.evaluate("TABS.findIndex(t => t === tabNow())")
        to = pg.evaluate("TABS.findIndex(t => t.k === %s)" % json.dumps(k))
        run.key("ArrowRight" if to > here else "ArrowLeft", 500)
    return run.need(pg.evaluate("tabNow().k") == k, "칸 이동 → %s" % k)


def check_msgs(pg, fx, run, shot, phone):
    st = msgs_state(fx)
    nphoto = {"n": 0}

    def photo(route):
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(route.request.url).query)
        if q.get("sid"):
            return route.continue_()
        nphoto["n"] += 1
        route.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "id": "261219_10000%d" % nphoto["n"]}))

    def msgs(route):
        if fx.get("_msgs404"):
            return route.fulfill(status=404, content_type="application/json", body="{}")
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(route.request.url).query)
        route.fulfill(status=200, content_type="application/json", body=json.dumps(MSGS.get(q.get("src", [""])[0], []), ensure_ascii=False))
    pg.route("**/api/msgs?*", msgs)
    pg.route("**/api/photo*", photo)

    pg.goto(run.base + "/device?chat=1")
    run.wait(cd.scr_has("Hermes 디자인"), "기기 처음 칸 = 첫 세션")
    # 5 상태줄: 뇌 연결 · 와이파이 (가벼운 모양에서도 보임)
    run.wait("!!document.querySelector('#scr .hvsb .nb[data-brain=on]')", "5 뇌 연결 아이콘 = 붙음")
    run.need(pg.evaluate("(() => { const e = document.querySelector('#scr .hvsb .lk.wf'); return !!e && e.offsetWidth > 0 })()"), "5 와이파이 아이콘 보임")

    # 1 텔레 · 메일 칸 · 배지
    run.need(pg.evaluate("TABS.filter(t => t.k === 'tg' || t.k === 'mail').length") == 2, "1 텔레 · 메일 칸 둘")
    go_tab(run, "tg")
    run.wait(cd.scr_has("내일 타설 7시로 당겨요") + " && " + cd.scr_has("현장 단톡"), "1 텔레 목록 (방 · 보낸 사람 · 첫 줄)")
    run.need(pg.evaluate("tabBadge(TABS.find(t => t.k === 'tg'))") == 1, "1 텔레 배지 = 새 1")
    run.need(pg.evaluate("!!document.querySelector('#scr .xr.new')"), "1 새 말 표시")
    shot("m1_tg_list")

    # 새 받은 말 → 진동 msg 한 번
    st["msgs"]["new"]["tg"] = 3
    st["msgs"]["v"] = "m-1"
    bump(fx, "new")
    run.wait("HAPLOG.some(h => h.why === 'msg')", "1 새 받은 말 진동", 6000)
    run.need(pg.evaluate("HAPLOG.filter(h => h.why === 'msg').length") == 1, "1 새 받은 말 진동 한 번")

    # 가운데 = 전문 → seen
    run.key("Enter", 500)
    run.wait(cd.scr_has("자재 반입은 6시 반") + " && " + cd.scr_has("세션에 넘기기"), "1 전문 · 세션에 넘기기")
    seen = [body(r) for r in run.posts("/api/msgs/seen")]
    run.need(seen == [{"ids": ["tg-3"]}], "1 POST /api/msgs/seen %r" % seen)
    shot("m2_tg_open")
    run.key("ArrowLeft", 400)

    # 길게 = 고르기 (둘) → 「2 개 세션에 넘기기」
    run.key("h", 400)
    run.key("ArrowDown", 250)
    run.key("h", 400)
    run.wait(cd.scr_has("2 개 세션에 넘기기"), "1 둘 고름 → 넘기기 줄 %r" % pg.evaluate("JSON.stringify([msgSt('tg').sel, [...MSG.pick.keys()], cur().v])"))
    shot("m3_tg_pick")
    for _ in range(4):
        run.key("ArrowUp", 150)
    run.key("Enter", 400)
    run.wait(cd.scr_has("어느 세션에 넘길까"), "1 넘기기 → 세션 고르기")
    shot("m4_hand_sess")
    run.key("Enter", 400)
    run.wait(cd.scr_has("세션 다시 고르기"), "1 넘기기 줄")
    to = pg.evaluate("cur().sid")
    run.hold("l", 1300)
    voice = fx["POST /api/voice"]["text"]
    run.wait(cd.scr_has(voice), "1 L1 = 한마디", 8000)
    run.need(pg.evaluate("cur().v") == "hand", "1 L1 뒤에도 넘기기 화면")
    shot("m5_hand_go")
    run.hold("Enter", 300)
    pg.wait_for_timeout(300)
    run.need(not run.posts("/api/msgs/hand"), "1 짧게 = 안 넘김")
    run.hold("Enter", HOLD_OK)
    pg.wait_for_timeout(600)
    h = [body(r) for r in run.posts("/api/msgs/hand")]
    run.need(len(h) == 1 and nocid(h[0]) == {"ids": ["tg-3", "tg-2"], "sid": to, "text": voice} and len(h[0].get("cid") or "") >= 6,
             "1 POST /api/msgs/hand %r" % h)
    run.wait("!" + cd.scr_has("개 세션에 넘기기"), "1 넘긴 뒤 고른 것 풀림")

    # 메일 칸: 제목 · 긴 글 내리기
    go_tab(run, "mail")
    run.wait(cd.scr_has("외장 판넬 견적"), "1 메일 목록 (제목)")
    run.key("Enter", 500)
    run.wait(cd.scr_has("견적.xlsx"), "1 메일 전문 · 첨부 이름")
    s0 = pg.evaluate("cur().scroll || 0")
    run.key("ArrowDown", 250)
    run.need(pg.evaluate("cur().scroll || 0") > s0, "1 긴 메일 = 휠로 내림")
    shot("m6_mail_open")
    run.key("ArrowLeft", 400)

    # 2 보낼 준비: 새 draft → 그 세션 채널 진동 (ch3 × 2) → 세션 칸 아래 줄 → 보내기 1.5 초
    st["drafts"] = [copy.deepcopy(DRAFT)]
    st["msgs"]["v"] = "m-2"
    bump(fx, "draft")
    run.wait("HAPLOG.some(h => h.why === 'draft' && h.name === 'ch3' && h.rep === 2)", "2 보낼 준비 = 채널 진동 ch3 × 2", 6000)
    go_tab(run, "tg")
    run.wait(cd.scr_has("보낼 준비 · 현장 단톡"), "2 텔레 칸 맨 위 보낼 준비")
    shot("m7_draft_card")
    run.key("Tab", 600)
    for _ in range(4):
        if pg.evaluate("tabNow().sid") == B:
            break
        run.key("ArrowRight", 500)
    run.wait("(document.querySelector('#scr .hvobx') || {innerText: ''}).innerText.includes('보낼 준비')", "2 세션 칸 아래 보낼 준비 줄")
    for _ in range(12):
        if pg.evaluate("!!document.querySelector('#scr .hvobx.sel')"):
            break
        run.key("ArrowDown", 150)
    run.key("Enter", 500)
    run.wait(cd.scr_has("네, 7시로 맞추겠습니다.") + " && " + cd.scr_has("1.5초 길게"), "2 보낼 준비 열림 (받는 사람 · 전문)")
    shot("m8_draft_open")
    run.hold("Enter", 900)
    pg.wait_for_timeout(300)
    run.need(not run.posts("/api/drafts/send"), "2 0.9 초 = 안 보냄")
    fx["POST /api/drafts/send"] = {"ok": False, "error": "텔레 연결이 꺼져 있어요"}
    run.hold("Enter", HOLD_RED)
    run.wait(cd.scr_has("텔레 연결이 꺼져 있어요"), "2 실패 = 한 줄")
    shot("m9_draft_fail")
    fx["POST /api/drafts/send"] = {"ok": True, "error": None}
    run.hold("Enter", HOLD_RED)
    pg.wait_for_timeout(600)
    sd = [body(r) for r in run.posts("/api/drafts/send")]
    run.need(len(sd) == 2 and all(x.get("id") == "d-1" and len(x.get("cid") or "") >= 6 for x in sd) and sd[0]["cid"] != sd[1]["cid"],
             "2 POST /api/drafts/send %r" % sd)
    run.need(pg.evaluate("cur().v") != "dsend", "2 보낸 뒤 닫힘")
    st["drafts"] = [dict(DRAFT, id="d-2", text="두 번째 답")]
    bump(fx, "draft2")
    run.wait("HAPLOG.filter(h => h.why === 'draft').length === 2", "2 두 번째 보낼 준비 진동", 6000)
    pg.evaluate("dOpen('d-2')")
    run.key("ArrowDown", 250)
    run.hold("Enter", HOLD_OK)
    pg.wait_for_timeout(500)
    run.need([body(r) for r in run.posts("/api/drafts/drop")] == [{"id": "d-2"}], "2 버리기 0.7 초 → POST /api/drafts/drop")
    st["drafts"] = []
    bump(fx, "nodraft")

    # 3 녹음: 둘 고르기 (길게) → 넘기기 → POST /api/recs/hand (이름 없는 카드 = 시각 · 길이)
    go_tab(run, "rec")
    run.wait(cd.scr_has("1:35"), "3 이름 없는 녹음 = 시각 · 길이")
    run.need(pg.evaluate("homeItems().filter(x => x.rec).length") == 2, "3 녹음 둘")
    for _ in range(4):
        it = pg.evaluate("(() => { const L = homeItems(); return stack[0].sel === L.findIndex(x => x.rec) ? 1 : 0 })()")
        if it:
            break
        run.key("ArrowUp", 200)                          # 들어오면 「새 녹음」 단추 (01/02) → 첫 카드로 올라감
    run.key("h", 400)
    run.key("ArrowDown", 250)
    run.key("h", 400)
    run.wait(cd.scr_has("2 개 세션에 넘기기"), "3 녹음 둘 고름")
    shot("m10_rec_pick")
    run.key("ArrowUp", 200)
    run.key("ArrowUp", 200)
    run.key("ArrowUp", 200)
    run.key("Enter", 400)
    run.wait(cd.scr_has("어느 세션에 넘길까"), "3 넘기기 화면")
    run.key("Enter", 400)
    to = pg.evaluate("cur().sid")
    run.hold("Enter", HOLD_OK)
    pg.wait_for_timeout(600)
    rh = [body(r) for r in run.posts("/api/recs/hand")]
    run.need(len(rh) == 1 and sorted(rh[0].get("ids") or []) == sorted([st["recs"][0]["id"], REC2["id"]]) and rh[0].get("sid") == to and "text" not in rh[0],
             "3 POST /api/recs/hand %r" % rh)

    # 4 사진: 두 장 찍기 → 갤러리 길게 = 여러 장 → 둘 → 길게 = 넘기기 → /api/photo (sid 없음) × 2 → /api/gal/hand
    go_tab(run, "cam")
    run.key("Enter", 600)
    run.wait("(() => { const v = document.querySelector('#camLayer video'); return v && v.videoWidth > 0 })()", "4 가짜 카메라", 8000)
    run.key("Enter", 900)
    run.key("Enter", 900)
    run.wait("GAL.list.length >= 2", "4 사진 두 장")
    go_tab(run, "gal")
    run.key("Enter", 400)
    run.wait("document.querySelectorAll('#scr .galgrid img').length >= 2", "4 갤러리")
    run.key("h", 400)
    run.key("ArrowRight", 300)
    run.key("Enter", 300)
    run.wait(cd.scr_has("2장 고름"), "4 두 장 고름")
    shot("m11_gal_pick")
    run.key("h", 500)
    run.wait(cd.scr_has("어느 세션에 넘길까"), "4 넘기기 화면")
    run.key("Enter", 400)
    to = pg.evaluate("cur().sid")
    run.hold("Enter", HOLD_OK)
    run.wait("!" + cd.scr_has("올리는 중"), "4 올리기 끝", 8000)
    pg.wait_for_timeout(800)
    up = [r for r in run.reqs if r["method"] == "POST" and urllib.parse.urlsplit(r["url"]).path == "/api/photo"]
    gh = [body(r) for r in run.posts("/api/gal/hand")]
    run.need(len(up) == 2 and all("sid=" not in r["url"] for r in up), "4 POST /api/photo (sid 없음) 두 번 %r" % [r["url"] for r in up])
    run.need(len(gh) == 1 and sorted(gh[0].get("ids") or []) == ["261219_100001", "261219_100002"] and gh[0].get("sid") == to,
             "4 POST /api/gal/hand %r" % gh)

    # msgs 없는 뇌 (404): 칸은 있어도 안 깨짐 · 한 줄
    fx["_msgs404"] = True
    pg.evaluate("MSG.list = {}; MSG.v = {}; MSG.err = {}")
    go_tab(run, "tg")
    run.wait(cd.scr_has("PC 판이 낮아 받은 말을 못 줘요"), "404 = 한 줄 안내")
    fx["_msgs404"] = False

    # 5 끊김: 10 초 넘게 → link_lost 한 번 · 아이콘 끊김 → 다시 붙음 → link_back
    run.offline = True
    pg.route("**/api/state*", lambda r: r.abort())
    run.wait("HAPLOG.some(h => h.name === 'link_lost')", "5 끊김 10 초 → link_lost", 16000)
    run.wait("!!document.querySelector('#scr .hvsb .nb[data-brain=off]')", "5 뇌 아이콘 = 끊김")
    shot("m12_link_off")
    pg.wait_for_timeout(2500)
    run.need(pg.evaluate("HAPLOG.filter(h => h.name === 'link_lost').length") == 1, "5 link_lost 한 번만")
    pg.unroute("**/api/state*")
    run.wait("HAPLOG.some(h => h.name === 'link_back')", "5 다시 붙음 → link_back", 8000)
    run.wait("!!document.querySelector('#scr .hvsb .nb[data-brain=on]')", "5 뇌 아이콘 = 붙음")
    run.offline = False

    # 1.6.1 연결 전 (msgs 없음): 칸은 보이고 누르면 웹앱 그 연결 시트 → 닫으면 기기로
    fx["GET /api/state"].pop("msgs", None)
    fx["GET /api/state"].pop("drafts", None)
    pg.goto(run.base + "/device?chat=1")
    run.wait(cd.scr_has("Hermes 디자인"), "연결 전: 다시 엶")
    run.need(pg.evaluate("TABS.slice(-3).map(t => t.k).join()") == "tg,mail,set", "연결 전 칸 = 설정 바로 앞")
    for k, word in (("mail", "메일"), ("tg", "텔레그램")):
        go_tab(run, k)
        run.wait(cd.scr_has("연결 화면 열기") + " && " + cd.scr_has("여기에 와요"), "연결 전 안내 " + k)
        shot("m9_off_" + k)
        run.key("Enter", 300)
        try:
            pg.wait_for_url("**/#" + k, timeout=5000)
            pg.locator("[data-slot=sheet-title]", has_text=word).wait_for(timeout=5000)
            pg.wait_for_timeout(500)
            pg.screenshot(path=str(run.out / ("%s_m9_sheet_%s.png" % (run.size, k))))
            pg.get_by_role("button", name="닫기").last.click()
            pg.wait_for_url("**/device*", timeout=5000)
        except Exception as e:
            run.need(False, "연결 시트 %s: %s" % (k, str(e).splitlines()[0][:120]))
        run.wait(cd.scr_has("Hermes 디자인") + " || " + cd.scr_has("연결 화면 열기"), "기기로 돌아옴 " + k)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("--sizes", default="phone390,pc")
    ap.add_argument("--serve", action="store_true", help="보기용 예시 가짜 뇌만 띄움")
    a = ap.parse_args(argv)
    fx0 = cd.fixtures(cd.ROOT / "tests" / "fixtures" / "web_fake.json", cd.DEV_FX)
    if a.serve:
        fx = copy.deepcopy(fx0)
        st = msgs_state(fx)
        st["drafts"] = [copy.deepcopy(DRAFT)]
        fx["GET /api/msgs"] = MSGS["tg"] + MSGS["mail"]      # 가짜 뇌는 src 를 안 봄 (보기용)
        srv, base = cd.serve(fx, Path(cw.webapp.WEB_DIR))
        print("보기용 예시 (텔레 · 메일 · 보낼 준비 · 녹음):", base + "/device", " · Ctrl+C = 끝")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            srv.shutdown()
        return 0
    if not a.out:
        ap.error("--out 이 필요해요")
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
                run.base, run.log, run.offline, run.out, run.size = base, srv.log, False, out, size

                def con(m, e=errs, run=run):
                    if m.type not in ("error", "warning") or m.text.startswith(cd.KNOWN_WARN) or cd.known_fail(m):
                        return
                    if m.text.startswith("Failed to load resource") and ("404" in m.text and fx.get("_msgs404") is not None or run.offline):
                        return                           # 일부러 낸 404 · 끊김
                    e.append("console %s: %s" % (m.type, m.text))
                pg.on("console", con)
                pg.on("pageerror", lambda x, e=errs: e.append("pageerror: %s" % x))
                srv.log.clear()

                def shot(tag, pg=pg, size=size):
                    pg.locator("#p2-devbox").screenshot(path=str(out / ("%s_%s.png" % (size, tag))))
                try:
                    check_msgs(pg, fx, run, shot, size != "pc")
                except Exception as e:
                    run.bad.append("멈춤: %s" % str(e).splitlines()[0][:200])
                csp = pg.evaluate("window.__csp") or []
                ctx.close()
                n = len(run.bad) + len(csp) + len(errs)
                total += n
                print("%-8s 틀림 %d · CSP %d · 오류 %d" % (size, len(run.bad), len(csp), len(errs)))
                for x in (run.bad + csp + errs)[:30]:
                    print("    ", x[:240])
            b.close()
    finally:
        srv.shutdown()
    print("합계: 문제 %d 건" % total)
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
