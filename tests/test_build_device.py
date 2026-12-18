"""가상 기기 화면 빌드 (tools/build_device.py) 와 만든 파일 (hermes/web/device.*) 검사."""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import build_device as bd  # noqa: E402
import release  # noqa: E402

WEB = Path(__file__).resolve().parent.parent / "hermes" / "web"

# 작은 가짜 정본: 안쪽 스크립트 · 스타일 · onclick · 뇌에 없는 /api · 실명 · 주석 · 내부 낱말
FAKE = """<!doctype html><html><head>
<meta name="viewport" content="width=device-width">
<!-- 개인 메모: 홍길동 -->
<style>/* 주석 */
#dev { color: red }   /* 끝 주석 */
</style></head>
<body>
<div id="dev"><button id="go" onclick="go()">관제탑 열기</button><span id="who">홍길동</span></div>
<script>const BIG = { face: "data:image/png;base64,AAAA" };</script>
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
</body></html>
"""
FAKE_SPEC = {
    "drop": {"ME", "rec"}, "drop_stmt": ("setInterval(rec",), "between": (),
    "edits": (("function useRec() { return rec() }", "function useRec() { return none() }"),),
    "head": "function none() {}\nconst rec = none;\n",
    "tail": '$("go").addEventListener("click", go);\n',
    "html_edits": ((' onclick="go()"', ""),), "below": None, "css": "#x { color: blue }\n",
}


@pytest.fixture
def scrub(tmp_path):
    p = tmp_path / "scrub.txt"
    p.write_text("# 가짜 실명 목록\n홍길동=\nHong Gildong=HG\n\n", encoding="utf-8")
    return bd.scrub_pairs(str(p))


def test_scrub_pairs_longest_first(scrub):
    assert scrub == [("Hong Gildong", "HG"), ("홍길동", "")]
    with pytest.raises(bd.BuildError, match="HERMES_SCRUB"):
        bd.scrub_pairs("")


def test_build_fake_source(scrub):
    files, hits = bd.build(FAKE, scrub, FAKE_SPEC)
    html, js, css = files["device.html"], files["device.js"], files["device.css"]
    assert hits == 1                                   # 남은 실명 = 화면 글 하나 (주석 · 뺀 묶음 것은 이미 없음)
    for s in files.values():
        assert "홍길동" not in s and "Hong Gildong" not in s
        assert bd.MADE in s
    # 안쪽 코드 없음 · 바깥 파일 둘만
    assert "onclick" not in html and "<style" not in html
    assert re.findall(r"<script[^>]*>", html) == ['<script src="/web/device.js" defer>']
    assert '<link rel="stylesheet" href="/web/device.css">' in html
    assert "<!--" in html and "개인 메모" not in html
    # 첫 스크립트 (큰 그림 자료) 는 버림 · 주석 지움 · 글 안의 // /* 는 그대로
    assert "BIG" not in js and "주석" not in js and "뺄 기능" not in js
    assert '"a // 글 안의 빗금"' in js and "/\\/\\*x/g" in js and "/* 템플릿 */" in js
    # 뇌에 없는 /api 는 빠지고 감싸기가 들어감 · 내부 낱말은 바뀜
    assert "/api/rec" not in js and "/api/state?dev=1" in js
    assert js.index("hermesFetch") < js.index("function go()") and "X-Hermes-Web" in js
    assert "관제탑" not in html and "뇌 열기" in html and "PC ${1 + 2}" in js
    assert '$("go").addEventListener("click", go);' in js
    assert "주석" not in css and "#dev { color: red }" in css and css.endswith("#x { color: blue }\n")
    assert bd.check(files, scrub) == []
    assert bd.build(FAKE, scrub, FAKE_SPEC) == (files, hits)       # 다시 돌려도 같음


def test_build_stops_on_leftovers(scrub):
    # onclick 을 안 지우면 · 뇌에 없는 /api 가 남으면 · 실명 목록이 없으면 실패
    with pytest.raises(bd.BuildError, match="on\\* 속성"):
        bd.build(FAKE, scrub, dict(FAKE_SPEC, html_edits=()))
    with pytest.raises(bd.BuildError, match="/api/rec"):
        bd.build(FAKE, scrub, dict(FAKE_SPEC, drop={"ME"}, drop_stmt=(), edits=(), head="function none() {}\n"))
    with pytest.raises(bd.BuildError) as e:          # 바꿀 말에 낱말이 그대로 들어 있으면 남음 → 실패
        bd.build(FAKE, [("홍길동", "홍길동 님")], FAKE_SPEC)
    assert "실명 목록 1 번째 낱말" in str(e.value) and "홍길동" not in str(e.value)   # 낱말 자체는 안 보임
    with pytest.raises(bd.BuildError, match="껍데기 필요"):
        bd.build(FAKE, scrub, dict(FAKE_SPEC, edits=(), head="function none() {}\n"))   # 뺀 rec 을 남은 코드가 부름
    with pytest.raises(bd.BuildError, match="고칠 자리 0 곳"):
        bd.build(FAKE, scrub, dict(FAKE_SPEC, edits=(("없는 글", ""),)))
    with pytest.raises(bd.BuildError, match="정본에 없음"):
        bd.build(FAKE, scrub, dict(FAKE_SPEC, drop={"ME", "rec", "noSuch"}))


def test_main_needs_scrub(monkeypatch, tmp_path, capsys):
    src = tmp_path / "src.html"
    src.write_text(FAKE, encoding="utf-8")
    monkeypatch.delenv("HERMES_SCRUB", raising=False)
    assert bd.main([str(src), "--out", str(tmp_path / "out")]) == 1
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
