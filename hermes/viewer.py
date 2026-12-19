"""답 속 파일 보기 (1.4): AI 답에 나온 PDF · HTML · 그림을 쪽 그림 (JPEG) 으로 바꿔 기기에 줌.

기기 (실물 · 가상) 는 PDF · HTML 을 직접 못 그리니 뇌가 쪽마다 그림으로 만듦.
  GET /api/view?sid=<세션>&path=<경로> → {"id", "name", "kind": pdf|html|img, "pages": [{"w", "h"}]}
  GET /api/view/page?id=<보기 id>&n=<1부터>&w=<360|720|1080> → image/jpeg
경로는 그 세션 답 (/api/session 최근 차례) 에 글자 그대로 나온 것만 엶 (기기가 아무 파일이나 못 열게).
HTML = 엣지 headless 로 PDF 인쇄 → PDF 와 같게. 그린 결과는 자료 폴더 view/ 에 (최근 KEEP 개만 남김).
1.4.18+: &fit=phone 이면 HTML 을 폰 폭 종이 (96 × 160 mm) 로 인쇄 → 글이 좁은 폭에 맞춰 다시 흘러 폰 · 기기 화면에서 읽힘.
  원본은 안 건드리고 view/<id>/narrow.html 사본 (<base> = 원본 폴더 · @page 크기만 넣음) 을 인쇄.
"""
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from .agents.runner import kill_tree

log = logging.getLogger("hermes.viewer")
KINDS = {".pdf": "pdf", ".html": "html", ".htm": "html", ".png": "img", ".jpg": "img", ".jpeg": "img"}
WIDTHS = (360, 720, 1080, 1440, 2160)   # 1440 · 2160 = 폰 · 고화소 화면에서 확대해도 글자가 보이게
MAX_B = 80 * 1024 * 1024            # 이보다 큰 파일은 안 엶
MAX_PAGES = 300
MAX_PX = 3 * 2160 * 2160           # 한 쪽 그림 픽셀 상한 (아주 긴 쪽이 메모리를 다 쓰지 않게)
EDGE_S = 40                         # HTML → PDF 인쇄 마감
KEEP = 20                           # view/ 에 남길 보기 수
QUALITY = 88                        # 글자 가장자리가 뭉개지지 않게
NARROW_HEAD = b"<style>@page{size:96mm 160mm !important;margin:4mm !important}</style>"
HEAD_RE = re.compile(rb"<head(?:\s[^>]*)?>", re.I)
HTML_RE = re.compile(rb"<html(?:\s[^>]*)?>", re.I)
EDGES = (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
         r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")


def _strings(v, out):
    if isinstance(v, str):
        out.append(v)
    elif isinstance(v, dict):
        for x in v.values():
            _strings(x, out)
    elif isinstance(v, list):
        for x in v:
            _strings(x, out)
    return out


def edge():
    return next((p for p in EDGES if os.path.isfile(p)), None) or shutil.which("msedge")


class Viewer:
    def __init__(self, brain, root):
        self.brain, self.root = brain, Path(root)
        self._lk = threading.Lock()                  # pdfium 은 한 번에 하나만
        self._meta = {}                              # 보기 id → meta (view/<id>/meta.json 과 같음)

    # ── 열기 ──
    def open(self, sid, path, narrow=False):
        """→ (코드, JSON 값). narrow = HTML 을 폰 폭 종이로 (다른 보기 id)."""
        path = str(path or "").strip()
        kind = KINDS.get(os.path.splitext(path)[1].lower())
        if not kind:
            return 415, {"error": "PDF · HTML · 그림만 열어요"}
        d = self.brain.session(sid, 30) if sid else None
        if not d or not any(path in s for s in _strings(d, [])):
            return 404, {"error": "이 세션 답에 나온 파일이 아니에요"}
        p = Path(path.replace("/", os.sep))
        try:
            st = p.stat()
        except OSError:
            return 404, {"error": "파일이 없어요"}
        if not p.is_file():
            return 404, {"error": "파일이 없어요"}
        if st.st_size > MAX_B:
            return 413, {"error": "파일이 너무 커요 (%d MB 까지)" % (MAX_B // 1024 // 1024)}
        narrow = bool(narrow) and kind == "html"
        vid = hashlib.sha1(("%s|%d|%d%s" % (p, st.st_mtime_ns, st.st_size, "|phone" if narrow else "")).encode("utf-8", "replace")).hexdigest()[:16]
        m = self._load(vid)
        if not m:
            try:
                m = self._make(vid, p, kind, narrow)
            except Exception as e:                   # 깨진 파일 · 엣지 없음 등
                log.warning("보기 실패 %s: %s", kind, e)
                return 503, {"error": "그리지 못했어요 (%s)" % (str(e)[:80] or type(e).__name__)}
        return 200, {"id": vid, "name": p.name, "kind": kind, "pages": m["pages"]}

    def _dir(self, vid):
        return self.root / vid

    def _load(self, vid):
        m = self._meta.get(vid)
        if m:
            return m
        try:
            m = json.loads((self._dir(vid) / "meta.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        self._meta[vid] = m
        return m

    def _make(self, vid, p, kind, narrow=False):
        d = self._dir(vid)
        d.mkdir(parents=True, exist_ok=True)
        if kind == "html":
            src = d / "page.pdf"
            self._print(narrow_copy(p, d / "narrow.html") if narrow else p, src)
            kind_src = "pdf"
        else:
            src, kind_src = p, kind
        if kind_src == "pdf":
            pages = self._pdf_sizes(src)
        else:
            from PIL import Image
            with Image.open(src) as im:
                pages = [{"w": im.width, "h": im.height}]
        if not pages:
            raise ValueError("쪽이 없어요")
        m = {"src": str(src), "kind": kind_src, "pages": pages[:MAX_PAGES]}
        (d / "meta.json").write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
        self._meta[vid] = m
        self._trim()
        return m

    def _print(self, p, out):
        exe = edge()
        if not exe:
            raise RuntimeError("엣지가 없어요")
        prof = tempfile.mkdtemp(prefix="hermes-edge-")
        args = [exe, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
                "--disable-extensions", "--user-data-dir=" + prof, "--no-pdf-header-footer",
                "--virtual-time-budget=5000", "--print-to-pdf=" + str(out), p.resolve().as_uri()]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        end = time.monotonic() + EDGE_S
        try:
            pr = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL, creationflags=flags)
            try:
                pr.wait(EDGE_S)
            except subprocess.TimeoutExpired:
                kill_tree(pr)
                raise RuntimeError("HTML 그리기가 %d 초를 넘었어요" % EDGE_S)
            # 엣지는 첫 프로세스가 바로 끝나고 뒤에서 인쇄함 → 파일이 생겨 크기가 멈출 때까지 기다림
            last = -1
            while time.monotonic() < end:
                n = out.stat().st_size if out.is_file() else -1
                if n > 0 and n == last:
                    break
                last = n
                time.sleep(0.5)
        finally:
            shutil.rmtree(prof, ignore_errors=True)
        if not out.is_file() or out.stat().st_size == 0:
            raise RuntimeError("HTML 을 PDF 로 못 바꿨어요")

    def _pdf_sizes(self, src):
        import pypdfium2 as pdfium
        with self._lk:
            doc = pdfium.PdfDocument(str(src))
            try:
                out = []
                for i in range(min(len(doc), MAX_PAGES)):
                    w, h = doc.get_page_size(i)
                    out.append({"w": round(w, 1), "h": round(h, 1)})
                return out
            finally:
                doc.close()

    def _trim(self):
        try:
            ds = sorted((x for x in self.root.iterdir() if x.is_dir()), key=lambda x: x.stat().st_mtime, reverse=True)
        except OSError:
            return
        for x in ds[KEEP:]:
            self._meta.pop(x.name, None)
            shutil.rmtree(x, ignore_errors=True)

    # ── 쪽 그림 ──
    def page(self, vid, n, w):
        """→ (코드, JPEG bytes 또는 JSON 값)."""
        m = self._load(str(vid or "")) if len(str(vid or "")) == 16 else None
        if not m:
            return 404, {"error": "없는 보기예요 (다시 열어 주세요)"}
        if w not in WIDTHS or not 1 <= n <= len(m["pages"]):
            return 400, {"error": "쪽 · 너비가 이상해요"}
        f = self._dir(vid) / ("p%d_%d.jpg" % (n, w))
        if f.is_file():
            return 200, f.read_bytes()
        pg = m["pages"][n - 1]
        h = max(1, round(pg["h"] * w / max(pg["w"], 1)))
        if w * h > MAX_PX:
            h = MAX_PX // w
        try:
            im = self._render(m, n, w, h)
        except Exception as e:
            log.warning("쪽 그리기 실패: %s", e)
            return 503, {"error": "이 쪽을 못 그렸어요"}
        tmp = f.with_suffix(".tmp")
        im.save(tmp, "JPEG", quality=QUALITY, optimize=True)
        os.replace(tmp, f)
        os.utime(self._dir(vid), None)               # 최근에 본 것 = 남김
        return 200, f.read_bytes()

    def _render(self, m, n, w, h):
        from PIL import Image
        if m["kind"] == "img":
            with Image.open(m["src"]) as im:
                im = im.convert("RGB")
                return im.resize((w, h), Image.LANCZOS)
        import pypdfium2 as pdfium
        with self._lk:
            doc = pdfium.PdfDocument(m["src"])
            try:
                page = doc[n - 1]
                pw, _ = page.get_size()
                im = page.render(scale=w / max(pw, 1), fill_color=(255, 255, 255, 255)).to_pil().convert("RGB")
                page.close()
            finally:
                doc.close()
        return im.crop((0, 0, w, min(h, im.height))) if im.height > h or im.width > w else im


def narrow_copy(p, out):
    """원본 HTML 바이트에 <base> (원본 폴더) + 폰 폭 @page 만 끼운 사본 (글자 인코딩은 원본 그대로)."""
    raw = Path(p).read_bytes()
    base = ('<base href="%s/">' % Path(p).resolve().parent.as_uri().rstrip("/")).encode("ascii", "replace")
    add = base + NARROW_HEAD
    m = HEAD_RE.search(raw) or HTML_RE.search(raw)
    out = Path(out)
    out.write_bytes(raw[:m.end()] + add + raw[m.end():] if m else add + raw)
    return out


def query_page(q):
    """GET 값 → (id, n, w). 숫자 아님 = ValueError."""
    return str(q.get("id") or ""), int(q.get("n") or 1), int(q.get("w") or WIDTHS[0])
