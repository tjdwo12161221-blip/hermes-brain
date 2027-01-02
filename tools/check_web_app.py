"""컨트롤 앱 (/) 누르며 검사 (개발용, 윈도우 파이썬 + Playwright · 창 없음).

check_web.py 는 첫 화면만 봄. 팝오버 · 대화창 · 시트는 눌러야 그려지니 여기서 하나씩 열고
(폰 QR · 계정 이름 · 빼기 · 더하기 · 제미나이 동의 · 새 세션 · 세션 탭 · 검색 · 이름 · 고르기 ·
실물 기기 짝 QR · 끊기 · 허락 · 펌웨어 · 판 · 확인 · 받아쓰기 키 (없음 · 환경 변수 · 넣음 · 확인 됨 · 안 됨) ·
게임 롬 (0 · 2 개) · 잠김 401 · 뇌 끊김)
CSP 위반 · 콘솔 오류 · 페이지 오류 · 가로 넘침 (344 · 412) · 누르는 자리 44 px 를 세고 캡처를 남김.
뇌에 간 요청은 모두 머리말 X-Hermes-Web: 1 · POST 는 JSON 인지도 봄. 하나라도 틀리면 종료 코드 1.

  py tools/check_web_app.py --out <캡처 폴더> [--schemes light,dark]

가짜 뇌 = tests/fixtures/web_fake.json (계약) + web-src/dev/web_fake_more.json (덧붙임). 실명 · 토큰 없음.
"""
import argparse
import copy
import json
import re
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_web as cw  # noqa: E402  (webapp 머리말 · 크기 · CSP 기록 스크립트)

ROOT = cw.ROOT
LOCKED = "로그인이 필요해요"
DOWN = "PC 와 끊겼어요"
CLI = "~\\hermes-brain\\bin\\hermes.exe"
KEY_RE = re.compile(r"[A-Za-z0-9._-]{20,200}")                 # 뇌 stt_key 규칙
FAKE_KEY = "FAKE_test_key_0000000000000000"                    # 가짜 (진짜 키 아님)
NO_KEY = "키 없음 — 가상 기기 말하기 · 녹음 중 자막이 안 돼요"
# 일부러 401 · 503 을 주는 장면에서만 넘기는 브라우저 기본 글
RESOURCE = re.compile(r"Failed to load resource: the server responded with a status of (401|503)")


def merge(a, b):
    """b 를 a 위에 (dict 는 안으로, 나머지는 바꿈)."""
    out = copy.deepcopy(a)
    for k, v in b.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


class Fake:
    """가짜 뇌 (상태 있음). POST 를 적어 두고 몇 가지는 상태에 반영."""

    def __init__(self):
        self.lk = threading.Lock()
        self.reset({})

    def reset(self, fx):
        with self.lk:
            fx = copy.deepcopy(fx)
            extra = fx.pop("_sessions_extra", [])
            if extra:
                fx["GET /api/web/sessions"]["sessions"] += extra
            now = time.time()
            ses = fx.get("GET /api/web/sessions", {}).get("sessions", [])
            top = max([s.get("mtime") or 0 for s in ses] or [0])
            for s in ses:                                      # 캡처가 「n 분 전」 으로 보이게 시각만 지금 쪽으로
                if s.get("mtime"):
                    s["mtime"] = now - 60 - (top - s["mtime"])
            for d in fx.get("GET /api/web/state", {}).get("devices", []):
                if d.get("seen"):
                    d["added"], d["seen"] = now - 86400, now - 600
            self.fx, self.posts, self.bad, self.mode, self.expires = fx, [], [], "ok", None
            stt = fx.get("GET /api/web/state", {}).get("stt") or {}
            self.env_key = stt.get("key") == "env"             # PC 환경 변수 키가 있는 PC 흉내 (지우면 env 로 돌아감)
            self.check = {"ok": True, "error": ""}             # stt_check 답 (장면에서 바꿈)
            self.signed = {}                                   # login_code 답에서 바꿀 칸
            self.refuse = {}                                   # {POST 이름: 오류 글} = 400
            self.rec_code, self.rec_n = 0, 0                   # 녹음 올리기 답 (0 = 보통) · 온 횟수

    @property
    def state(self):
        return self.fx["GET /api/web/state"]

    def agent(self, key):
        return next((a for a in self.state["agents"] if a["key"] == key), None)

    def post(self, name, d):
        st = self.state
        if name == "pair":
            st["devices"].append({"name": d.get("name"), "added": time.time(), "seen": None})
            r = dict(self.fx.get("POST /api/web/pair") or {}, name=d.get("name"))
            if self.expires:
                r["expires_s"] = self.expires
            return r
        if name == "phone":
            r = dict(self.fx.get("POST /api/web/phone") or {})
            if self.expires:
                r["expires_s"] = self.expires
            return r
        if name == "login_start":                              # 앱에서 클로드 로그인 (1.6.14)
            a = self.agent(d.get("key")) if d.get("key") else None
            r = copy.deepcopy(self.fx["POST /api/web/login_start"])
            r["login"].update(key=d.get("key") or "", name=(a or {}).get("name") or "계정 3")
            st["login"] = r["login"]
            return r
        if name == "login_code":
            cur, st["login"] = st.get("login"), None
            return dict(self.fx["POST /api/web/login_code"], key=(cur or {}).get("key") or "claude3", **self.signed)
        if name == "login_stop":
            st["login"] = None
            return {"ok": True}
        if name == "unpair":
            st["devices"] = [x for x in st["devices"] if x["name"] != d.get("name")]
        elif name == "gemini":
            st["gemini"]["consent"] = bool(d.get("on"))
        elif name == "agent" and self.agent(d.get("key")):
            self.agent(d["key"])["on"] = bool(d.get("on"))
        elif name == "allow_all":
            st["allow_all"] = bool(d.get("on"))
        elif name == "stt_key":
            k = d.get("key")
            if not isinstance(k, str) or (k and not KEY_RE.fullmatch(k)):
                return {"ok": False, "error": "키 모양이 아니에요"}
            st["stt"]["key"] = "set" if k else ("env" if self.env_key else "")
            return {"ok": True, "stt": copy.deepcopy(st["stt"])}  # 키 원문은 안 돌려줌
        elif name == "stt_check":
            return dict(self.check)
        elif name == "new_agent":
            st["new_agent"] = d.get("key")
        elif name == "account" and self.agent(d.get("key")):
            self.agent(d["key"])["name"] = d.get("name")
        elif name in ("pick", "rename", "color"):
            for s in self.fx["GET /api/web/sessions"]["sessions"]:
                if s["id"] == d.get("id"):
                    if name == "pick":
                        s["picked"] = bool(d.get("on"))
                    elif name == "color":
                        s["color"] = d.get("color")
                    else:
                        s["name"] = d.get("title") or ""
        return {"ok": True}

    def seen(self, name):
        with self.lk:
            for x in self.state["devices"]:
                if x["name"] == name:
                    x["seen"] = time.time()


def serve(fake, web_dir):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype, base=cw.webapp.HEADERS):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            for k, v in base:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code, obj):
            self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def _api(self, method):
            u = urllib.parse.urlsplit(self.path)
            body = {}
            if method == "POST":
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                if not (self.headers.get("Content-Type") or "").startswith("application/json"):
                    fake.bad.append("POST JSON 아님 " + u.path)
                try:
                    body = json.loads(raw or b"{}")
                except ValueError:
                    fake.bad.append("POST 본문 JSON 아님 " + u.path)
            if self.headers.get("X-Hermes-Web") != "1":
                fake.bad.append("머리말 없음 %s %s" % (method, u.path))
            with fake.lk:
                if fake.mode == "locked":
                    return self._json(401, {"error": LOCKED})
                if fake.mode == "down":
                    return self._json(503, {})
                if method == "POST" and u.path.startswith("/api/web/"):
                    name = u.path[len("/api/web/"):]
                    fake.posts.append((name, body))
                    if name in fake.refuse:                    # 장면에서 정한 실패
                        if name == "login_code":               # 코드가 틀리면 그 로그인은 끝남
                            fake.state["login"] = None
                        return self._json(400, {"error": fake.refuse[name]})
                    return self._json(200, fake.post(name, body))
                v = fake.fx.get("%s %s" % (method, u.path))
                if u.path == "/api/session" and isinstance(v, dict):
                    v = v.get(urllib.parse.parse_qs(u.query).get("id", [""])[0])
                    return self._json(200, v) if v else self._json(404, {})
                self._json(200, copy.deepcopy(v) if v is not None else ({"ok": True} if method == "POST" else {}))

        def do_GET(self):
            p = urllib.parse.urlsplit(self.path).path
            if p in cw.webapp.FILES:
                f = web_dir / cw.webapp.FILES[p][0]
                if not f.is_file():
                    return self._json(404, {})
                base = cw.webapp.DEV_HEADERS if p == "/device" else cw.webapp.HEADERS
                return self._send(200, f.read_bytes(), cw.webapp.FILES[p][1], base)
            if p.startswith("/api/"):
                return self._api("GET")
            self._json(404, {})

        def do_POST(self):
            if urllib.parse.urlsplit(self.path).path == "/api/rec/file" and fake.rec_code:
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                fake.rec_n += 1
                return self._json(fake.rec_code, {})
            if urllib.parse.urlsplit(self.path).path.startswith("/api/"):
                return self._api("POST")
            self._json(404, {})

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d" % srv.server_address[1]


# 화면 안 누르는 것 중 44 px 보다 작은 것 (보이지 않는 가장자리 · 가상 요소까지 elementFromPoint 로 잼)
TOUCH_JS = r"""(root) => {
  const sel = 'button, a[href], input:not([type=hidden]), [role=switch], [role=tab], [role=combobox], [role=menuitem], [role=option]';
  const bad = [];
  for (const el of document.querySelector(root || 'body').querySelectorAll(sel)) {
    const r0 = el.getBoundingClientRect();
    if (r0.width <= 2 || r0.height <= 2 || getComputedStyle(el).visibility === 'hidden') continue;
    if (el.closest('[inert], [aria-hidden=true]')) continue;
    el.scrollIntoView({block: 'center', inline: 'nearest'});
    const r = el.getBoundingClientRect();
    const hit = (x, y) => { const e = document.elementFromPoint(x, y); return !!e && (e === el || el.contains(e)); };
    const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    let up = 0, dn = 0, lf = 0, rt = 0;
    while (up < 30 && hit(cx, r.top - 1 - up)) up++;
    while (dn < 30 && hit(cx, r.bottom + dn)) dn++;
    while (lf < 30 && hit(r.left - 1 - lf, cy)) lf++;
    while (rt < 30 && hit(r.right + rt, cy)) rt++;
    const h = Math.round(r.height + up + dn), w = Math.round(r.width + lf + rt);
    if (h < 44 || w < 44) bad.push((el.getAttribute('aria-label') || el.textContent || el.tagName).trim().slice(0, 30) + ' ' + w + 'x' + h);
  }
  window.scrollTo(0, 0);
  return bad;
}"""


class Run:
    def __init__(self, browser, base, out, fake):
        self.b, self.base, self.out, self.fake = browser, base, out, fake
        self.report, self.fails = [], []

    def page(self, scheme, size, tag, allow=None):
        return Pg(self, scheme, size, tag, allow)

    def fail(self, where, msg):
        self.fails.append("%s: %s" % (where, msg))


class Pg:
    """한 장면 = 창 하나. 나올 때 CSP · 오류를 모아 report 에."""

    def __init__(self, run, scheme, size, tag, allow):
        self.run, self.scheme, self.size, self.tag, self.allow = run, scheme, size, tag, allow
        self.name = "%s_%s_%s" % (tag, scheme, size)
        self.shots = []

    def __enter__(self):
        w, h = cw.SIZES[self.size]
        self.ctx = self.run.b.new_context(viewport={"width": w, "height": h}, color_scheme=self.scheme, device_scale_factor=2,
                                          has_touch=self.size != "pc", is_mobile=self.size != "pc")
        self.ctx.add_init_script(cw.INIT)
        self.p = self.ctx.new_page()
        self.p.set_default_timeout(6000)
        self.errs = []

        def con(m):
            if m.type in ("error", "warning") and not (self.allow and self.allow.search(m.text)):
                self.errs.append("console %s: %s" % (m.type, m.text))
        self.p.on("console", con)
        self.p.on("pageerror", lambda x: self.errs.append("pageerror: %s" % x))
        return self

    def go(self, wait_text="Hermes 디자인"):
        self.p.goto(self.run.base + "/")
        if wait_text:
            self.p.get_by_text(wait_text).first.wait_for()
        self.p.wait_for_timeout(300)

    def shot(self, step, full=False):
        n = "%s_%s.png" % (self.name, step)
        self.p.wait_for_timeout(250)                          # 여는 움직임 (100~200 ms) 끝난 뒤
        self.p.screenshot(path=str(self.run.out / n), full_page=full)
        self.shots.append(n)

    def no_overflow(self, step):
        sw = self.p.evaluate("() => [document.documentElement.scrollWidth, window.innerWidth]")
        if sw[0] > sw[1]:
            self.run.fail(self.name, "%s 가로 넘침 %d > %d" % (step, sw[0], sw[1]))
        # 카드 · 시트 안 (overflow hidden 이라 안 보여도 포커스가 옆으로 밀 수 있음)
        inner = self.p.evaluate("""() => [...document.querySelectorAll('[data-slot=card], [data-slot=sheet-content], [data-slot=dialog-content]')]
            .filter(e => e.scrollWidth > e.clientWidth + 1).map(e => e.dataset.slot + ' ' + e.scrollWidth + '>' + e.clientWidth)""")
        if inner:
            self.run.fail(self.name, "%s 안쪽 가로 넘침: %s" % (step, ", ".join(inner)))

    def touch(self, step, root=None):
        bad = self.p.evaluate(TOUCH_JS, root)
        if bad:
            self.run.fail(self.name, "%s 44px 안 됨: %s" % (step, ", ".join(bad[:8])))

    def post(self, name, want=None, timeout=4.0):
        """가짜 뇌가 name 요청을 (want 를 포함한 본문으로) 받았나."""
        end = time.time() + timeout
        while time.time() < end:
            for n, body in list(self.run.fake.posts):
                if n == name and all(body.get(k) == v for k, v in (want or {}).items()):
                    return True
            self.p.wait_for_timeout(100)
        self.run.fail(self.name, "POST %s %s 안 옴 (온 것: %s)" % (name, want, [n for n, _ in self.run.fake.posts][-6:]))
        return False

    def __exit__(self, et, ev, tb):
        if et is not None:
            self.run.fail(self.name, "%s: %s" % (et.__name__, str(ev).splitlines()[0][:300]))
            try:
                self.p.screenshot(path=str(self.run.out / ("%s_FAIL.png" % self.name)))
            except Exception:
                pass
        try:
            csp = self.p.evaluate("window.__csp || []")
        except Exception:
            csp = ["(못 읽음)"]
        self.run.report.append({"scene": self.name, "csp": csp, "errors": self.errs, "shots": self.shots})
        self.ctx.close()
        return True                                            # 다음 장면은 계속


# ---- 장면 ----

def pc_main(r, scheme):
    with r.page(scheme, "pc", "app") as g:
        p = g.p
        g.go()
        g.no_overflow("첫 화면")
        g.shot("main", full=True)

        # 폰에서 열기 → QR (그림 · data: 주소) → 60 초 (여기선 3 초) 뒤 지움 → 다시 만들기 → 닫으면 지움
        r.fake.expires = 3
        p.get_by_role("button", name="폰에서 열기").click()
        img = p.get_by_alt_text("폰에서 열기 QR")
        img.wait_for()
        if not (img.get_attribute("src") or "").startswith("data:image/svg+xml;base64,"):
            r.fail(g.name, "폰 QR 이 data: 그림이 아님")
        g.post("phone")
        g.shot("phone_qr")
        p.get_by_text("시간이 지나 QR 을 지웠어요").wait_for(timeout=6000)
        if img.count():
            r.fail(g.name, "폰 QR 이 시간이 지나도 남음")
        g.shot("phone_qr_gone")
        r.fake.expires = None
        p.get_by_role("button", name="다시 만들기").click()
        img.wait_for()
        p.keyboard.press("Escape")
        img.wait_for(state="detached")

        # 제미나이: 켜기 → 그 줄 아래 경고 · 동의 (Confirmation) → 동의 = gemini {on, agree} + agent {key, on}
        p.get_by_role("switch", name="제미나이 켜기").click()
        ask = p.get_by_role("alertdialog", name="제미나이를 켤까요?")
        ask.get_by_text("가짜 경고 글").wait_for()
        g.shot("gemini_consent")
        ask.get_by_role("button", name="동의하고 켜기").click()
        g.post("gemini", {"on": True, "agree": True})
        g.post("agent", {"key": "gemini", "on": True})
        ask.wait_for(state="detached")
        dlg = p.get_by_role("dialog")

        # 계정 메뉴 (메인은 빼기 없음)
        p.get_by_role("button", name="클로드 코드 · 메인 메뉴").click()
        p.get_by_role("menuitem", name="이름 바꾸기").wait_for()
        if p.get_by_role("menuitem", name="빼기").count():
            r.fail(g.name, "메인 계정에 빼기가 있음")
        p.keyboard.press("Escape")
        p.get_by_role("button", name="클로드 코드 · 회사 메뉴").click()
        p.get_by_role("menuitem", name="빼기").wait_for()
        g.shot("account_menu")
        p.get_by_role("menuitem", name="이름 바꾸기").click()
        dlg.wait_for()
        dlg.get_by_label("이름").fill("회사2")
        g.shot("account_rename")
        dlg.get_by_role("button", name="저장").click()
        g.post("account", {"key": "claude2", "name": "회사2"})
        dlg.wait_for(state="detached")
        p.get_by_role("button", name="클로드 코드 · 회사2 메뉴").click()
        p.get_by_role("menuitem", name="빼기").click()
        dlg.wait_for()
        g.shot("account_remove")
        dlg.get_by_role("button", name="빼기").click()
        g.post("account_remove", {"key": "claude2"})
        dlg.wait_for(state="detached")

        # 클로드 계정 더하기 → 찾은 로그인 → 이름 → account_add {dir, name}
        p.get_by_role("button", name=re.compile("클로드 계정 더하기")).click()
        p.get_by_text(".claude-side").wait_for()
        g.shot("account_found")
        p.get_by_role("button", name="더하기", exact=True).click()
        dlg.wait_for()
        if dlg.get_by_label("이름").input_value() != "side":
            r.fail(g.name, "더하기 이름 기본값이 side 가 아님")
        g.shot("account_add")
        dlg.get_by_role("button", name="더하기").click()
        side = next(f["dir"] for f in r.fake.fx["GET /api/web/accounts"]["found"] if not f.get("added"))
        g.post("account_add", {"dir": side, "name": "side"})
        dlg.wait_for(state="detached")

        # 앱에서 로그인 (1.6.14): 다시 로그인 → 주소 · 코드 → 같은 계정 알림 → 다른 계정으로 다시 → 틀린 코드 → 다시 하기 → 됨
        def link():
            a = dlg.get_by_role("link", name=re.compile("클로드 로그인 화면 열기"))
            a.wait_for()
            if (a.get_attribute("href"), a.get_attribute("target")) != (r.fake.fx["POST /api/web/login_start"]["login"]["url"], "_blank"):
                r.fail(g.name, "로그인 주소 · 새 창이 아님")
        p.get_by_role("button", name=re.compile("회사.*메뉴")).click()
        p.get_by_role("menuitem", name="다시 로그인").click()
        g.post("login_start", {"key": "claude2"})
        link()
        g.no_overflow("로그인 창")
        g.shot("login")
        go = dlg.get_by_role("button", name="로그인", exact=True)
        if go.is_enabled():
            r.fail(g.name, "코드가 비었는데 로그인 단추가 눌림")
        r.fake.signed = {"email": "main@example.com", "plan": "max", "same": "메인"}
        dlg.get_by_label("나온 코드 붙여 넣기").fill("demo-code-1234#state")
        go.click()
        g.post("login_code", {"code": "demo-code-1234#state"})
        dlg.get_by_text("「메인」 과 같은 계정이에요").wait_for()
        g.shot("login_same")
        r.fake.signed = {}
        dlg.get_by_role("button", name="다른 계정으로 다시").click()
        link()
        r.fake.refuse["login_code"] = "코드가 안 맞아요 · 로그인 화면을 다시 열어 새 코드를 받아 주세요"
        g.allow = re.compile("Failed to load resource")          # 일부러 틀린 코드 = 400 한 번
        dlg.get_by_label("나온 코드 붙여 넣기").fill("wrong-code-1234#state")
        go.click()
        dlg.get_by_text("코드가 안 맞아요").wait_for()
        dlg.get_by_role("button", name="다시 하기").wait_for()
        g.shot("login_bad")
        r.fake.refuse.pop("login_code")
        dlg.get_by_role("button", name="다시 하기").click()
        link()
        p.reload()                                             # 클로드 화면에 다녀오는 사이 이 화면이 새로 켜짐 → 이어서
        link()
        dlg.get_by_label("나온 코드 붙여 넣기").fill("demo-code-1234#state")
        go.click()
        dlg.get_by_text("work@example.com").wait_for()
        g.shot("login_done")
        dlg.get_by_role("button", name="닫기").click()
        dlg.wait_for(state="detached")
        p.get_by_role("button", name=re.compile("클로드 계정 더하기")).click()
        p.get_by_role("button", name="새 계정 로그인").click()
        g.post("login_start", {})
        link()
        dlg.get_by_role("button", name="취소").click()
        g.post("login_stop", {})
        dlg.wait_for(state="detached")

        # 기기 「새 세션」 칸은 1.3 에서 뺌 → 고르는 줄도 없어야 함
        if p.get_by_role("combobox", name="새 세션 AI").count():
            r.fail(g.name, "새 세션 AI 고르기가 아직 보임")

        # 세션: 계정 탭 · 검색 · 이름 · 고르기
        p.get_by_role("tab", name="회사2").click()
        p.get_by_text("병원 프로그램").wait_for()
        if p.get_by_text("Hermes 디자인", exact=True).count():
            r.fail(g.name, "회사 탭에 메인 세션이 보임")
        p.get_by_role("tab", name="전체").click()
        p.get_by_role("searchbox", name="세션 검색").fill("배포")
        p.wait_for_timeout(200)
        if p.get_by_role("switch", name=re.compile("^기기에 보이기")).count() != 1:
            r.fail(g.name, "검색 「배포」 결과가 한 줄이 아님")
        g.shot("session_search")
        p.get_by_role("button", name="이름 · 숨기기: 배포 준비").click()
        dlg.wait_for()
        dlg.get_by_label("이름").fill("배포")
        g.shot("session_rename")
        dlg.get_by_role("button", name="저장").click()
        g.post("rename", {"agent": "claude", "id": "22222222-2222-4222-8222-222222222222", "title": "배포"})
        dlg.wait_for(state="detached")
        p.get_by_role("searchbox", name="세션 검색").fill("")
        p.get_by_role("switch", name="기기에 보이기: 병원 프로그램").click()
        g.post("pick", {"agent": "claude2", "id": "44444444-4444-4444-8444-444444444444", "on": True})

        # 세션 색 (1.6.28): 켠 세션만 · 로고 점 → 여섯 색
        n = p.get_by_role("button", name=re.compile(r"^색 ")).count()
        if n != 4:
            r.fail(g.name, "켠 세션마다 색 단추 %d" % n)
        p.get_by_role("button", name="색 (파랑): 배포").click()
        box = p.locator("[data-slot=popover-content]")
        box.wait_for()
        p.wait_for_timeout(250)
        if box.get_by_role("button").count() != 6 or box.locator("[aria-pressed=true]").get_attribute("aria-label") != "파랑":
            r.fail(g.name, "여섯 색 · 지금 색 표시")
        g.shot("ses_color")
        box.get_by_role("button", name="보라").click()
        g.post("color", {"agent": "claude", "id": "22222222-2222-4222-8222-222222222222", "color": "purple"})
        p.get_by_role("button", name="색 (보라): 배포").wait_for()

        # 실물 기기: 끊기 (두 번) · 더하기 → 짝 QR → 연결됨
        p.get_by_role("button", name=re.compile("^실물 기기")).click()
        sheet = p.get_by_role("dialog")
        sheet.get_by_text("책상").wait_for()
        g.shot("devices")
        sheet.get_by_role("button", name="끊기", exact=True).click()
        sheet.get_by_role("button", name="끊기 확인").click()
        g.post("unpair", {"name": "책상"})
        sheet.get_by_role("button", name="기기 더하기").click()
        sheet.locator("#a-name").fill("새 기기")
        sheet.locator("#a-pw").fill("pw-test")
        g.shot("pair_form")
        sheet.get_by_role("button", name="QR 만들기").click()
        g.post("pair", {"name": "새 기기", "ssid": "", "pw": "pw-test"})
        qr = sheet.get_by_alt_text("짝 맞추기 QR")
        qr.wait_for()
        if sheet.locator("#a-pw").count():
            r.fail(g.name, "QR 뒤에도 비밀번호 칸이 남음")
        g.shot("pair_qr")
        r.fake.seen("새 기기")
        sheet.get_by_text("연결됨 ✓").wait_for(timeout=8000)
        if qr.count():
            r.fail(g.name, "연결된 뒤에도 짝 QR 이 남음")
        g.shot("pair_done")
        p.keyboard.press("Escape")
        sheet.wait_for(state="detached")

        # 허락: 켤 때 한 번 더
        p.get_by_role("button", name=re.compile("^허락")).click()
        p.get_by_role("switch", name="다 허용").click()
        sheet.get_by_role("alertdialog", name="다 허용을 켤까요?").wait_for()
        g.shot("allow_ask")
        sheet.get_by_role("button", name="켜기", exact=True).click()
        g.post("allow_all", {"on": True})
        p.keyboard.press("Escape")
        sheet.wait_for(state="detached")

        p.get_by_role("button", name=re.compile("^펌웨어")).click()
        sheet.get_by_text("고장 기록").wait_for()
        g.shot("firmware")
        p.keyboard.press("Escape")
        sheet.wait_for(state="detached")

        p.get_by_role("button", name=re.compile("^판 · 확인")).click()
        sheet.get_by_text("와이파이가 공용 네트워크").wait_for()
        g.shot("version")
        sheet.get_by_role("button", name="다시 확인").click()
        g.post("recheck")
        p.keyboard.press("Escape")
        sheet.wait_for(state="detached")


def phone(r, scheme, size):
    with r.page(scheme, size, "app") as g:
        p = g.p
        g.go()
        g.no_overflow("첫 화면")
        g.touch("첫 화면")
        g.shot("main", full=True)
        p.get_by_role("button", name=re.compile("^실물 기기")).click()
        sheet = p.get_by_role("dialog")
        sheet.get_by_role("button", name="기기 더하기").click()
        sheet.locator("#a-name").wait_for()
        g.no_overflow("실물 기기 시트")
        g.shot("devices_sheet")
        p.keyboard.press("Escape")
        sheet.wait_for(state="detached")
        p.get_by_role("button", name="이름 · 숨기기: 설계 검토").click()
        g.no_overflow("세션 이름 대화창")
        g.shot("session_rename")
        p.keyboard.press("Escape")
        p.get_by_role("button", name="클로드 코드 · 회사 메뉴").click()
        p.get_by_role("menuitem", name="빼기").wait_for()
        p.wait_for_timeout(300)                                # 여는 움직임 (zoom-in-95) 끝난 뒤 잼
        g.touch("계정 메뉴", "[role=menu]")
        p.keyboard.press("Escape")


def more(r, scheme, size):
    """덧붙인 자료: 세션 14 개 (더 보기) · 로그인 풀림 · 새 판 · 고장 기록 · 다 허용 켜짐 · 기기 없음."""
    with r.page(scheme, size, "more") as g:
        p = g.p
        g.go()
        more_btn = p.get_by_role("button", name=re.compile(r"^더 보기 \(\d+ 개\)"))
        more_btn.wait_for()
        g.shot("main", full=True)
        g.no_overflow("첫 화면")
        more_btn.click()
        p.get_by_role("button", name="접기").wait_for()
        p.get_by_text("터미널에서 claude 로 다시 로그인").wait_for()
        p.get_by_role("button", name=re.compile("^판 · 확인")).click()
        p.get_by_role("dialog").get_by_text(CLI + " update", exact=True).wait_for()
        g.shot("version")
        p.keyboard.press("Escape")


def stt_games(r, scheme, size, case):
    """받아쓰기 키 · 게임 롬 시트. case = none (키 없음 · 롬 0 → 넣기 · 확인 됨 · 안 됨 · 지우기 · 폴더 열기) /
    env (환경 변수 키 · 롬 2) / set (넣은 키 · 롬 2)."""
    with r.page(scheme, size, "set_" + case) as g:
        p = g.p
        g.go()
        card = p.get_by_role("button", name=re.compile("^받아쓰기"))
        want = {"none": "키 없음", "env": "환경 변수 키", "set": "직접 넣은 키"}[case]
        if want not in card.inner_text():
            r.fail(g.name, "받아쓰기 카드에 %s 없음: %r" % (want, card.inner_text()))
        n = r.fake.state["games"]["n"]
        gcard = p.get_by_role("button", name=re.compile("^게임 롬"))
        if ("롬 %d 개" % n if n else "롬 없음") not in gcard.inner_text():
            r.fail(g.name, "게임 롬 카드 글이 틀림: %r" % gcard.inner_text())
        if case != "set":
            gcard.scroll_into_view_if_needed()
            g.shot("cards")

        card.click()
        sheet = p.get_by_role("dialog")
        sheet.get_by_text("말하기 · 녹음 중 자막을 제미나이로 받아 써요").wait_for()
        line = {"none": NO_KEY, "env": "PC 환경 변수 GEMINI_API_KEY 를 써요", "set": "직접 넣은 키를 써요"}[case]
        sheet.get_by_text(line).wait_for()
        if size != "pc" and sheet.locator("#stt-key").evaluate("e => e === document.activeElement"):
            r.fail(g.name, "폰에서 시트를 열자마자 키 입력칸에 포커스 (자판이 뜸)")
        if sheet.get_by_role("button", name="지우기", exact=True).count() != (case == "set"):
            r.fail(g.name, "지우기 단추는 넣은 키일 때만")
        if sheet.get_by_role("button", name="확인", exact=True).count() != (case != "none"):
            r.fail(g.name, "확인 단추는 키가 있을 때만")
        if sheet.locator("#stt-key").get_attribute("type") != "password":
            r.fail(g.name, "키 입력칸이 password 가 아님")
        g.no_overflow("받아쓰기 시트")
        if size != "pc":
            g.touch("받아쓰기 시트", "[data-slot=sheet-content]")
        g.shot("stt_" + case)

        if case == "none":
            # 모양이 틀린 키 = 뇌에 안 보내고 글
            sheet.locator("#stt-key").fill("short")
            sheet.get_by_role("button", name="저장").click()
            p.get_by_text("키 모양이 아니에요").wait_for()
            if any(nm == "stt_key" for nm, _ in r.fake.posts):
                r.fail(g.name, "모양이 틀린 키를 뇌에 보냄")
            # 넣기 → 저장 → 입력칸 비움 · 키 원문은 화면 어디에도 없음
            sheet.locator("#stt-key").fill(FAKE_KEY)
            g.shot("stt_typing")
            sheet.get_by_role("button", name="저장").click()
            g.post("stt_key", {"key": FAKE_KEY})
            sheet.get_by_text("되는지는 「확인」 으로 봐요").wait_for()
            if sheet.locator("#stt-key").input_value():
                r.fail(g.name, "저장한 뒤에도 키 입력칸이 남음")
            if FAKE_KEY in p.content():
                r.fail(g.name, "저장한 키 원문이 화면에 남음")
            # 확인 됨 · 안 됨
            sheet.get_by_role("button", name="확인", exact=True).click()
            g.post("stt_check")
            sheet.get_by_text("키가 맞아요").wait_for()
            g.shot("stt_check_ok")
            r.fake.check = {"ok": False, "error": "키가 맞지 않아요 (가짜 400)"}
            sheet.get_by_role("button", name="확인", exact=True).click()
            sheet.get_by_text("키가 맞지 않아요 (가짜 400)").wait_for()
            if sheet.get_by_text("키가 맞아요").count():
                r.fail(g.name, "안 됨 뒤에도 됨 글이 남음")
            g.no_overflow("확인 안 됨")
            g.shot("stt_check_error")
            # 지우기 (두 번) → 키 없음
            sheet.get_by_role("button", name="지우기", exact=True).click()
            sheet.get_by_role("button", name="지우기 확인").click()
            g.post("stt_key", {"key": ""})
            sheet.get_by_text(NO_KEY).wait_for()
            if sheet.get_by_text("키가 맞지 않아요").count():
                r.fail(g.name, "키를 지운 뒤에도 지난 확인 결과가 남음")
        p.keyboard.press("Escape")
        sheet.wait_for(state="detached")

        gcard.click()
        sheet.get_by_text("롬은 직접 구한 것만").wait_for()
        sheet.get_by_text(r.fake.state["games"]["dir"]).wait_for()
        sheet.get_by_text("%d 개" % n if n else "없음", exact=True).wait_for()
        g.no_overflow("게임 롬 시트")
        if size != "pc":
            g.touch("게임 롬 시트", "[data-slot=sheet-content]")
        g.shot("games_%d" % n)
        if case == "none":
            sheet.get_by_role("button", name="폴더 열기").click()
            g.post("games_open")
            sheet.get_by_text("PC 에 탐색기로 열었어요").wait_for()
        p.keyboard.press("Escape")
        sheet.wait_for(state="detached")

        # 웹앱 열쇠 (1.3.1): 다시 켜도 그대로 · 새로 만들기 = 한 번 더 묻고 key_new
        p.get_by_role("button", name=re.compile("^웹앱 열쇠")).click()
        sheet.get_by_text("PC 를 다시 켜도 그대로").wait_for()
        g.no_overflow("웹앱 열쇠 시트")
        g.shot("key")
        if case == "none":
            sheet.get_by_role("button", name="키 새로 만들기").click()
            sheet.get_by_role("alertdialog", name="키를 새로 만들까요?").wait_for()
            g.shot("key_ask")
            sheet.get_by_role("button", name="새로 만들기", exact=True).click()
            g.post("key_new")
            sheet.get_by_text("새 키로 바꿨어요", exact=False).wait_for()
        p.keyboard.press("Escape")
        sheet.wait_for(state="detached")


def top_in(p, sel, box):
    """sel 의 왼쪽이 box 안에 보이나."""
    return p.evaluate("([a, b]) => { const x = document.querySelector(a).getBoundingClientRect(), y = document.querySelector(b).getBoundingClientRect(); return x.left >= y.left - 1 && x.right <= y.right + 1 }", [sel, box])


ROUGH = {"GET /api/web/state": {"devices": [], "net": {"public": True}, "stt": {"key": ""},
                                "mail": {"on": False, "addr": "", "imap": "", "smtp": "", "error": "", "presets": {"daum": {"label": "다음", "imap": "i", "imap_port": 993, "smtp": "s", "smtp_port": 465}}},
                                "update": {"current": "1.0.0", "latest": "9.9.9", "newer": True}},
         "GET /api/web/sessions": {"sessions": []}}


def rough(r, scheme, size):
    """안 되는 때 · 빈 곳 (1.6.12): 로그인 안 된 계정 · 긴 계정 이름 여럿 · 뒤로 가기 · 지워진 QR · 메일 실패 · 빈 목록 · 5xx 녹음 · 첫 화면부터 끊김."""
    fk = r.fake
    for key, over in (("claude", {"account": {"email": None, "plan": None, "expires": None, "auth": "none", "dir": "기본"}}),
                      ("claude2", {"name": "이름이 아주 긴 회사 계정 하나"})):
        fk.agent(key).update(over)
    for i in (3, 4):
        fk.state["agents"].insert(2, dict(copy.deepcopy(fk.agent("claude2")), key="claude%d" % i, name="계정 이름 %d 번째" % i))
    fk.state["agents"].append({"key": "gone", "kind": "gone", "label": "없는 AI", "on": True, "status": "missing", "fix": "agy 가 없어요", "account": None})
    with r.page(scheme, size, "rough", allow=re.compile("Failed to load resource")) as g:
        p = g.p

        def check(ok, what):
            if not ok:
                r.fail(g.name, what)

        def see(text, what, root=None):
            try:
                (root or p).get_by_text(text).locator("visible=true").first.wait_for(timeout=2500)
            except Exception:
                r.fail(g.name, what)
        g.go("기기에 보일 세션")
        p.get_by_text("없는 AI").wait_for()
        see("로그인 필요", "로그인 안 된 계정 표시")
        check(p.get_by_role("button", name="로그인", exact=True).locator("visible=true").count() == 1, "로그인 안 된 계정 줄에 「로그인」 단추")
        check(not p.get_by_text(re.compile("claude 를 켜고")).count(), "로그인을 명령으로 시키지 않음")
        p.get_by_role("button", name="로그인", exact=True).locator("visible=true").click()      # 폰 폭에서도 창이 들어오나 (1.6.14)
        dlg = p.get_by_role("dialog")
        dlg.get_by_role("link", name=re.compile("클로드 로그인 화면 열기")).wait_for()
        g.no_overflow("로그인 창")
        g.touch("로그인 창", "[role=dialog]")
        g.shot("login")
        dlg.get_by_role("button", name="취소").click()
        dlg.wait_for(state="detached")
        see("설치 안 됨", "없는 AI = 설치 안 됨")
        see("이 PC 에서 클로드로 대화를 한 번 하면", "빈 세션 목록 = 다음 할 일")
        check(top_in(p, "[role=tab]", "[role=tablist]"), "「전체」 탭이 보임")
        g.no_overflow("첫 화면")
        g.shot("main", full=True)
        g.touch("첫 화면")
        if size == "pc":                                       # 폰용 주소가 아직 없는 PC = QR 보다 준비 순서 먼저
            fk.fx["POST /api/web/phone"] = dict(fk.fx.get("POST /api/web/phone") or {}, setup=True)
            p.get_by_role("button", name="폰에서 열기").click()
            see("처음 한 번만 준비해요", "폰 준비 순서")
            see(CLI + " phone", "폰 준비 명령")
            g.shot("phone_setup")
            p.get_by_role("button", name="SSH 포트 전달로 여는 QR 보기").click()
            p.get_by_alt_text("폰에서 열기 QR").wait_for()
            p.keyboard.press("Escape")
        dlg = p.get_by_role("dialog")
        phone_ = size != "pc"

        def pane(name):
            p.get_by_role("button", name=re.compile("^" + name)).click()
            dlg.wait_for()
            p.wait_for_timeout(300)

        def shut():
            p.keyboard.press("Escape")
            dlg.wait_for(state="detached")
        # 시트 = 뒤로 가기로 닫힘 (앱이 안 나가짐) · X 로 닫아도 뒤로 갈 자리가 안 쌓임
        n0 = p.evaluate("history.length")
        pane("판 · 확인")
        see(CLI + " update", "새 판 = 그대로 붙여 넣을 명령", dlg)
        g.shot("version")
        p.evaluate("history.back()")
        try:
            dlg.wait_for(state="detached", timeout=2500)
            check(p.get_by_text("기기에 보일 세션").count() == 1, "뒤로 = 시트만 닫힘")
        except Exception:
            r.fail(g.name, "뒤로 = 시트 닫힘")
            g.go("기기에 보일 세션")
        for _ in range(2):
            pane("판 · 확인")
            shut()
            p.wait_for_timeout(150)
        check(p.evaluate("history.length") <= n0 + 1 and p.evaluate("!(history.state && history.state.sheet)"), "닫으면 뒤로 갈 자리도 치움")
        # 실물 기기: 공용 네트워크 단추 · 와이파이 이름 못 읽음 · 지워진 QR
        fk.expires = 2
        fk.fx["POST /api/web/pair"]["ssid"] = ""
        pane("실물 기기")
        dlg.get_by_role("button", name="PC에서 윈도우 설정 열기").click()
        see("PC 화면에 설정 창을 열었어요", "단추 누른 뒤 글", dlg)
        dlg.get_by_role("button", name="기기 더하기").click()
        dlg.locator("#a-name").fill("책상")
        dlg.locator("#a-pw").fill("test-pass-1")
        dlg.get_by_role("button", name="QR 만들기").click()
        see("이 PC 의 와이파이 이름을 못 읽었어요", "와이파이 이름 없음 안내", dlg)
        g.shot("pair_nossid")
        again = dlg.get_by_role("button", name="QR 다시 만들기")
        try:
            again.wait_for(timeout=5000)
            g.shot("pair_gone")
            again.click()
            check(dlg.locator("#a-name").input_value() == "책상" and dlg.locator("#a-pw").input_value() == "", "다시 = 이름 그대로 · 비밀번호만 새로")
        except Exception:
            r.fail(g.name, "지워진 QR = 다시 만들기")
        if phone_:
            g.touch("실물 기기", "[data-slot=sheet-content]")
        shut()
        # 메일: 실패 까닭이 폼에 남음 (전엔 5 초 뒤 사라짐)
        fk.refuse["mail_set"] = "로그인이 안 됐어요 (가짜)"
        pane("메일")
        check(not phone_ or p.evaluate("document.activeElement.tagName") != "INPUT", "폰에서 열자마자 자판 안 뜸 (메일)")
        dlg.locator("#mail-addr").fill("a@example.com")
        dlg.locator("#mail-pw").fill("xxxx")
        dlg.get_by_role("button", name="연결", exact=True).click()
        g.post("mail_set")
        p.wait_for_timeout(5600)
        see("로그인이 안 됐어요 (가짜)", "메일 실패 까닭이 남음", dlg)
        g.shot("mail_fail")
        shut()
        pane("자주 쓰는 말")
        check(not phone_ or p.evaluate("document.activeElement.tagName") != "INPUT", "폰에서 열자마자 자판 안 뜸 (자주 쓰는 말)")
        if phone_:
            g.touch("자주 쓰는 말", "[data-slot=sheet-content]")
        shut()
        pane("받아쓰기")
        see("aistudio.google.com/apikey", "키 받는 곳 주소", dlg)
        dlg.locator("#stt-key").fill("AQ.Ab8_fake-key-0123456789")
        dlg.get_by_role("button", name="저장").click()
        g.post("stt_key", {"key": "AQ.Ab8_fake-key-0123456789"})
        shut()
        pane("웹앱 열쇠")
        dlg.get_by_role("button", name="키 새로 만들기").click()
        see("폰과 다른 브라우저는 로그아웃되고 폰 알림도 끊겨요", "열쇠 바꾸기 = 폰 로그아웃 · 알림 끊김", dlg)
        g.shot("key_ask")
        shut()
        # 녹음 올리기: PC 쪽 오류 (5xx) 는 끝없이 되풀이하지 않고 멈추고 알림
        fk.rec_code = 507
        pane("폰 녹음 가져오기")
        p.locator("input[type=file]").set_input_files([{"name": "a.m4a", "mimeType": "audio/mp4", "buffer": b"x" * 100}])
        try:
            dlg.get_by_text("PC 가 못 받았어요").wait_for(timeout=9000)
        except Exception:
            r.fail(g.name, "녹음 5xx = 멈추고 알림 (%d 번 보냄)" % fk.rec_n)
        g.shot("rec_5xx")
        shut()
        g.no_overflow("끝")
        # 켜자마자 끊김 · 쓰다가 끊김
        fk.mode = "down"
        p.reload()
        see(DOWN, "첫 화면부터 끊김 = 안내")
        see("PC 가 켜져 있는지", "끊겼을 때 볼 곳")
        g.shot("down_first")
    fk.mode = "ok"


def locked(r, scheme):
    r.fake.mode = "locked"
    with r.page(scheme, "phone", "locked", allow=RESOURCE) as g:
        g.go(wait_text=LOCKED)
        if g.p.get_by_text("기기에 보일 세션").count():
            r.fail(g.name, "잠겼는데 화면이 남음")
        g.shot("lock")
    r.fake.mode = "ok"


def down(r, scheme):
    with r.page(scheme, "pc", "down", allow=RESOURCE) as g:
        g.go()
        r.fake.mode = "down"
        g.p.get_by_text(DOWN).first.wait_for(timeout=8000)
        g.p.get_by_text("PC 가 켜져 있는지").wait_for()
        g.shot("down")
    r.fake.mode = "ok"


# 받아쓰기 · 게임 롬 장면 자료 (계약 자료 위에 덮어씀)
SETTINGS = {
    "none": {"GET /api/web/state": {"stt": {"key": ""}, "games": {"n": 0}}},
    "env": {"GET /api/web/state": {"stt": {"key": "env"}, "games": {"n": 2}}},
    "set": {"GET /api/web/state": {"stt": {"key": "set"}, "games": {"n": 2}}},
}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--fixtures", default=str(ROOT / "tests" / "fixtures" / "web_fake.json"))
    ap.add_argument("--more", default=str(ROOT / "web-src" / "dev" / "web_fake_more.json"))
    ap.add_argument("--web", default=str(cw.webapp.WEB_DIR))
    ap.add_argument("--schemes", default="light,dark")
    ap.add_argument("--parts", default="main,more,set,rough,lock", help="나눠 돌리기 (나란히 돌릴 때)")
    a = ap.parse_args(argv)
    from playwright.sync_api import sync_playwright
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    base_fx = json.loads(Path(a.fixtures).read_text(encoding="utf-8"))
    more_fx = merge(base_fx, json.loads(Path(a.more).read_text(encoding="utf-8")))
    fake = Fake()
    srv, url = serve(fake, Path(a.web))
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch(headless=True)
            r = Run(b, url, out, fake)
            for scheme in a.schemes.split(","):
                parts = a.parts.split(",")
                if "main" in parts:
                    fake.reset(base_fx)
                    pc_main(r, scheme)
                    for size in ("phone", "small"):
                        fake.reset(base_fx)
                        phone(r, scheme, size)
                if "more" in parts:
                    for size in ("pc", "small"):
                        fake.reset(more_fx)
                        more(r, scheme, size)
                if "set" in parts:
                    for size in ("pc", "phone"):
                        for case, over in SETTINGS.items():
                            fake.reset(merge(base_fx, over))
                            stt_games(r, scheme, size, case)
                for size in ("pc", "phone", "small"):
                    if "rough" in parts or "rough_" + size in parts:
                        fake.reset(merge(base_fx, ROUGH))
                        rough(r, scheme, size)
                if "lock" in parts:
                    fake.reset(base_fx)
                    locked(r, scheme)
                    down(r, scheme)
            b.close()
    finally:
        srv.shutdown()
    bad = len(r.fails) + len(fake.bad)
    for x in r.report:
        n = len(x["csp"]) + len(x["errors"])
        bad += n
        print("%-22s CSP %d · 오류 %d · 캡처 %d" % (x["scene"], len(x["csp"]), len(x["errors"]), len(x["shots"] or [])))
        for e in (x["csp"] + x["errors"])[:5]:
            print("    ", e[:200])
    for f in r.fails + fake.bad:
        print("  틀림:", f)
    (out / "report_app.json").write_text(json.dumps({"scenes": r.report, "fails": r.fails, "requests": fake.bad},
                                                    ensure_ascii=False, indent=1), encoding="utf-8")
    print("합계: 문제 %d 건" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
