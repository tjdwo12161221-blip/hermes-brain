"""가상 기기 화면 (/device) 누르기 검사 (개발용, 윈도우 파이썬 + Playwright): tools/check_web.py 와 같은 가짜 뇌 위에
1.3 약속 머리말 (CSP · COOP/COEP/CORP) 로 띄우고 바깥 화면 (React) 과 기기 (device.js) 를 실제로 눌러 봄. 창은 안 띄움 (headless,
가짜 카메라 · 마이크).

  py tools/check_web_device.py --out <캡처 폴더> [--sizes pc,phone,small] [--schemes light,dark] [--compare <옛 hermes/web 폴더>]

가짜 자료 = tests/fixtures/web_fake.json (공용 약속) 위에 web-src/dev/device_fake.json 을 덮어씀. 가짜 뇌 포트 = 47660~47669.
보는 것: 칸 = 세션들 + 앱 칸 (새 세션 칸 없음, 처음 = 첫 세션) · crossOriginIsolated · 세션 탭 ↔ 기기 칸 (양쪽으로) · 대화
(GET /api/session, X-Hermes-Web: 1) · 글 보내기 (Enter · Shift+Enter · 3 초 막대 → POST /api/tell) · 글 칸 키가 기기로 안 감 ·
기기 L 짧게 → 글 칸 · 전환 → 앱 칸 (옆 칸은 마지막 세션 그대로) · 녹음 칸 (카드 목록 → 카드 → L 길게 한마디 → POST /api/voice →
넘기기 화면 → 길게 = POST /api/recs/hand · 회의 녹음 시작 · 끝 → /api/meet/*) · 세션 칸에서 L 길게 → /api/voice → /api/tell · 게임 칸
(별 받기 · 롬 칸 → 해 보기 → 메뉴로 나가기) · 카메라 칸 (찍기 → 갤러리) · 갤러리 (사진 → 세션으로 보내기 → POST /api/photo?sid=) ·
허락 물음 카드 (취소 → 안 보냄, 거부 → POST /api/answer) · 질문 칩 · 다음 후보 칩 (→ POST /api/tell) · 폰 = 기기 위 · 옆 칸 아래 ·
가로 스크롤 없음 · 누를 곳 44 px · CSP 위반 · 콘솔 오류 · 페이지 오류 0.
--compare = 기기 상자 그림을 옛 빌드와 비교 (그림 차이 비율). 하나라도 틀리면 종료 코드 1.
"""
import argparse
import copy
import io
import json
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_web as cw  # noqa: E402

ROOT = cw.ROOT
DEV_FX = ROOT / "web-src" / "dev" / "device_fake.json"
TAB = '[role="tab"][data-sid="%s"]'
# 대화 칸 맨 위 왼쪽: 세션 제목 바로 왼쪽에 그 AI 아이콘 (그림이 실제로 뜨고 · 제목과 같은 줄) (1.6.18)
HEAD_ICON = """(() => { const h = document.querySelector('[data-slot=panel-title]'), i = document.querySelector('[data-slot=panel-icon] img');
  if (!h || !i || !i.complete || !i.naturalWidth) return false;
  const a = i.getBoundingClientRect(), b = h.getBoundingClientRect();
  return a.width >= 20 && a.right <= b.left && b.left - a.right < 16 && Math.abs((a.top + a.bottom - b.top - b.bottom) / 2) < 14 })()"""
SNAP = "window.HermesDevice.snapshot()"
UNDO_S = 3.6                                         # 기기 보내기 막대 3 초 + 여유
PORTS = range(47660, 47670)
# 1.3 약속 (brain 쪽 webapp.py 와 같은 값): /device CSP · 기기 화면 · 자산 · /emu 의 격리 머리말
DEV_CSP = ("default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; script-src 'self' 'wasm-unsafe-eval'; "
           "worker-src 'self' blob:; frame-ancestors 'none'")
ISO = (("Cross-Origin-Opener-Policy", "same-origin"), ("Cross-Origin-Embedder-Policy", "require-corp"),
       ("Cross-Origin-Resource-Policy", "same-origin"))
DEV_HEADERS = tuple((k, DEV_CSP if k == "Content-Security-Policy" else v) for k, v in cw.webapp.HEADERS) + ISO
ISO_PATHS = ("/device", "/web/device.js", "/web/device.css", "/web/device-ui.js", "/web/device-ui.css")
MEDIA_ARGS = ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"]
# 알고 둔 경고: 시안 2 의 마이크 받기 = ScriptProcessorNode (크롬이 「낡음」 경고만 냄, 동작은 함 · AudioWorklet 은 모듈 파일이 따로 필요)
KNOWN_WARN = ("The ScriptProcessorNode is deprecated.",)


def known_fail(m):
    """일부러 낸 뇌 오류 (파일 그리기 실패 503) 를 크롬이 「Failed to load resource」 로 찍는 것"""
    return m.text.startswith("Failed to load resource") and urllib.parse.urlsplit((m.location or {}).get("url", "")).path == "/api/view"


def fixtures(base_path, extra_path):
    fx = json.loads(Path(base_path).read_text(encoding="utf-8"))
    ex = json.loads(Path(extra_path).read_text(encoding="utf-8"))
    for k, v in ex.items():
        if isinstance(v, dict) and isinstance(fx.get(k), dict):
            fx[k] = dict(fx[k], **v)
        else:
            fx[k] = v
    return fx


def serve(fx, web_dir):
    """가짜 뇌 (47660~47669): 웹 파일 · /api (fx 값, /api/session · /api/rec 는 id 로) · /emu = 404. 머리말 = 1.3 약속.
    srv.log = 받은 POST [{path, query, ctype, body}] (Blob 본문은 브라우저 쪽 기록에 안 남아서 여기서 봄)."""
    log = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype, base):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            for k, v in base:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code, obj, base=cw.webapp.HEADERS):
            self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8", base)

        def _api(self, method):
            u = urllib.parse.urlsplit(self.path)
            if method == "POST":
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                log.append({"path": u.path, "query": urllib.parse.parse_qs(u.query), "ctype": self.headers.get("Content-Type"),
                            "web": self.headers.get("X-Hermes-Web"), "old": self.headers.get("X-Hermes"), "body": body})
            v = fx.get("%s %s" % (method, u.path))
            if u.path in ("/api/session", "/api/rec") and method == "GET":
                v = (v or {}).get(urllib.parse.parse_qs(u.query).get("id", [""])[0])
                return self._json(200, v) if v else self._json(404, {})
            if u.path in ("/api/games/rom", "/api/games/file") and method == "GET":
                return self._json(404, {})
            if u.path == "/api/view" and method == "GET":         # 답 속 파일 (1.4): path 별 응답 · status = 오류 꼴
                v = (v or {}).get(urllib.parse.parse_qs(u.query).get("path", [""])[0])
                if not isinstance(v, dict):
                    return self._json(404, {"error": "답에 없는 경로"})
                return self._json(v["status"], {"error": v.get("error", "")}) if "status" in v else self._json(200, v)
            if u.path == "/api/view/page" and method == "GET":
                return self._page(urllib.parse.parse_qs(u.query))
            if v is None:
                v = {"ok": True} if method == "POST" else {}
            self._json(200, v)

        def _page(self, q):
            """쪽 그림 (JPEG): 그 보기의 pages[n-1] 비율대로, 가로 = w. 큰 쪽 번호 · 줄 몇 개."""
            from PIL import Image, ImageDraw
            views = [v for v in (fx.get("GET /api/view") or {}).values() if isinstance(v, dict) and v.get("id") == q.get("id", [""])[0]]
            n, w = int(q.get("n", ["0"])[0] or 0), int(q.get("w", ["0"])[0] or 0)
            if not views or not 1 <= n <= len(views[0]["pages"]) or w not in (360, 720, 1080, 1440, 2160):   # viewer.py WIDTHS
                return self._json(404, {"error": "쪽 없음"})
            pg = views[0]["pages"][n - 1]
            h = round(pg["h"] * w / pg["w"])
            im = Image.new("RGB", (w, h), "white")
            d = ImageDraw.Draw(im)
            u = w / 360
            d.rectangle([12 * u, 12 * u, w - 12 * u, 40 * u], fill="#2c2c2e")
            for i in range(int((h - 80 * u) / (18 * u))):
                d.rectangle([12 * u, (60 + i * 18) * u, (w - 12 * u) * (0.6 if i % 4 == 3 else 1), (68 + i * 18) * u], fill="#d8d8dc")
            d.text((w / 2, h / 2), "%d" % n, fill="#af2748", anchor="mm", font_size=int(120 * u))
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=80)
            log.append({"path": "GET /api/view/page", "query": q, "ctype": None, "web": self.headers.get("X-Hermes-Web"), "old": None, "body": b""})
            self._send(200, buf.getvalue(), "image/jpeg", cw.webapp.HEADERS)

        def do_GET(self):
            p = urllib.parse.urlsplit(self.path).path
            if p in cw.webapp.FILES:
                name, ctype = cw.webapp.FILES[p]
                f = web_dir / name
                if not f.is_file():
                    return self._json(404, {})
                base = DEV_HEADERS if p == "/device" else cw.webapp.HEADERS + (ISO if p in ISO_PATHS else ())
                return self._send(200, f.read_bytes(), ctype, base)
            if p.startswith("/emu/"):
                return self._json(404, {}, cw.webapp.HEADERS + ISO)
            if p.startswith("/api/"):
                return self._api("GET")
            self._json(404, {})

        def do_POST(self):
            if urllib.parse.urlsplit(self.path).path.startswith("/api/"):
                return self._api("POST")
            self._json(404, {})

    for port in (*PORTS, 0):                             # 0 = 빈 번호 (WSL 거울 네트워크가 부팅 때 4096 개를 통째로 잡으면 정한 번호가 다 막힘)
        try:
            srv = type("Srv", (ThreadingHTTPServer,), {"allow_reuse_address": False})(("127.0.0.1", port), H)   # 윈도우: 나란히 돌릴 때 같은 포트를 겹쳐 잡지 않게
            break
        except OSError:
            continue
    else:
        raise SystemExit("47660~47669 포트가 다 쓰는 중")
    srv.log = log
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d" % srv.server_address[1]


class Run:
    def __init__(self, pg, name):
        self.pg, self.name, self.bad, self.reqs = pg, name, [], []
        pg.on("request", self._req)

    def _req(self, r):
        if "/api/" in r.url:
            buf = r.post_data_buffer or b""
            self.reqs.append({"method": r.method, "url": r.url, "headers": r.headers, "raw": buf,
                              "body": buf.decode("utf-8", "replace") if buf else None})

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
        return [r for r in self.reqs if r["method"] == "POST" and urllib.parse.urlsplit(r["url"]).path == path]

    def key(self, k, wait=250):
        self.pg.keyboard.press(k)
        self.pg.wait_for_timeout(wait)

    def hold(self, k, ms):
        self.pg.keyboard.down(k)
        self.pg.wait_for_timeout(ms)
        self.pg.keyboard.up(k)


def nocid(b):
    """1.5: tell · cut · 답 본문의 cid (기기가 만든 고유 글) · 옆 칸 답의 from 을 빼고 비교 (cid 가 없으면 그대로 둬서 틀리게)"""
    b = dict(b)
    if b.get("cid"):
        b.pop("cid")
    if b.get("from") == "panel":
        b.pop("from")
    return b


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


def scr_has(t):
    return "document.querySelector('#scr').innerText.includes(%s)" % json.dumps(t, ensure_ascii=False)


def tab_kind():
    return "document.querySelector('#scr').dataset.hk"


def check_page(pg, fx, run, size, shot):
    pg.set_default_timeout(8000)
    phone = size != "pc"
    sid_a, sid_b = "claude:aaa", "claude2:bbb"
    card = fx["GET /api/state"]["recs"][0]
    voice = fx["POST /api/voice"]["text"]
    pg.goto(run.base + "/device?chat=1")
    run.wait("document.querySelector('#hd-head [data-conn=on]')", "머리 「뇌 연결됨」")
    run.wait("document.querySelectorAll('#hd-side [role=tab]').length === 3", "새 세션 탭 + 세션 탭 둘 (1.4.5)")
    snap = pg.evaluate(SNAP)
    run.need(snap["current"] == sid_a and [t["id"] for t in snap["tabs"]] == [sid_a, sid_b], "다리: 처음 = 첫 세션 · 칸 목록 %r" % snap)
    run.need(snap["tabs"][1]["acct"] == "회사" and snap["tabs"][0]["kind"] == "claude", "다리: kind · acct")
    run.need(pg.locator(TAB % sid_a).get_attribute("aria-selected") == "true", "처음 = 첫 세션 탭")
    run.need(pg.locator('[role="tab"][data-sid=""]').get_attribute("aria-selected") == "false", "새 세션 탭은 안 고른 채로")
    run.need("회사" in pg.locator(TAB % sid_b).inner_text(), "탭에 계정 이름 (회사)")
    run.need(pg.locator("#hd-head").inner_text().startswith("제어 앱"), "머리 글 (1.6.4 제어 앱으로)")
    run.need(pg.evaluate("window.crossOriginIsolated") is True, "crossOriginIsolated 아님 (COOP · COEP)")
    run.wait(scr_has("Hermes 디자인"), "기기 처음 칸 = 첫 세션")
    shot("1_start")

    # 탭 → 기기 칸 · 대화 (같은 fetch 감싸기)
    pg.locator(TAB % sid_b).click()
    run.wait("window.HermesDevice.snapshot().current === %s" % json.dumps(sid_b), "탭 → 기기 칸 (설계 검토)")
    pg.locator(TAB % sid_a).click()
    run.wait("window.HermesDevice.snapshot().current === %s" % json.dumps(sid_a), "탭 → 기기 칸 (Hermes 디자인)")
    run.wait(scr_has("Hermes 디자인"), "기기 화면 제목")
    run.wait(HEAD_ICON, "대화 칸 머리 왼쪽 = AI 아이콘 (1.6.18)")
    run.wait("document.querySelector('[data-slot=message-list]').innerText.includes('버튼 색을 바꿨어요.')", "대화 목록 (굵게 표시 지움)")
    run.need(pg.locator("[data-slot=bottom-slot] [data-slot=working]").count() == 1, "일하는 중 표시")
    got = [r for r in run.reqs if "/api/session?id=claude%3Aaaa&n=20" in r["url"]]
    run.need(got and all(r["headers"].get("x-hermes-web") == "1" for r in got), "대화 요청 X-Hermes-Web: 1")

    # 글 칸: 기기 키로 안 감 · Shift+Enter 줄 바꿈 · Enter 보내기 → 3 초 막대 → /api/tell
    ta = pg.locator("[data-slot=prompt-input] textarea")
    ta.click()
    ta.press("l")
    ta.press("ArrowRight")
    run.need(pg.evaluate("!document.getElementById('kL1').dataset.down") and pg.evaluate(SNAP)["current"] == sid_a,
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
    run.need(len(tell) == 1 and nocid(json.loads(tell[0]["body"])) == {"sid": sid_a, "text": "첫 줄\n둘째 줄"}
             and tell[0]["headers"].get("x-hermes-web") == "1" and "x-hermes" not in tell[0]["headers"], "POST /api/tell %r" % tell)

    # 기기 → 탭 (Esc 로 글 칸 나간 뒤 기기 키 →) · 기기 L 짧게 → 글 칸
    ta.press("Escape")
    run.need(pg.evaluate("document.activeElement !== document.querySelector('[data-slot=prompt-input] textarea')"), "Esc = 글 칸 나감")
    run.key("ArrowRight")
    run.wait("document.querySelector('[role=tab][data-sid=\"claude2:bbb\"]').getAttribute('aria-selected') === 'true'", "기기 → 탭 (설계 검토)")
    run.key("l", 0)
    run.wait("document.activeElement === document.querySelector('[data-slot=prompt-input] textarea')", "기기 L 짧게 → 글 칸")
    run.need(ta.input_value() == "", "L 글자가 글 칸에 안 들어감")
    run.need(not run.posts("/api/voice"), "L 짧게인데 /api/voice 를 보냄")
    ta.press("Escape")

    # 전환 → 앱 칸 (녹음): 옆 칸은 마지막 세션 그대로
    run.key("Tab", 400)
    run.wait("%s === 'rec'" % tab_kind(), "전환 → 녹음 칸")
    snap = pg.evaluate(SNAP)
    run.need(snap["current"] == sid_b and [t["id"] for t in snap["tabs"]] == [sid_a, sid_b]
             and pg.locator(TAB % sid_b).get_attribute("aria-selected") == "true", "앱 칸인데 옆 칸이 바뀜 %r" % snap)
    run.wait(scr_has(card["title"]) + " && !!document.querySelector('#scr .recb')", "녹음 카드 목록 · 회의 녹음 단추")
    shot("3_rec")

    # 녹음 카드 → 상세 (GET /api/rec) → L 길게 = 한마디 → 넘기기 화면 (세션 고르기 → 0.7 초 길게) → POST /api/recs/hand (1.6)
    run.need(pg.evaluate("!!homeItems()[cur().sel].meetItem"), "들어오면 「새 녹음」 이 골라짐")
    for _ in range(8):                                  # 01/02 「새 녹음」 단추에서 첫 카드까지 올라감
        if pg.evaluate("cur().sel === homeItems().findIndex(x => x.rec)"):
            break
        run.key("ArrowUp", 200)
    run.key("Enter", 400)
    run.wait(scr_has("세션에 넘기기") + " && !" + scr_has("받아 적은 글"), "녹음 카드 상세 (세션에 넘기기 · 받아 적은 글 없음)")
    shot("4_rec_card")
    run.hold("l", 1300)
    run.wait(scr_has("어느 세션에 넘길까") + " && " + scr_has(voice), "녹음 → 넘기기 화면 (한마디)", 8000)
    v = run.posts("/api/voice")
    run.need(len(v) == 1 and v[0]["headers"].get("content-type") == "application/octet-stream" and len(v[0]["raw"]) > 3200
             and len(v[0]["raw"]) % 2 == 0 and v[0]["headers"].get("x-hermes-web") == "1",
             "POST /api/voice (octet-stream PCM16) %r" % [(r["headers"].get("content-type"), len(r["raw"])) for r in v])
    to = pg.evaluate("handSess()[0].id")
    run.key("Enter", 300)
    run.wait(scr_has("넘기기") + " && " + scr_has("세션 다시 고르기"), "넘기기 줄")
    run.hold("Enter", 1000)
    pg.wait_for_timeout(600)
    rec = [nocid(json.loads(r["body"])) for r in run.posts("/api/recs/hand")]
    run.need(rec == [{"ids": [card["id"]], "sid": to, "text": voice}] and not run.posts("/api/rec"), "POST /api/recs/hand %r" % rec)

    # 회의 녹음: 시작 → 1 초 → 끝 (조각 · 끝 신호)
    run.wait("%s === 'rec' && window.HermesDevice.snapshot().current === %s" % (tab_kind(), json.dumps(sid_b)), "녹음 칸으로 돌아옴")
    run.key("ArrowDown")                               # 1.6.5 폰 녹음 가져오기 줄을 지나
    run.key("ArrowDown")
    run.key("Enter", 1500)
    run.need(len(run.posts("/api/meet/start")) == 1, "POST /api/meet/start")
    run.wait("document.getElementById('meetBig') || document.getElementById('meetT')", "회의 녹음 화면이 바로 열림 (1.6.3)")
    shot("5_meet")
    run.key("Enter", 400)
    run.need(not run.posts("/api/meet/stop"), "회의 녹음: 짧게 누름 = 안 끝남 (1.6.3)")
    run.hold("Enter", 1700)                             # 1.6.20 끝내기 = 1.5 초 막대
    pg.wait_for_timeout(900)
    stop = [json.loads(r["body"]) for r in run.posts("/api/meet/stop")]
    ch = run.posts("/api/meet/chunk")
    run.need(stop == [{"id": fx["POST /api/meet/start"]["id"]}], "POST /api/meet/stop %r" % stop)
    run.need(ch and all(r["headers"].get("content-type") == "application/octet-stream" and len(r["raw"]) % 2 == 0 for r in ch)
             and "seq=0" in ch[0]["url"], "POST /api/meet/chunk %r" % [(r["url"].split("?")[-1], len(r["raw"])) for r in ch])

    # 세션 칸에서 L 길게 = 그 세션에 말하기 (/api/voice → 3 초 → /api/tell)
    run.key("Tab", 400)
    run.wait("window.HermesDevice.snapshot().current === %s && %s" % (json.dumps(sid_b), scr_has("설계 검토")), "전환 → 마지막 세션 칸")
    run.hold("l", 1300)
    run.wait("!!document.querySelector('[data-slot=pending-bar]')", "말하기 → 보내기 막대", 8000)
    pg.wait_for_timeout(UNDO_S * 1000)
    tell = [nocid(json.loads(r["body"])) for r in run.posts("/api/tell")]
    run.need(len(tell) == 2 and tell[1] == {"sid": sid_b, "text": voice}, "말하기 → POST /api/tell %r" % tell)

    # 게임 칸: 별 받기 + 롬 → 별 받기 해 보기 → 메뉴 (Esc) → 나가기 (x)
    run.key("Tab", 400)
    run.key("ArrowRight", 600)
    run.wait("%s === 'game' && %s && %s" % (tab_kind(), scr_has("Test Quest"), "document.querySelectorAll('#scr .sgrid .gi').length === 4"),
             "게임 칸 (발표 리모컨 · 상태판 · 롬 하나 · 별 받기)")
    run.need(pg.evaluate("document.querySelector('#scr .gi.sel .sl').innerText") == "발표 리모컨", "처음 고른 칸 = 첫 칸")
    shot("6_game")
    for _ in range(3):
        run.key("ArrowDown", 250)
    run.wait("(document.querySelector('#scr .gi.sel .sl') || {}).innerText === '별 받기'", "별 받기 고름")
    run.key("Enter", 600)
    run.wait("!!document.querySelector('#scr .gm canvas')", "별 받기 시작")
    for _ in range(3):
        run.key("x", 120)
    pg.wait_for_timeout(1300)                        # #dev 돌림 transition 1.2 초
    # 눕힌 기기 (L1 귀 포함, 안 보이는 누름 자리 l1hit 빼고) 가 가로로 넘치지 않고 상자 가운데에 있음
    g = pg.evaluate("""() => { const d = document.getElementById("dev"), b = document.getElementById("p2-devbox").getBoundingClientRect();
        let x0 = 1e9, x1 = -1e9; for (const e of [d, ...d.children]) { if (e.classList.contains("l1hit")) continue; const r = e.getBoundingClientRect(); if (r.width) { x0 = Math.min(x0, r.left); x1 = Math.max(x1, r.right) } }
        return { x0, x1, b0: b.left, b1: b.right, sw: document.documentElement.scrollWidth, iw: innerWidth } }""")
    run.need(g["sw"] <= g["iw"] and g["x0"] >= g["b0"] - 1 and g["x1"] <= g["b1"] + 1
             and abs((g["x0"] + g["x1"]) / 2 - (g["b0"] + g["b1"]) / 2) < 3, "눕힌 기기 자리 %r" % g)
    shot("7_game_play")
    run.key("Escape", 300)
    run.key("x", 600)
    run.wait("!document.querySelector('#scr .gm') && %s === 'game'" % tab_kind(), "메뉴 → 나가기 → 게임 칸")

    # 카메라 칸: 켜기 → 가짜 카메라 → 찍기 → 갤러리에 저장
    run.key("ArrowRight", 600)
    run.wait("%s === 'cam'" % tab_kind(), "카메라 칸")
    run.key("Enter", 600)
    run.wait("(() => { const v = document.querySelector('#camLayer video'); return v && v.videoWidth > 0 })()", "가짜 카메라 화면", 8000)
    run.key("Enter", 900)
    run.wait("(() => { const i = document.querySelector('#scr .camlast'); return i && i.src.startsWith('blob:') })()", "찍은 사진 (갤러리 썸네일)")
    shot("8_cam")

    # 갤러리 칸 (사진 하나) → 크게 → 메뉴 → 세션으로 보내기 → 세션 고르기 → POST /api/photo?sid=
    run.key("ArrowRight", 800)
    run.need(not pg.evaluate("document.querySelectorAll('#scr .galgrid').length"), "갤러리 첫 화면 = 「열기」 (사진은 들어가야)")
    run.key("Enter", 400)
    run.wait("document.querySelectorAll('#scr .galgrid img').length === 1 && " + scr_has("갤러리"), "갤러리 (사진 한 장)")
    shot("9_gal")
    run.key("Enter", 400)
    run.key("Enter", 400)
    run.wait(scr_has("세션으로 보내기") + " && !" + scr_has("뮤즈") + " && !" + scr_has("폰으로"), "사진 메뉴 (세션으로 보내기 · 지우기)")
    run.key("Enter", 400)
    run.wait(scr_has("어느 세션에 보낼까") + " && !" + scr_has("새 세션"), "세션 고르기 (새 세션 줄 없음)")
    shot("10_photo_send")
    run.hold("Enter", 850)                              # 1.6.20 한 장도 0.7 초 길게
    pg.wait_for_timeout(1300)
    ph = [r for r in run.log if r["path"] == "/api/photo"]
    run.need(len(ph) == 1 and ph[0]["query"].get("sid") == [sid_a] and ph[0]["ctype"] == "image/jpeg" and ph[0]["body"][:2] == b"\xff\xd8"
             and ph[0]["web"] == "1" and ph[0]["old"] is None,
             "POST /api/photo?sid= %r" % [(r["query"], r["ctype"], len(r["body"])) for r in ph])
    run.wait("!" + scr_has("세션으로 보내기"), "보낸 뒤 사진 메뉴 닫힘")

    # 허락 물음 (confirmation 꼴): 가짜 뇌가 세션 하나에 perm 을 붙임 → 카드 · 기기 선택지 → 취소 (안 보냄) → 거부 (보냄)
    p = brain_asks(fx, "perm")
    pg.locator(TAB % p["sid"]).click()
    run.wait("!!document.querySelector('[data-slot=prompt-card]')", "허락 카드")
    card_el = pg.locator("[data-slot=prompt-card]")
    txt = card_el.inner_text() if card_el.count() else ""
    run.need("Bash 허락 요청" in txt and "npm run build" in txt and "빌드가 되는지 확인" in txt, "허락 카드 글 %r" % txt)
    opts = dict((int(b.get_attribute("data-option")), b.inner_text().strip()) for b in card_el.locator("button[data-option]").all())
    run.need([opts.get(i) for i in range(3)] == ["허용", "항상 허용 · Bash", "거부"], "허락 단추 %r" % opts)
    run.need(card_el.locator("button").last.get_attribute("data-option") == "0", "confirmation 꼴: 허용 단추가 끝")
    if phone:
        run.need(not small_targets(pg), "허락 카드 44 px %r" % small_targets(pg))
    run.need(pg.locator("#scr .hvopts").count() == 1, "기기 화면에도 선택지")
    shot("11_perm")
    ta.fill("지금 말고")
    ta.press("Enter")
    pg.wait_for_timeout(300)
    run.need(ta.input_value() == "지금 말고" and not pg.evaluate(SNAP)["pending"], "허락 기다릴 땐 글을 안 보냄 (글 남김)")
    ta.fill("")
    card_el.locator('button[data-option="0"]').click()
    run.wait("!!document.querySelector('[data-slot=pending-bar]') && !document.querySelector('[data-slot=prompt-card]')", "허용 → 막대")
    pg.locator("[data-slot=pending-bar] button").click()
    run.wait("!!document.querySelector('[data-slot=prompt-card]') && !document.querySelector('[data-slot=pending-bar]')", "취소 → 카드 다시")
    pg.wait_for_timeout(UNDO_S * 1000)
    run.need(not run.posts("/api/answer"), "취소했는데 /api/answer 를 보냄")
    pg.locator("[data-slot=prompt-card] button", has_text="거부").click()
    pg.wait_for_timeout(UNDO_S * 1000)
    ans = run.posts("/api/answer")
    run.need(len(ans) == 1 and nocid(json.loads(ans[0]["body"])) == {"id": p["req"]["id"], "behavior": "deny", "always": False},
             "POST /api/answer %r" % ans)

    # 질문 (ask) = Item + 선택지 칩
    q = brain_asks(fx, "ask")
    run.wait("document.querySelector('[data-slot=prompt-card][data-kind=ask]')", "질문 카드")
    ask_chip = "[data-slot=prompt-card][data-kind=ask] [data-slot=ask-options] button"
    chips = lambda: [c.inner_text().strip().split("\n")[0] for c in pg.locator(ask_chip).all()]
    q0, q1 = q["req"]["questions"]
    run.need(chips() == [o["label"] for o in q0["options"]], "질문 칩 %r" % chips())
    run.need(q0["q"] in pg.locator("[data-slot=prompt-card][data-kind=ask]").inner_text(), "질문 글")
    shot("12_ask")
    # 질문 둘 (1.4 뇌 꼴): 하나 고르면 다음 질문 · 여러 고르기 = ☐ 칩 + 「다 골랐어」 → 다 답하면 /api/answer {id, answers} 한 번
    pg.locator(ask_chip, has_text=q0["options"][1]["label"]).click()
    run.wait("document.querySelector('[data-slot=prompt-card][data-kind=ask]').innerText.includes('2/2')", "다음 질문 (2/2)")
    run.need(chips() == ["☐ " + o["label"] for o in q1["options"]] + ["하나 이상 골라 주세요"], "여러 고르기 칩 %r" % chips())
    run.need(not run.posts("/api/answer")[1:], "질문 하나 남았는데 보냄")
    pg.locator(ask_chip, has_text="☐ " + q1["options"][0]["label"]).click()
    pg.locator(ask_chip, has_text="☐ " + q1["options"][2]["label"]).click()
    run.wait("[...document.querySelectorAll('%s')].some(c => c.innerText.includes('다 골랐어 (2)'))" % ask_chip, "☑ 둘")
    pg.locator(ask_chip, has_text="다 골랐어").click()
    run.wait("!!document.querySelector(\"[data-slot=prompt-card][data-review='1']\")", "고른 답 확인 카드 (1.6.15)")
    shot("12_review")
    pg.wait_for_timeout(700)                             # 두 번 누름 막기 0.6 초
    run.need(not run.posts("/api/answer")[1:], "확인 전에 보냄")
    pg.locator("[data-slot=prompt-card][data-review='1'] button", has_text="보내기").click()
    pg.wait_for_timeout(UNDO_S * 1000)
    ans = run.posts("/api/answer")
    want = {"id": q["req"]["id"], "answers": {q0["q"]: q0["options"][1]["label"], q1["q"]: "%s, %s" % (q1["options"][0]["label"], q1["options"][2]["label"])}}
    run.need(len(ans) == 2 and nocid(json.loads(ans[1]["body"])) == want, "객관식 → POST /api/answer %r" % ans[1:])

    # 다음 후보 (next) = 글 칸 위 suggestion 칩 → 고르면 그 글을 보냄 (/api/tell)
    n = brain_asks(fx, "next", state="done")
    pg.locator(TAB % n["sid"]).click()
    run.wait("document.querySelectorAll('[data-slot=prompt-card][data-kind=next] [data-slot=suggestion]').length === %d" % len(n["req"]["options"]), "다음 후보 칩")
    if phone:
        run.need(not small_targets(pg), "다음 후보 칩 44 px %r" % small_targets(pg))
    shot("13_next")
    pick = n["req"]["options"][1]
    pg.locator("[data-slot=prompt-card][data-kind=next] [data-slot=suggestion]", has_text=pick).click()
    pg.wait_for_timeout(UNDO_S * 1000)
    tell = [json.loads(r["body"]) for r in run.posts("/api/tell")]
    run.need(len(tell) == 3 and tell[2].get("sid") == n["sid"] and tell[2].get("text") == pick, "다음 후보 → POST /api/tell %r" % tell)

    # 답 속 파일 (1.4): 가짜 뇌 답에 경로 둘 → 기기 화면 파일 줄 · 옆 칸 파일 줄 (shadcn Item)
    doc = fx["doc"]
    views = {k: v for k, v in fx["GET /api/view"].items() if isinstance(v, dict)}
    pdf_path, html_path = list(views)
    st = fx["GET /api/state"]
    for x in st["sessions"]:
        if x["id"] == doc["sid"]:
            x.update(state="done", text=doc["answer"], note="", ask="보고서 만들어 줘")
            x.pop("req", None)
    fx["GET /api/session"][doc["sid"]]["feed"] = [{"me": "보고서 만들어 줘", "items": [{"t": doc["answer"], "final": True}]}]
    st["v"] = "fake-doc"
    run.wait("document.querySelectorAll('#scr .hvfile').length === 2 && document.querySelectorAll('[data-slot=file-item]').length === 2",
             "파일 줄 둘 (기기 · 옆 칸)", 8000)
    names = pg.evaluate("[...document.querySelectorAll('#scr .hvfile span')].map(e => e.innerText)")
    run.need(names == ["외벽 검토 (최종).pdf", "site.html"], "기기 파일 줄 이름 %r" % names)
    # 기기 키: 맨 아래에서 ↑ ↑ = 첫 파일 고르기 → 가운데 = 뷰어 (그리는 중 → 쪽 그림 720 = 화면 2 배 촘촘) → → = 다음 쪽 → 가운데 = 2 배 (더 촘촘한 그림) → 끌기 → 화면 키 = 닫기
    run.key("ArrowUp", 250)
    run.key("ArrowUp", 300)
    run.wait("(document.querySelector('#scr .hvfile.sel') || {innerText: ''}).innerText.includes('.pdf')", "파일 줄 고름")
    shot("14_doc_rows")
    run.key("Enter", 300)
    run.wait("!!document.querySelector('#scr .pdfv img.pg') && " + scr_has("1 / 3 쪽"), "뷰어 · 1 / 3 쪽", 8000)
    vq = [urllib.parse.parse_qs(urllib.parse.urlsplit(r["url"]).query) for r in run.reqs if urllib.parse.urlsplit(r["url"]).path == "/api/view"]
    run.need(vq and vq[-1].get("sid") == [doc["sid"]] and vq[-1].get("path") == [pdf_path], "GET /api/view?sid=&path= (원문 그대로) %r" % vq)
    pages = lambda: sorted((r["query"]["n"][0], r["query"]["w"][0]) for r in run.log if r["path"] == "GET /api/view/page")
    run.wait("document.querySelector('[data-slot=file-item][data-kind=pdf]').innerText.includes('1 / 3')", "옆 칸 파일 줄 = 기기 쪽")
    pg.wait_for_timeout(400)
    # 쪽 그림 = 화면 점보다 촘촘 (좁은 화면은 기기 그림이 작아 360 으로도 됨) · 다음 쪽도 같은 크기로 미리
    nat, dots = pg.evaluate("(() => { const e = document.querySelector('#scr .pdfv img.pg'); return [e.naturalWidth, e.getBoundingClientRect().width * devicePixelRatio] })()")
    run.need({("1", str(nat)), ("2", str(nat))} <= set(pages()) and nat >= dots - 1, "쪽 그림 %s (화면 점 %.0f) · 다음 쪽 미리 %r" % (nat, dots, pages()))
    shot("15_doc")
    run.key("ArrowRight", 400)
    run.wait(scr_has("2 / 3 쪽"), "→ = 다음 쪽")
    run.key("Enter", 600)
    run.wait("document.querySelector('#scr .pdfv img.pg') && document.querySelector('#scr .pdfv img.pg').naturalWidth > %d && " % nat + scr_has("2×"),
             "가운데 = 2 배 (더 촘촘한 쪽 그림)", 8000)
    tf = lambda: pg.evaluate("document.querySelector('#scr .pdfv img.pg').style.transform")
    a = tf()
    pg.locator("#scr .pdfv").scroll_into_view_if_needed()
    r = pg.locator("#scr .pdfv").bounding_box()
    pg.mouse.move(r["x"] + r["width"] / 2, r["y"] + r["height"] / 2)
    pg.mouse.down()
    pg.mouse.move(r["x"] + r["width"] / 2 - 60, r["y"] + r["height"] / 2 - 40, steps=6)
    pg.mouse.up()
    pg.wait_for_timeout(200)
    run.need(tf() != a, "끌어서 이동 (%s → %s)" % (a, tf()))
    shot("16_doc_zoom")
    run.key("Escape", 400)
    run.wait("!document.querySelector('#scr .pdfv') && document.querySelectorAll('#scr .hvfile').length === 2 && !%s.view" % SNAP, "화면 키 = 닫기 → 세션 칸")
    # 옆 칸 파일 줄 누름 → 큰 창 (1.4.10) · 그리기 실패 (503) = 뇌 오류 글 + 볼 곳
    pg.locator("[data-slot=file-item][data-kind=html]").click()
    run.wait("!!document.querySelector('[data-slot=doc-viewer] [data-slot=alert]')", "옆 칸 누름 → 큰 창 · 오류 Alert", 8000)
    run.need(views[html_path]["error"] in pg.locator("[data-slot=doc-viewer]").inner_text(), "큰 창에 뇌 오류 글")
    shot("17_doc_err")
    run.key("Escape", 400)
    run.wait("!document.querySelector('[data-slot=doc-viewer]')", "Esc = 큰 창 닫기")

    # 자리 · 손가락
    box = pg.evaluate("""() => { const r = id => document.getElementById(id).getBoundingClientRect();
      return { dev: r('p2-devbox'), side: r('hd-side'), keys: r('hd-keys'),
               sw: document.documentElement.scrollWidth, iw: innerWidth } }""")
    if size == "pc":
        run.need(box["dev"]["right"] <= box["side"]["left"] and box["keys"]["top"] >= box["dev"]["bottom"], "PC = 기기 왼쪽 · 옆 칸 오른쪽 · 키 안내 기기 아래")
    else:
        run.need(box["side"]["bottom"] <= box["dev"]["top"] and box["dev"]["bottom"] <= box["keys"]["top"], "폰 = 옆 칸 위 · 기기 · 키 안내 차례 (1.4.16)")
        run.need(not small_targets(pg), "44 px 안 되는 누를 곳 %r" % small_targets(pg))
    run.need(box["sw"] <= box["iw"], "가로 스크롤 (%s > %s)" % (box["sw"], box["iw"]))
    # 탭 줄 (1.6.19): 세션이 많을 때 고른 세션이 물으면 맨 앞으로 · 답하면 제자리로 → 탭 수도 고른 탭도 그대로지만 줄이 따라가야 함
    ids = ["claude:m%d" % i for i in range(9)]
    st["sessions"] += [{"id": i, "agent": "claude", "acct": "", "title": "많은 세션 %d 번" % (k + 1), "state": "done", "note": "", "text": "끝났어요.",
                        "ask": "해 줘", "age": 900 + k, "since": None, "ch": 1} for k, i in enumerate(ids)]
    for i in ids:
        fx["GET /api/session"][i] = {"id": i, "more": False, "feed": [{"me": "해 줘", "items": [{"t": "끝났어요.", "final": True}]}]}
    st["v"] = "fake-many"
    last = ids[-1]
    run.wait("document.querySelectorAll('#hd-side [role=tab]').length === 12", "세션 열한 개", 8000)
    pg.evaluate("i => window.HermesDevice.select(i)", last)
    seen = """(() => { const t = document.querySelector('[role=tab][data-sid="%s"]'), l = t && t.closest('[role=tablist]');
      if (!t || t.getAttribute('aria-selected') !== 'true') return false; const a = t.getBoundingClientRect(), b = l.getBoundingClientRect();
      return l.scrollWidth > l.clientWidth && a.left >= b.left - 1 && a.right <= b.right + 1 })()""" % last
    at = "[...document.querySelectorAll('#hd-side [role=tab]')].findIndex(t => t.dataset.sid === '%s')" % last
    run.wait(at + " === 11 && " + seen, "맨 끝 세션 고름 → 탭이 보임")
    row = next(x for x in st["sessions"] if x["id"] == last)
    row.update(state="question", req={**fx["ask"]["req"], "id": last + ":q"})
    st["v"] = "fake-many-ask"
    run.wait(at + " <= 3", "물어보는 세션 = 앞쪽 탭 (먼저 묻던 세션 다음)")
    run.wait(seen, "맨 앞으로 간 고른 탭이 보임 (1.6.19)", 2500)
    shot("18_tabs_ask")
    row.pop("req")
    row.update(state="done")
    st["v"] = "fake-many-done"
    run.wait(at + " === 11", "답한 뒤 제자리")
    run.wait(seen, "제자리로 간 고른 탭이 보임 (1.6.19)", 2500)
    other = sorted({urllib.parse.urlsplit(r["url"]).path for r in run.reqs} - set(cw_api()))
    run.need(not other, "약속 밖 /api 요청 %r" % other)


def cw_api():
    """기기 페이지가 부를 수 있는 /api (빌드의 BRAIN_API 와 같음)."""
    import build_device
    return build_device.BRAIN_API


def compare(b, old_dir, new_base, fx_base, out):
    """기기 상자 그림: 옛 빌드 ↔ 새 빌드 (같은 가짜 자료 · 같은 배경). → [(크기, 단계, 다른 점 비율)]"""
    from PIL import Image, ImageChops
    srv, old_base = serve(copy.deepcopy(fx_base), Path(old_dir))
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
    srv, base = serve(fx, Path(a.web))
    report, total = [], 0
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True, args=MEDIA_ARGS)
            for scheme in a.schemes.split(","):
                for size in a.sizes.split(","):
                    fx.clear()
                    fx.update(copy.deepcopy(fx0))
                    w, h = cw.SIZES[size]
                    ctx = b.new_context(viewport={"width": w, "height": h}, color_scheme=scheme, device_scale_factor=2,
                                        has_touch=size != "pc", is_mobile=size != "pc")
                    ctx.grant_permissions(["camera", "microphone"], origin=base)
                    ctx.add_init_script(cw.INIT)
                    pg = ctx.new_page()
                    errs = []
                    pg.on("console", lambda m, e=errs: e.append("console %s: %s" % (m.type, m.text))
                          if m.type in ("error", "warning") and not m.text.startswith(KNOWN_WARN) and not known_fail(m) else None)
                    pg.on("pageerror", lambda x, e=errs: e.append("pageerror: %s" % x))
                    run = Run(pg, "%s_%s" % (scheme, size))
                    run.base, run.log = base, srv.log
                    srv.log.clear()
                    names = []

                    def shot(tag, pg=pg, run=run, names=names):
                        n = "%s_%s.png" % (run.name, tag)
                        pg.screenshot(path=str(out / n), full_page=True)
                        names.append(n)
                    try:
                        check_page(pg, fx, run, size, shot)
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
