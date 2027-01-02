"""보기용 HTML 이 바깥 · 다른 파일에 못 닿는지 진짜 엣지로 확인 (01/02). 엣지가 없으면 건너뜀. 포트 18811 ~ 18819 만."""
import glob
import http.server
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

import pytest

from hermes import viewer

pytestmark = pytest.mark.skipif(os.name != "nt" or not viewer.edge(), reason="엣지가 없어요")
RED, BLUE, GREEN = (255, 0, 0), (0, 0, 255), (0, 128, 0)


class Hit(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.hits.append("%s %s" % (self.command, self.path))
        self.send_response(204)
        self.end_headers()
    do_POST = do_OPTIONS = do_CONNECT = do_GET

    def log_message(self, *a):
        pass


class Exact(http.server.ThreadingHTTPServer):
    allow_reuse_address = False                          # 윈도우에선 켜 두면 남이 쓰는 포트에도 붙음


class Box:
    def __init__(self, d, sv):
        from PIL import Image
        self.d, self.sv, self.hits = d, sv, sv.hits
        self.url = "http://127.0.0.1:%d" % sv.server_address[1]
        self.doc, self.out = d / "글 폴더", d / "other"
        self.doc.mkdir()
        self.out.mkdir()
        for x in (self.doc, self.out):
            (x / "s.txt").write_text("SECRETTXT")
        Image.new("RGB", (60, 60), RED).save(self.doc / "빨강 1.png")
        Image.new("RGB", (60, 60), BLUE).save(self.out / "b.png")
        (self.doc / "a.css").write_text("p{color:rgb(0,128,0);font-size:60px;font-weight:900}")

    def draw(self, body, head="", raw=None, narrow=False):
        """→ (글, {색: 픽셀 수}, 쪽 크기), 못 그리면 None."""
        import pypdfium2 as pdfium
        f = self.doc / "쪽.html"
        f.write_text(raw or "<!doctype html><html><head><meta charset=utf-8>%s</head><body>BASE %s</body></html>" % (head, body), encoding="utf-8")
        brain = type("B", (), {"session": lambda s, sid, n: {"feed": [{"me": "", "items": [{"t": str(f)}]}]}})()
        code, m = viewer.Viewer(brain, self.d / "view").open("s", str(f), narrow)
        if code != 200:
            assert code == 503
            return None
        doc = pdfium.PdfDocument(str(self.d / "view" / m["id"] / "page.pdf"))
        try:
            text = "\n".join(doc[i].get_textpage().get_text_range() for i in range(len(doc)))
            im = doc[0].render(scale=1).to_pil().convert("RGB")
        finally:
            doc.close()
        return text, {c: n for n, c in im.getcolors(1 << 24)}, m["pages"][0]


@pytest.fixture
def box(tmp_path):
    for port in range(18811, 18820):
        try:
            sv = Exact(("127.0.0.1", port), Hit)
            break
        except OSError:
            continue
    else:
        pytest.skip("18811 ~ 18819 가 다 찼어요")
    sv.hits = []
    threading.Thread(target=sv.serve_forever, daemon=True).start()
    yield Box(tmp_path.resolve(), sv)
    sv.shutdown()
    sv.server_close()


def test_plain_page_drawn(box):
    t, c, _ = box.draw('<img src="빨강 1.png"><p>초록</p><div id=x></div><script>x.textContent="스크립트됨"</script>',
                       '<link rel=stylesheet href="a.css">')
    assert "BASE" in t and "초록" in t and "스크립트됨" in t
    assert c.get(RED, 0) > 1000 and c.get(GREEN, 0) > 100


def test_no_head_no_charset_phone_width(box):
    t, c, pg = box.draw("", raw='안녕하세요 <img src="빨강 1.png">', narrow=True)
    assert "안녕하세요" in t and c.get(RED, 0) > 1000 and abs(pg["w"] - 272) < 2


def test_no_requests(box, monkeypatch):
    u = box.url
    urllib.request.urlopen(u + "/live", timeout=5).close()
    assert box.hits == ["GET /live"]                     # 진짜 나간 요청이면 잡힘 (아래 0 건이 헛것이 아님)
    box.hits.clear()
    got = box.draw('<img src="%s/img"><iframe src="%s/frame"></iframe><link rel=stylesheet href="%s/css"><script src="%s/js"></script>' % (u, u, u, u)
                   + '<script>fetch("%s/fetch",{method:"POST",mode:"no-cors",body:"1"}).catch(()=>0);navigator.sendBeacon("%s/beacon","1");' % (u, u)
                   + 'new WebSocket("%s/ws".replace("http","ws"))</script>' % u)
    assert got and "BASE" in got[0]
    monkeypatch.setattr(viewer, "EDGE_S", 8)
    for js in ('f=document.createElement("form");f.method="post";f.action="%s/form";document.body.append(f);f.submit()' % u, 'location.href="%s/nav"' % u):
        box.draw("<script>%s</script>" % js)             # 못 그려도 됨 · 요청만 안 나가면
    time.sleep(1)
    assert box.hits == []


def test_other_files_not_drawn(box, monkeypatch):
    monkeypatch.setattr(viewer, "EDGE_S", 12)
    s, b, same = (box.out / "s.txt").as_uri(), (box.out / "b.png").as_uri(), (box.doc / "s.txt").as_uri()
    for body, head in (
            ('<iframe src="%s"></iframe><iframe src="s.txt"></iframe><object data="%s"></object><embed src="%s"><img src="%s"><img src="../other/b.png">' % (s, s, s, b), ""),
            ('<script>location.href="%s"</script>' % s, ""), ('<script>location.href="s.txt"</script>', ""),
            ('<script>location.href="%s"</script>' % same, ""), ("", '<meta http-equiv=refresh content="0;url=%s">' % s),
            ('<img src="b.png">', '<base href="%s/">' % box.out.as_uri())):
        got = box.draw(body, head)
        if got:                                          # 못 그림 (503) = 안 찍힘
            assert "SECRETTXT" not in got[0] and got[1].get(BLUE, 0) == 0, body + head


def test_endless_script_cleans_up(box, monkeypatch):
    tmp = box.d / "t"                                    # 이 시험만의 임시 폴더 (나란히 도는 다른 시험의 엣지 프로필을 세지 않게)
    tmp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(tmp))
    monkeypatch.setattr(viewer, "EDGE_S", 6)
    assert box.draw("<script>for(;;);</script>") is None
    assert glob.glob(str(tmp / "hermes-edge-*")) == [] and list((box.d / "view").iterdir()) == []


def test_utf16_page_phone_width(box):
    f = box.doc / "16.html"
    f.write_bytes(b"\xff\xfe" + "<!doctype html><html><head><meta charset=utf-16></head><body>안녕하세요</body></html>".encode("utf-16-le"))
    import pypdfium2 as pdfium
    viewer.print_html(viewer.page_copy(f, box.d / "c.html", True), box.d / "c.pdf", box.doc)
    doc = pdfium.PdfDocument(str(box.d / "c.pdf"))
    try:
        assert "안녕하세요" in doc[0].get_textpage().get_text_range() and abs(doc.get_page_size(0)[0] - 272) < 2
    finally:
        doc.close()


def test_link_inside_folder_not_followed(box):
    """글 폴더 안 이음 (junction) 으로 딴 폴더 · 서버의 그림을 못 가져옴."""
    subprocess.run(["cmd", "/c", "mklink", "/J", str(box.doc / "이음"), str(box.out)], check=True, capture_output=True)
    _, c, _ = box.draw('<img src="이음/b.png"><img src="빨강 1.png">')
    assert c.get(BLUE, 0) == 0 and c.get(RED, 0) > 1000


def edges(tag):
    """명령줄에 tag 가 든 엣지 수."""
    ps = "@(Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | ? { $_.CommandLine -like '*%s*' }).Count" % tag
    return int(subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=60).stdout.strip() or 0)


def until(fn, s=15):
    end = time.monotonic() + s
    while time.monotonic() < end:
        if fn():
            return True
        time.sleep(0.3)
    return False


def test_edge_ends_with_the_brain(box):
    """인쇄하는 사이 뇌가 꺼져도 (끝없는 스크립트) 엣지가 안 남음."""
    tmp = box.d / "left-edge"
    tmp.mkdir()
    (tmp / "a.html").write_text("<script>for(;;);</script>")
    code = ("import sys, tempfile\nfrom pathlib import Path\nfrom hermes import viewer\nd = Path(sys.argv[1])\ntempfile.tempdir = str(d)\n"
            "viewer.EDGE_S = 60\nviewer.print_html(d / 'a.html', d / 'a.pdf', d)\n")
    pr = subprocess.Popen([getattr(sys, "_base_executable", None) or sys.executable, "-c", code, str(tmp)], cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    # 진짜 파이썬으로 (venv 의 python.exe 는 저를 끄면 자식까지 같이 꺼 줘서 시험이 안 됨)
    tag = tmp.parent.name + "\\" + tmp.name
    try:
        assert until(lambda: edges(tag) > 3, 30)
        time.sleep(4)                                    # 쪽을 받아 스크립트가 돌 때까지 (그 전에 끄면 못 받은 채 저절로 끝남)
        assert edges(tag) > 3
        pr.kill()
        pr.wait(10)
        assert until(lambda: edges(tag) == 0)
    finally:
        pr.kill()
        ps = "Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | ? { $_.CommandLine -like '*%s*' } | %% { Stop-Process -Force -Id $_.ProcessId }" % tag
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=60)
