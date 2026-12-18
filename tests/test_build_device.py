"""가상 기기 화면 빌드 (tools/build_device.py) 와 만든 파일 (hermes/web/device.*) 검사."""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import build_device as bd  # noqa: E402
import release  # noqa: E402

WEB = Path(__file__).resolve().parent.parent / "hermes" / "web"

# 작은 가짜 시안: 기기 화면 (style 1 · script 5) + 바깥 페이지 (style · shell 템플릿) + 로고
# 안쪽 스크립트 · 스타일 · onclick · 뇌에 없는 /api · 실명 · 주석 · 내부 낱말 · 틀(iframe) · 뺄 칸이 섞여 있음
FAKE_DEV = """<!doctype html><html><head>
<meta name="viewport" content="width=device-width">
<!-- 개인 메모: 홍길동 -->
<style>/* 주석 */
#dev { color: red }   /* 끝 주석 */
</style></head>
<body>
<div id="dev"><button id="go" onclick="go()">관제탑 열기</button><span id="who">홍길동</span></div>
<script>const BIG = { face: "data:image/png;base64,AAAA" };</script>
<script>const FACE = 1;</script>
<script>
"use strict";
// 줄 주석: 홍길동
const $ = id => document.getElementById(id);
const ME = ["나", "홍길동", "Hong Gildong"];
function go() { return fetch("/api/state?dev=1&on=1&idle=0").then(r => r.json()) }
function rec() { return fetch("/api/rec", { method: "POST", body: "{}" }) }   /* 뺄 기능 */
function useRec() { return rec() }
const S = "a // 글 안의 빗금", R = /\\/\\*x/g, T = `회사컴 ${1 + 2} /* 템플릿 */`;
setInterval(rec, 1000);
</script>
<script>
function hvKeep() { return useRec() }
function hvGone() { return 2 }
setInterval(hvGone, 500);
</script>
<script>
(() => { const st = document.createElement("style"); st.textContent = `#scr .hv { color: green }
` + Object.entries(AIK).join(""); document.head.appendChild(st) })();
hvKeep();
</script>
</body></html>
"""
FAKE_PAGE = """<!doctype html><html><head>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{--ink:#111;--bg:#fff}
*{box-sizing:border-box}
body{color:var(--ink);background:var(--bg)}
.wrap{display:grid}
.devbox iframe{border:0}
.setbox{color:red}
.talk{animation:tk 1s}
@keyframes tk{to{opacity:.5}}
@media(max-width:900px){.wrap{display:block}.setbox{display:none}}
</style></head><body><div id="app"></div><script>
function shell(base) {
  $('#app').innerHTML = `
  <div class="wrap"><div class="devbox"><iframe src="${base}device"></iframe></div>
  <button class="talk" id="talk">누른 채 말하기</button>
  <div class="setbox">설정 카드</div></div>
`;
  fit();
}
</script></body></html>
"""
PNG = b"\x89PNG\r\n\x1a\nfake"
LOGO = {"claude": PNG}
FAKE_SPEC = {
    "drop": {"ME", "rec"}, "drop_stmt": ("setInterval(rec",), "between": (),
    "edits": (("function useRec() { return rec() }", "function useRec() { return none() }"),),
    "tail_keep": ("hvKeep",), "tail_keep_stmt": ("hvKeep();",), "tail_drop": ("hvGone",),
    "tail_drop_stmt": ("setInterval(hvGone", "(() => { const st"),
    "tail_edits": (("return useRec()", "return useRec() + 1"),),
    "tail_css": ("(() => { const st", "st.textContent = `", "` + Object.entries"), "aik_css": "#scr .ai { color: blue }\n",
    "head": 'function none() {}\nconst rec = none;\nconst LOGO = "__HV_LOGO_CLAUDE__";\n',
    "tail": '$("go").addEventListener("click", go);\n',
    "html_edits": ((' onclick="go()"', ""),), "below": None,
    "page_cut": (('<div class="setbox">', "설정 카드</div>"),),
    "page_edits": (('<div class="devbox"><iframe src="${base}device"></iframe></div>', '<div class="devbox" id="devbox">@@DEVICE@@</div>'),
                   ("누른 채 말하기", "글로 말하기")),
    "page_vars": ("ink", "bg"), "page_dead": ("setbox",), "page_dead_tags": ("iframe",), "page_anims": ("tk",),
    "css": "#x { color: blue }\n", "logos": ("claude",),
}


@pytest.fixture
def scrub(tmp_path):
    p = tmp_path / "scrub.txt"
    p.write_text("# 가짜 실명 목록\n홍길동=\nHong Gildong=HG\n\n", encoding="utf-8")
    return bd.scrub_pairs(str(p))


def _build(scrub, logos=LOGO, dev=FAKE_DEV, page=FAKE_PAGE, **kw):
    return bd.build(dev, page, logos, scrub, dict(FAKE_SPEC, **kw))


def test_scrub_pairs_longest_first(scrub):
    assert scrub == [("Hong Gildong", "HG"), ("홍길동", "")]
    with pytest.raises(bd.BuildError, match="HERMES_SCRUB"):
        bd.scrub_pairs("")


def test_build_fake_source(scrub):
    files, hits = _build(scrub)
    html, js, css = files["device.html"], files["device.js"], files["device.css"]
    assert hits == 1                                   # 남은 실명 = 화면 글 하나 (주석 · 뺀 묶음 것은 이미 없음)
    for s in files.values():
        assert "홍길동" not in s and "Hong Gildong" not in s
        assert bd.MADE in s
    # 안쪽 코드 없음 · 바깥 파일 둘만 · 한 문서 (틀 없음)
    assert "onclick" not in html and "<style" not in html and "<iframe" not in html and "${" not in html
    assert re.findall(r"<script[^>]*>", html) == ['<script src="/web/device.js" defer>']
    assert '<link rel="stylesheet" href="/web/device.css">' in html
    assert "<!--" in html and "개인 메모" not in html
    # 바깥 페이지 = 클래스 · id 에 p2- · 기기 화면이 상자 안에 · 뺄 칸 없음
    assert '<div class="p2-devbox" id="p2-devbox">\n<div id="dev">' in html
    assert '<button class="p2-talk" id="p2-talk">글로 말하기</button>' in html and "설정 카드" not in html
    assert 'content="width=device-width,initial-scale=1"' in html and bd.LOCKED in html
    # 큰 그림 · 얼굴 스크립트는 버림 · 주석 지움 · 글 안의 // /* 는 그대로
    assert "BIG" not in js and "FACE" not in js and "주석" not in js and "뺄 기능" not in js
    assert '"a // 글 안의 빗금"' in js and "/\\/\\*x/g" in js and "/* 템플릿 */" in js
    # 꼬리: 남길 묶음만 · 고친 곳 · 로고 = data URI
    assert "function hvKeep() { return useRec() + 1 }" in js and "hvGone" not in js and "createElement" not in js
    assert 'const LOGO = "data:image/png;base64,iVBORw0KGgpmYWtl";' in js and "__HV_LOGO_" not in js
    # 뇌에 없는 /api 는 빠지고 감싸기가 들어감 · 내부 낱말은 바뀜
    assert "/api/rec" not in js and "/api/state?dev=1" in js
    assert js.index("hermesFetch") < js.index("function go()") < js.index("hvKeep") < js.index('$("go").addEventListener')
    assert "X-Hermes-Web" in js
    assert "관제탑" not in html and "뇌 열기" in html and "PC ${1 + 2}" in js
    # CSS = 바깥 페이지 (p2-) → 기기 → 꼬리에서 꺼낸 것 → 덧붙임
    assert "box-sizing" not in css and "iframe" not in css and "setbox" not in css
    assert ":root{--p2-ink:#111;--p2-bg:#fff}" in css and "body{color:var(--p2-ink);background:var(--p2-bg)}" in css
    assert ".p2-talk{animation:p2tk 1s}" in css and "@keyframes p2tk{" in css
    assert "@media(max-width:900px){\n.p2-wrap{display:block}\n}" in css
    assert css.index(".p2-wrap{display:grid}") < css.index("#dev { color: red }") < css.index("#scr .hv { color: green }")
    assert "#scr .ai { color: blue }" in css and "주석" not in css and css.endswith("#x { color: blue }\n")
    assert bd.check(files, scrub) == []
    assert _build(scrub) == (files, hits)                       # 다시 돌려도 같음


def test_build_stops_on_leftovers(scrub):
    # onclick 을 안 지우면 · 뇌에 없는 /api 가 남으면 · 실명 목록이 없으면 실패
    with pytest.raises(bd.BuildError, match="on\\* 속성"):
        _build(scrub, html_edits=())
    with pytest.raises(bd.BuildError, match="/api/rec"):
        bd.build(FAKE_DEV, FAKE_PAGE, {}, scrub, dict(FAKE_SPEC, drop={"ME"}, drop_stmt=(), edits=(), head="function none() {}\n", logos=()))
    with pytest.raises(bd.BuildError) as e:          # 바꿀 말에 낱말이 그대로 들어 있으면 남음 → 실패
        bd.build(FAKE_DEV, FAKE_PAGE, LOGO, [("홍길동", "홍길동 님")], FAKE_SPEC)
    assert "실명 목록 1 번째 낱말" in str(e.value) and "홍길동" not in str(e.value)   # 낱말 자체는 안 보임
    with pytest.raises(bd.BuildError, match="껍데기 필요"):    # 뺀 rec 을 남은 코드가 부름
        _build(scrub, edits=(), head='function none() {}\nconst LOGO = "__HV_LOGO_CLAUDE__";\n')
    with pytest.raises(bd.BuildError, match="고칠 자리 0 곳"):
        _build(scrub, edits=(("없는 글", ""),))
    with pytest.raises(bd.BuildError, match="정본에 없음"):
        _build(scrub, drop={"ME", "rec", "noSuch"})


def test_build_stops_on_unknown_shape(scrub):
    # 꼬리 묶음은 하나하나 남김 / 뺌이 정해져 있어야 함 · 정해 둔 표시는 다 쓰여야 함
    with pytest.raises(bd.BuildError, match="모름"):
        _build(scrub, tail_keep=())
    with pytest.raises(bd.BuildError, match="꼬리에 없는 표시"):
        _build(scrub, tail_drop=("hvGone", "hvNope"))
    # 바깥 페이지 틀(iframe)이 남으면 · 로고가 없으면 · 기기 화면 꼴이 다르면 멈춤
    with pytest.raises(bd.BuildError, match="iframe"):
        _build(scrub, page_edits=())
    with pytest.raises(bd.BuildError, match="로고"):
        _build(scrub, logos={})
    with pytest.raises(bd.BuildError, match="기기 화면 꼴"):
        _build(scrub, dev=FAKE_DEV.replace("<script>const FACE = 1;</script>\n", ""))


def test_main_needs_scrub(monkeypatch, tmp_path, capsys):
    dev, page, logos = tmp_path / "dev.html", tmp_path / "page.html", tmp_path / "logos"
    dev.write_text(FAKE_DEV, encoding="utf-8")
    page.write_text(FAKE_PAGE, encoding="utf-8")
    logos.mkdir()
    for k in bd.LOGOS:
        (logos / (k + ".png")).write_bytes(PNG)
    monkeypatch.delenv("HERMES_SCRUB", raising=False)
    assert bd.main([str(dev), str(page), str(logos), "--out", str(tmp_path / "out")]) == 1
    assert "HERMES_SCRUB" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_js_tools():
    js = 'const a = 1, b = [2, 3];\nfunction f(x) { return x }\nlet c = { d: a }.d;\n'
    assert [u["names"] for u in bd.units(js)] == [["a", "b"], ["f"], ["c"]]
    assert bd.refs("g(a.b, { c: d }, `${e}`)") == {"g", "a", "d", "e"}
    with pytest.raises(bd.BuildError):
        bd.units("const a = 1\n")                     # ; 없이 끝난 맨 위 문장 = 모르는 꼴


# ---- 저장소에 올라간 device.* (빌드 결과) ----

def _files():
    if not (WEB / "device.html").is_file():
        pytest.skip("hermes/web/device.html 이 아직 없음")
    return {n: (WEB / n).read_text(encoding="utf-8") for n in ("device.html", "device.js", "device.css")}


def test_committed_device_files_pass_check():
    assert bd.check(_files()) == []


def test_committed_device_files_no_inline_code():
    f = _files()
    html = f["device.html"]
    assert re.findall(r"<script[^>]*>", html) == ['<script src="/web/device.js" defer>']
    assert "<style" not in html and not re.search(r"\sstyle\s*=", html)
    assert not re.search(r"\son[a-z]+\s*=", html, re.I) and "javascript:" not in html
    for s in f.values():
        assert "http:" not in s and "https:" not in s
    assert "eval(" not in f["device.js"] and "new Function" not in f["device.js"]


def test_committed_device_js_only_brain_api():
    js = _files()["device.js"]
    used = set(re.findall(r"/api/[\w/]*", js)) - {"/api/"}
    assert used and used <= set(bd.BRAIN_API)
    assert 'h.set("X-Hermes-Web", "1")' in js and "window.fetch = function hermesFetch" in js
    assert bd.LOCKED in _files()["device.html"]


def test_committed_device_files_no_private():
    for name, s in _files().items():
        for rx, what in release.PRIVATE:
            assert not re.search(rx, s), (name, what)
        for w in bd.FORBID:
            assert w not in s, (name, w)


def test_committed_device_touch():
    # 폰 (크롬) 손가락: 두 번 탭 확대 · 글 선택 없음, 휠 · L1 누름 자리 넓힘, 키보드가 올라오면 페이지 높이 줄임
    f = _files()
    css, js = f["device.css"], f["device.js"]
    assert "touch-action: manipulation" in css and "#dev { touch-action: none }" in css
    assert "#pad::after" in css and ".l1hit::after" in css and "form.p2-send button { width: 44px; height: 44px }" in css
    assert "Math.max(r.width / 2 * 0.4, 22)" in js and "visualViewport" in js
    assert "interactive-widget=resizes-content" in f["device.html"]
    for id_ in ("pad", "kEsc", "kVoice", "l1a", "l1b", "p2-talk", "p2-sb", "p2-t", "p2-seg"):
        assert 'id="%s"' % id_ in f["device.html"], id_
