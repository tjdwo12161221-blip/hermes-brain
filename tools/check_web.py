"""웹 화면 검사 (개발용, 윈도우 파이썬 + Playwright): 빌드된 hermes/web 을 뇌와 같은 머리말 (CSP) 로 띄우고
가짜 뇌 자료 (tests/fixtures/web_fake.json) 로 / · /device 를 밝음 · 어둠 × PC · 폰 크기로 열어
CSP 위반 · 콘솔 오류 · 페이지 오류를 세고 캡처를 남김. 하나라도 있으면 종료 코드 1.

  py tools/check_web.py --out <캡처 폴더> [--fixtures 파일] [--pages / /device] [--sizes pc,phone,small] [--schemes light,dark]

창은 안 띄움 (headless). 시험 자료는 가짜 (실명 · 토큰 없음). 뇌 코드는 안 부르고 파일 · 머리말만 그대로 씀.
"""
import argparse
import json
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEBAPP = ROOT / "hermes" / "webapp.py"


def _webapp_consts():
    """webapp.py 의 FILES · CSP · HEADERS · DEV_HEADERS 값만 그대로 읽음 (뇌 모듈 · 의존 패키지 안 부름)."""
    import ast
    tree = ast.parse(WEBAPP.read_text(encoding="utf-8"))
    want = {"FILES", "CSP", "HEADERS", "DEV_CSP", "ISOLATE", "DEV_HEADERS", "DEV_FILES"}
    body = [n for n in tree.body if isinstance(n, ast.Assign) and {getattr(t, "id", None) for t in n.targets} & want]
    ns = {}
    exec(compile(ast.Module(body=body, type_ignores=[]), str(WEBAPP), "exec"), ns)
    ns["WEB_DIR"] = ROOT / "hermes" / "web"
    import types
    return types.SimpleNamespace(**{k: ns[k] for k in want | {"WEB_DIR"}})


webapp = _webapp_consts()

SIZES = {"pc": (1280, 900), "phone": (412, 915), "small": (344, 882)}
SEEN = "localStorage.setItem('keysSeen', '1');"          # 처음 한 번 키 안내 (1.6.15) 는 본 것으로 — 안내 자체는 check_web_pick.py 가 봄
INIT = "try { " + SEEN + " } catch (e) {}\n" + """window.__csp = [];
document.addEventListener('securitypolicyviolation', e => window.__csp.push(e.violatedDirective + ' ' + (e.blockedURI || '') + ' ' + (e.sourceFile || '') + ':' + (e.lineNumber || '')));"""


def serve(fx, web_dir):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype, base=webapp.HEADERS):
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
            if method == "POST":
                n = int(self.headers.get("Content-Length") or 0)
                self.rfile.read(n)
            v = fx.get("%s %s" % (method, u.path))
            if u.path == "/api/session" and isinstance(v, dict):
                sid = urllib.parse.parse_qs(u.query).get("id", [""])[0]
                v = v.get(sid)
                return self._json(200, v) if v else self._json(404, {})
            if v is None:
                v = {"ok": True} if method == "POST" else {}
            self._json(200, v)

        def do_GET(self):
            p = urllib.parse.urlsplit(self.path).path
            if p in webapp.FILES:
                name, ctype = webapp.FILES[p]
                f = web_dir / name
                if not f.is_file():
                    return self._json(404, {})
                return self._send(200, f.read_bytes(), ctype, webapp.DEV_HEADERS if p in webapp.DEV_FILES else webapp.HEADERS)
            if p.startswith("/api/"):
                return self._api("GET")
            self._json(404, {})

        def do_POST(self):
            if urllib.parse.urlsplit(self.path).path.startswith("/api/"):
                return self._api("POST")
            self._json(404, {})

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d" % srv.server_address[1]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--fixtures", default=str(ROOT / "tests" / "fixtures" / "web_fake.json"))
    ap.add_argument("--web", default=str(webapp.WEB_DIR))
    ap.add_argument("--pages", nargs="+", default=["/", "/device"])
    ap.add_argument("--sizes", default="pc,phone,small")
    ap.add_argument("--schemes", default="light,dark")
    ap.add_argument("--wait", type=int, default=1500)
    a = ap.parse_args(argv)
    from playwright.sync_api import sync_playwright
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    fx = json.loads(Path(a.fixtures).read_text(encoding="utf-8"))
    srv, base = serve(fx, Path(a.web))
    report, bad = [], 0
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True)
            for scheme in a.schemes.split(","):
                for size in a.sizes.split(","):
                    w, h = SIZES[size]
                    ctx = b.new_context(viewport={"width": w, "height": h}, color_scheme=scheme, device_scale_factor=2,
                                        has_touch=size != "pc", is_mobile=size != "pc")
                    ctx.add_init_script(INIT)
                    for page in a.pages:
                        pg = ctx.new_page()
                        errs = []
                        pg.on("console", lambda m, e=errs: e.append("console %s: %s" % (m.type, m.text)) if m.type in ("error", "warning") else None)
                        pg.on("pageerror", lambda x, e=errs: e.append("pageerror: %s" % x))
                        pg.goto(base + page)
                        pg.wait_for_timeout(a.wait)
                        csp = pg.evaluate("window.__csp")
                        name = "%s_%s_%s.png" % ((page.strip("/") or "app"), scheme, size)
                        pg.screenshot(path=str(out / name), full_page=True)
                        n = len(csp) + len(errs)
                        bad += n
                        report.append({"page": page, "scheme": scheme, "size": size, "csp": csp, "errors": errs, "shot": name})
                        pg.close()
                    ctx.close()
            b.close()
    finally:
        srv.shutdown()
    for r in report:
        print("%-8s %-5s %-5s CSP %d · 오류 %d · %s" % (r["page"], r["scheme"], r["size"], len(r["csp"]), len(r["errors"]), r["shot"]))
        for x in (r["csp"] + r["errors"])[:5]:
            print("    ", x[:200])
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print("합계: 문제 %d 건" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
