"""답 속 파일 보기 (1.4): AI 답에 나온 PDF · HTML · 그림을 쪽 그림 (JPEG) 으로 바꿔 기기에 줌.

기기 (실물 · 가상) 는 PDF · HTML 을 직접 못 그리니 뇌가 쪽마다 그림으로 만듦.
  GET /api/view?sid=<세션>&path=<경로> → {"id", "name", "kind": pdf|html|img, "pages": [{"w", "h"}]}
  GET /api/view/page?id=<보기 id>&n=<1부터>&w=<360|720|1080> → image/jpeg
경로는 그 세션의 최근 AI 글 (/api/session) 에 글자 그대로 나온 것 · AI 가 보낸 파일만 엶 (기기가 아무 파일이나 못 열게. 사용자 말은 안 봄).
  드라이브 절대 경로만. 서버 공유 (\\\\서버\\…) 는 설정 config.json 의 view_servers 에 적은 서버만 (없으면 안 엶).
  드라이브 글자로 이어 둔 서버 폴더 · 서버로 가는 링크도 같음 (1.6.27, _reach_ok).
HTML = 엣지 headless 로 PDF 인쇄 → PDF 와 같게. 늘 사본을 인쇄하고, 인터넷 · 이 PC 안 주소 · 딴 폴더에는 못 닿음 (OnlyThisPage).
  그린 결과는 자료 폴더 view/ 에 (최근 KEEP 개 · MAX_CACHE 까지). 원본은 읽기만.
1.4.18+: &fit=phone 이면 HTML 을 폰 폭 종이 (96 × 160 mm) 로 인쇄 → 글이 좁은 폭에 맞춰 다시 흘러 폰 · 기기 화면에서 읽힘.
"""
import ctypes
import hashlib
import http.server
import json
import logging
import ntpath
import os
import re
import secrets
import shutil
import stat
import subprocess
import tempfile
import threading
import time
import urllib.parse
from pathlib import Path

from .agents.runner import kill_tree

log = logging.getLogger("hermes.viewer")
KINDS = {".pdf": "pdf", ".html": "html", ".htm": "html", ".png": "img", ".jpg": "img", ".jpeg": "img"}
WIDTHS = (360, 720, 1080, 1440, 2160)   # 1440 · 2160 = 폰 · 고화소 화면에서 확대해도 글자가 보이게
MAX_B = 80 * 1024 * 1024            # 이보다 큰 파일은 안 엶
MAX_PAGES = 300
MAX_PX = 3 * 2160 * 2160           # 한 쪽 그림 픽셀 상한 (아주 긴 쪽이 메모리를 다 쓰지 않게)
EDGE_S = 25                         # HTML → PDF 인쇄 마감
KEEP = 20                           # view/ 에 남길 보기 수
MAX_CACHE = 500 * 1024 * 1024       # 그린 결과 전체 상한 (넘으면 오래된 것부터 지움)
PORT = 0                            # 인쇄하는 동안만 여는 문 (0 = 빈 번호 아무거나)
PROF = "hermes-edge-"
VID = re.compile(r"[0-9a-f]{16}")
TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp",
         ".svg": "image/svg+xml", ".bmp": "image/bmp", ".ico": "image/x-icon",
         ".avif": "image/avif", ".css": "text/css", ".js": "text/javascript", ".mjs": "text/javascript",
         ".woff": "font/woff", ".woff2": "font/woff2", ".ttf": "font/ttf", ".otf": "font/otf"}
CSP = ("default-src 'none'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline' data:; font-src 'self' data:; script-src 'self' 'unsafe-inline' 'unsafe-eval'; "
       "connect-src 'none'; frame-src 'none'; object-src 'none'; form-action 'none'; base-uri 'self'")
QUALITY = 88                        # 글자 가장자리가 뭉개지지 않게
NARROW_HEAD = b"<style>@page{size:96mm 160mm !important;margin:4mm !important}</style>"
HEAD_RE = re.compile(rb"<head(?:\s[^>]*)?>", re.I)
HTML_RE = re.compile(rb"<html(?:\s[^>]*)?>", re.I)
EDGES = (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
         r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")


def _in(path, t):
    """글 t 에 path 가 끝까지 나오나. 뒤에 글자가 더 붙은 딴 이름 (a.htm ← a.html · a.pdf ← a.pdf.bak) 은 아님, 한글 조사는 됨."""
    return re.search(re.escape(path) + r"(?![A-Za-z0-9_]|[.\-][A-Za-z0-9_])", t) is not None


def _said(d, path):
    """AI 글 (items 의 t) 에 그 경로가 그대로 있나 · AI 가 보낸 파일 (files) 인가. 사용자 말 (me) 은 안 봄 = 기기가 제 말에 경로를 적어 보내도 못 엶."""
    return any(path in (f.get("files") or ()) or any(_in(path, str(it.get("t") or "")) for it in f.get("items") or ())
               for f in (d or {}).get("feed") or ())


def _names(servers):
    """설정 view_servers → 서버 이름들 (소문자). 글자 하나로 적었으면 서버 하나, 그 밖의 모양 = 없음."""
    servers = [servers] if isinstance(servers, str) else servers if isinstance(servers, (list, tuple)) else ()
    return {x.strip().lower() for x in servers if isinstance(x, str) and x.strip(" .?")}


def _path_ok(path, servers=()):
    """파일에 손대기 전에 보는 모양: 드라이브 절대 경로, 또는 적어 둔 서버의 공유만 (모르는 서버는 stat 만 해도 접속이 나감)."""
    q = path.replace("/", "\\")
    if re.match(r"[A-Za-z]:\\", q):
        return True
    return q.startswith("\\\\") and q[2:].split("\\")[0].lower() in _names(servers)


def _device(drive):
    """「Z:」 가 가리키는 것 (윈도우 장치 이름, 접속 안 함). 모르면 ""."""
    buf = ctypes.create_unicode_buffer(4096)
    return buf.value if ctypes.windll.kernel32.QueryDosDeviceW(drive, buf, 4096) else ""


def _remote(drive):
    return ctypes.windll.kernel32.GetDriveTypeW(drive + "\\") == 4             # DRIVE_REMOTE


def _link(p):
    """p 가 링크 (심볼릭 · 이음) 면 가리키는 곳, 아니면 None. 따라가지 않음. 없는 파일 = OSError."""
    st = os.lstat(p)
    if stat.S_ISLNK(st.st_mode) or getattr(st, "st_reparse_tag", 0) == getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", -1):
        return os.readlink(p)
    return None


def _plain(p):
    r"""\\?\C:\… · \\?\UNC\서버\… · \??\… → 보통 모양."""
    m = re.match(r"(?:\\\\\?\\|\\\?\?\\)(UNC\\)?", p, re.I)
    return p if not m else ("\\\\" if m[1] else "") + p[m.end():]


def _reach_ok(path, servers=()):
    """드라이브 글자 (net use · subst) 와 링크를 한 칸씩 풀어 봐도 이 PC 안이거나 적어 둔 서버인가. 모르는 서버에는 손대지 않음."""
    q = path.replace("/", "\\")
    if os.name != "nt":
        return _path_ok(q, servers)
    for _ in range(40):                                  # 서로 가리키는 링크 = 끝없이 안 돎
        q = ntpath.normpath(q)
        if not _path_ok(q, servers):
            return False
        if q.startswith("\\\\"):
            return True                                  # 적어 둔 서버 = 그 안은 서버를 믿음
        drive, rest = q[:2].upper(), q[3:]
        dev = _device(drive)
        m = re.search(r"\\;[A-Z]:[^\\]*\\(.+)", dev, re.I)   # \Device\…\;Z:<세션>\서버\공유 = 네트워크 드라이브
        if m or dev.startswith("\\??\\"):                # 뒤엣것 = subst
            q = ("\\\\" + m[1] if m else _plain(dev)).rstrip("\\") + "\\" + rest
            continue
        if _remote(drive):
            return False
        at, parts = drive + "\\", [x for x in rest.split("\\") if x]
        for i, x in enumerate(parts):
            at = ntpath.join(at, x)
            try:
                to = _link(at)
            except (OSError, ValueError):
                return False
            if to and not re.match(r"\\\\\?\\Volume\{", to, re.I):   # 폴더에 붙인 이 PC 의 디스크 = 링크 아님
                q = ntpath.join(ntpath.dirname(at), _plain(to), *parts[i + 1:])
                break
        else:
            return True
    return False


def edge():
    return next((p for p in EDGES if os.path.isfile(p)), None) or shutil.which("msedge")


def page_copy(p, out, narrow):
    """인쇄할 사본 (원본은 안 건드림). narrow = 폰 폭 @page 를 끼움 (글자 인코딩은 원본 그대로, UTF-16 만 UTF-8 로)."""
    raw, out = Path(p).read_bytes(), Path(out)
    if narrow:
        if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):        # UTF-16 (메모장 「유니코드」) 에는 그대로 못 끼움 → UTF-8 로 (BOM 이 글 속 meta 보다 앞섬)
            raw = b"\xef\xbb\xbf" + raw.decode("utf-16", "replace").encode("utf-8", "replace")
        m = HEAD_RE.search(raw) or HTML_RE.search(raw)
        raw = raw[:m.end()] + NARROW_HEAD + raw[m.end():] if m else NARROW_HEAD + raw
    out.write_bytes(raw)
    return out


class OnlyThisPage(http.server.BaseHTTPRequestHandler):
    """엣지의 프록시 노릇: 그 쪽과 같은 폴더의 그림 · 글꼴 · css · js 만 주고, 나머지 주소는 모두 거절 (어디로도 안 이어 줌).
    file: 로 열면 스크립트가 딴 파일로 옮겨 가 찍을 수 있음 (CSP 로 못 막음) → http 주소로 열어 file: 자체를 못 쓰게."""
    def do_GET(self):
        try:
            u = urllib.parse.urlsplit(self.path)
            rel = urllib.parse.unquote(u.path).replace("\\", "/").split("/")[1:]
            if u.scheme != "http" or u.netloc != self.server.host or ":" in "".join(rel) or not all(x.strip(". ") for x in rel):
                return self.send_error(403)
            if rel == ["page"]:
                b, ct = self.server.page.read_bytes(), "text/html"
                try:
                    b.decode("utf-8")
                    ct += "; charset=utf-8"
                except UnicodeDecodeError:               # 그 밖의 인코딩 = 글 속 meta 대로
                    pass
            else:
                f, ct = self.server.folder.joinpath(*rel), TYPES.get(os.path.splitext(rel[-1])[1].lower())
                if any(_link(self.server.folder.joinpath(*rel[:i + 1])) for i in range(len(rel))):   # 링크 = 딴 폴더 · 서버로 나감
                    return self.send_error(403)
                if not ct or not f.is_file() or f.stat().st_size > MAX_B:
                    return self.send_error(404)
                b = f.read_bytes()
            self.send_response(200)
            for k, v in (("Content-Type", ct), ("Content-Length", str(len(b))),
                         ("Content-Security-Policy", CSP), ("X-Content-Type-Options", "nosniff")):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(b)
        except (OSError, ValueError):                    # 엣지가 먼저 끊음 · 이상한 주소
            self.close_connection = True

    def log_message(self, *a):
        pass


def _leash(pr):
    """이 프로세스와 그 자식을 줄 하나 (윈도우 Job) 로 묶음 → 줄을 놓으면 (뇌가 꺼져도) 모두 끝남. 못 묶으면 None."""
    if os.name != "nt" or not getattr(pr, "_handle", None):
        return None
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = ctypes.c_void_p
    job = k.CreateJobObjectW(None, None)
    if not job:
        return None
    info = (ctypes.c_uint64 * 18)()                      # JOBOBJECT_EXTENDED_LIMIT_INFORMATION (64 비트 = 144 바이트)
    info[2] = 0x2000                                     # LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not (k.SetInformationJobObject(ctypes.c_void_p(job), 9, info, ctypes.sizeof(info))
            and k.AssignProcessToJobObject(ctypes.c_void_p(job), ctypes.c_void_p(int(pr._handle)))):
        log.warning("엣지를 못 묶었어요 (%d)", ctypes.get_last_error())
        k.CloseHandle(ctypes.c_void_p(job))
        return None
    return lambda: k.CloseHandle(ctypes.c_void_p(job))


class OneDoor(http.server.ThreadingHTTPServer):
    def handle_error(self, *a):                          # 엣지가 끝나며 끊는 연결 = 늘 있는 일, 기록 안 함
        pass


def _drop(d):
    """엣지가 늦게 놓는 파일이 있어 몇 번 더 지움."""
    for _ in range(8):
        shutil.rmtree(d, ignore_errors=True)
        if not os.path.exists(d):
            return
        time.sleep(0.5)


def drop_old_profiles():
    """지난번에 못 지운 엣지 프로필 (한 시간 넘은 것)."""
    for d in Path(tempfile.gettempdir()).glob(PROF + "*"):
        try:
            if d.is_dir() and time.time() - d.stat().st_mtime > 3600:
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass


def print_html(src, out, folder):
    """HTML 사본 (src) → PDF (엣지, 창 없이). folder = 원본 폴더 (그림 등을 여기서만 찾음)."""
    exe = edge()
    if not exe:
        raise RuntimeError("엣지가 없어요")
    end = time.monotonic() + EDGE_S
    sv = OneDoor(("127.0.0.1", PORT), OnlyThisPage)
    sv.page, sv.folder, sv.host = Path(src), Path(folder), secrets.token_hex(16) + ".invalid"
    threading.Thread(target=sv.serve_forever, daemon=True).start()
    prof = tempfile.mkdtemp(prefix=PROF)
    args = [exe, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-extensions",
            "--proxy-server=http://127.0.0.1:%d" % sv.server_address[1], "--proxy-bypass-list=<-loopback>",
            "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",      # WebRTC 가 프록시를 비켜 UDP 로 나가지 않게. 엣지 159 는 이 인자를 안 들음 (01/02 재 봄)
            "--user-data-dir=" + prof, "--no-pdf-header-footer", "--virtual-time-budget=5000",
            "--print-to-pdf=" + str(out), "http://%s/page" % sv.host]
    let_go = None
    try:
        pr = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        let_go = _leash(pr)
        try:
            pr.wait(EDGE_S)
        except subprocess.TimeoutExpired:                # 이 엣지와 그 자식만 끔
            kill_tree(pr)
            raise RuntimeError("HTML 그리기가 %d 초를 넘었어요" % EDGE_S)
        last = -1                                        # 엣지는 첫 프로세스가 바로 끝나고 뒤에서 인쇄함 → 크기가 멈출 때까지
        while time.monotonic() < end:
            n = out.stat().st_size if out.is_file() else -1
            if n > 0 and n == last:
                break
            last = n
            time.sleep(0.5)
    finally:
        sv.shutdown()
        sv.server_close()
        if let_go:
            let_go()
        _drop(prof)
    if not out.is_file() or not out.stat().st_size:
        raise RuntimeError("HTML 을 PDF 로 못 바꿨어요")


class Viewer:
    def __init__(self, brain, root, servers=None):
        self.brain, self.root = brain, Path(root)
        self.servers = servers or (lambda: ())       # 열어도 되는 서버 이름들 (설정 view_servers, 그때그때 읽음)
        self._edge = threading.Lock()                # HTML 인쇄는 한 번에 하나. 느려도 PDF · 쪽 보기는 안 기다림
        self._pdf = threading.RLock()                # pdfium 은 한 번에 하나만 · 오래된 것 지우기도 이 안에서. 순서 = _edge 다음 _pdf
        self._busy = None                            # 지금 인쇄 중인 HTML 의 보기 id (정리 때 안 지움)
        drop_old_profiles()

    # ── 열기 ──
    def open(self, sid, path, narrow=False):
        """→ (코드, JSON 값). narrow = HTML 을 폰 폭 종이로 (다른 보기 id)."""
        path = str(path or "").strip()
        kind = KINDS.get(os.path.splitext(path)[1].lower())
        if not kind:
            return 415, {"error": "PDF · HTML · 그림만 열어요"}
        servers = self.servers() or ()
        if not _path_ok(path, servers):
            return 404, {"error": "열 수 없는 경로예요"}
        if not sid or not any(_said(self.brain.session(sid, n), path) for n in (1, 30)):   # 대개 마지막 차례 → 없으면 30 차례까지
            return 404, {"error": "이 세션 답에 나온 파일이 아니에요"}
        if not _reach_ok(path, servers):
            return 404, {"error": "파일이 없거나 열 수 없는 경로예요"}
        p = Path(path.replace("/", os.sep))
        try:
            st = p.stat()
        except (OSError, ValueError):
            return 404, {"error": "파일이 없어요"}
        if not p.is_file():
            return 404, {"error": "파일이 없어요"}
        if st.st_size > MAX_B:
            return 413, {"error": "파일이 너무 커요 (%d MB 까지)" % (MAX_B // 1024 // 1024)}
        narrow = bool(narrow) and kind == "html"
        vid = hashlib.sha1(("%s|%d|%d%s" % (p, st.st_mtime_ns, st.st_size, "|phone" if narrow else "")).encode("utf-8", "replace")).hexdigest()[:16]
        m = self._load(vid)
        if not m:
            with self._edge if kind == "html" else self._pdf:
                try:
                    m = self._load(vid) or self._make(vid, p, kind, narrow)
                except Exception as e:               # 깨진 파일 · 엣지 없음 등
                    log.warning("보기 실패 %s: %s", kind, e)
                    shutil.rmtree(self._dir(vid), ignore_errors=True)
                    return 503, {"error": "그리지 못했어요 (%s)" % (str(e)[:80] or type(e).__name__)}
        return 200, {"id": vid, "name": p.name, "kind": kind, "pages": m["pages"]}

    def _dir(self, vid):
        return self.root / vid

    def _load(self, vid):
        try:
            return json.loads((self._dir(vid) / "meta.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def _make(self, vid, p, kind, narrow=False):
        d, src = self._dir(vid), p
        d.mkdir(parents=True, exist_ok=True)
        if kind == "html":
            src, self._busy = d / "page.pdf", vid
            try:
                print_html(page_copy(p, d / "page.html", narrow), src, p.parent)
            finally:
                self._busy = None
        with self._pdf:
            if kind == "img":
                from PIL import Image
                with Image.open(src) as im:
                    pages = [{"w": im.width, "h": im.height}]
            else:
                pages = self._pdf_sizes(src)
            if not pages:
                raise ValueError("쪽이 없어요")
            m = {"src": str(src), "kind": "img" if kind == "img" else "pdf", "pages": pages}
            tmp = d / "meta.tmp"
            tmp.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, d / "meta.json")         # 잠금 없이 읽으니 통째로만 바뀌게
            self._trim(vid)
        return m

    def _pdf_sizes(self, src):
        import pypdfium2 as pdfium
        with self._pdf:
            doc = pdfium.PdfDocument(str(src))
            try:
                out = []
                for i in range(min(len(doc), MAX_PAGES)):
                    w, h = doc.get_page_size(i)
                    out.append({"w": round(w, 1), "h": round(h, 1)})
                return out
            finally:
                doc.close()

    def _trim(self, vid):
        """KEEP 개 · MAX_CACHE 를 넘는 오래된 것 지움 (_pdf 를 잡고 부름). vid = 방금 쓴 것, 안 지움."""
        ds = sorted((x for x in self.root.iterdir() if x.is_dir() and VID.fullmatch(x.name)),
                    key=lambda x: (x.name == vid, x.stat().st_mtime), reverse=True)
        total = 0
        for i, x in enumerate(ds):
            total += sum(f.stat().st_size for f in x.iterdir())
            if x.name not in (vid, self._busy) and (i >= KEEP or total > MAX_CACHE):
                shutil.rmtree(x, ignore_errors=True)

    # ── 쪽 그림 ──
    def page(self, vid, n, w):
        """→ (코드, JPEG bytes 또는 JSON 값)."""
        vid = str(vid or "")
        m = self._load(vid) if VID.fullmatch(vid) else None
        if not m:
            return 404, {"error": "없는 보기예요 (다시 열어 주세요)"}
        if w not in WIDTHS or not 1 <= n <= len(m["pages"]):
            return 400, {"error": "쪽 · 너비가 이상해요"}
        f = self._dir(vid) / ("p%d_%d.jpg" % (n, w))
        try:
            return 200, f.read_bytes()               # 그려 둔 쪽 = 잠금 없이
        except OSError:
            pass
        pg = m["pages"][n - 1]
        h = min(max(1, round(pg["h"] * w / max(pg["w"], 1))), MAX_PX // w)
        with self._pdf:
            try:
                if not f.is_file():
                    tmp = f.with_suffix(".tmp")
                    self._render(m, n, w, h).save(tmp, "JPEG", quality=QUALITY, optimize=True)
                    os.replace(tmp, f)
                    os.utime(f.parent, None)         # 최근에 본 것 = 남김
                    self._trim(vid)
                return 200, f.read_bytes()
            except Exception as e:
                log.warning("쪽 그리기 실패: %s", e)
                return 503, {"error": "이 쪽을 못 그렸어요"}

    def _render(self, m, n, w, h):
        from PIL import Image
        if m["kind"] == "img":
            with Image.open(m["src"]) as im:
                im = im.convert("RGB")
                return im.resize((w, h), Image.LANCZOS)
        import pypdfium2 as pdfium
        with self._pdf:
            doc = pdfium.PdfDocument(m["src"])
            try:
                page = doc[n - 1]
                pw, _ = page.get_size()
                im = page.render(scale=w / max(pw, 1), fill_color=(255, 255, 255, 255)).to_pil().convert("RGB")
                page.close()
            finally:
                doc.close()
        return im.crop((0, 0, w, min(h, im.height))) if im.height > h or im.width > w else im


def query_page(q):
    """GET 값 → (id, n, w). 숫자 아님 = ValueError."""
    return str(q.get("id") or ""), int(q.get("n") or 1), int(q.get("w") or WIDTHS[0])
