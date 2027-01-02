"""가상 기기 화면 빌드 (tools/build_device.py) 와 만든 파일 (hermes/web/device.*) 검사."""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import build_device as bd  # noqa: E402
import release  # noqa: E402

WEB = Path(__file__).resolve().parent.parent / "hermes" / "web"

# 작은 가짜 시안: 기기 화면 (style 1 · script 5) + 바깥 페이지 (viewport 만 씀) + 로고
# 안쪽 스크립트 · 스타일 · onclick · 뇌에 없는 /api · 실명 · 주석 · 내부 낱말 · 맨 위 * 규칙 · Tailwind 와 겹치는 애니메이션이 섞여 있음
FAKE_DEV = """<!doctype html><html><head>
<meta name="viewport" content="width=device-width">
<!-- 개인 메모: 홍길동 -->
<style>/* 주석 */
* { margin: 0 }
#dev { color: red; animation: pulse 1s }   /* 끝 주석 */
@keyframes pulse { 50% { opacity: .3 } }
#kL1.mupulse i { opacity: 1 }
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
function rec() { return fetch("/api/upload", { method: "POST", body: "{}" }) }   /* 뺄 기능 */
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
    "frame": bd.FRAME, "reset_css": "#reset { all: revert }\n", "stars": 1, "keyframes": (("pulse", "hvpulse"),),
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
    # 안쪽 코드 없음 · 정해 둔 바깥 파일만 (기기 · 바깥 화면 React) · 한 문서 (틀 없음)
    assert "onclick" not in html and "<style" not in html and "<iframe" not in html and "${" not in html
    assert re.findall(r"<script[^>]*>", html) == ['<script src="/web/device.js" defer>', '<script type="module" src="/web/device-ui.js">']
    assert re.findall(r'<link rel="stylesheet"[^>]*>', html) == ['<link rel="stylesheet" href="/web/device.css">',
                                                               '<link rel="stylesheet" href="/web/device-ui.css">']
    assert html.index("device.css") < html.index("device-ui.css")          # 층 순서 선언이 먼저 읽힘
    assert "<!--" in html and "개인 메모" not in html
    # 틀 = 머리 · 기기 상자 · 옆 칸 · 키 안내 (React 자리), 바깥 페이지 마크업 · CSS 는 안 씀
    assert '<div class="hd-dev"><div class="p2-devbox" id="p2-devbox">\n<div id="dev">' in html
    for i in bd.UI_MOUNTS:
        assert html.count('id="%s"></' % i) == 1, i
    assert "글로 말하기" not in html and "talk" not in html and "설정 카드" not in html and "p2-wrap" not in css
    assert 'content="width=device-width,initial-scale=1"' in html and bd.LOCKED in html
    assert '<meta name="color-scheme" content="light dark">' in html
    # 큰 그림 · 얼굴 스크립트는 버림 · 주석 지움 · 글 안의 // /* 는 그대로
    assert "BIG" not in js and "FACE" not in js and "주석" not in js and "뺄 기능" not in js
    assert '"a // 글 안의 빗금"' in js and "/\\/\\*x/g" in js and "/* 템플릿 */" in js
    # 꼬리: 남길 묶음만 · 고친 곳 · 로고 = data URI
    assert "function hvKeep() { return useRec() + 1 }" in js and "hvGone" not in js and js.count("createElement") == bd.SHIM.count("createElement")   # 감싸기 (잠금 화면 숫자 칸) 몫만
    assert 'const LOGO = "data:image/png;base64,iVBORw0KGgpmYWtl";' in js and "__HV_LOGO_" not in js
    # 뇌에 없는 /api 는 빠지고 감싸기가 들어감 · 내부 낱말은 바뀜
    assert "/api/upload" not in js and "/api/state?dev=1" in js
    assert js.index("hermesFetch") < js.index("function go()") < js.index("hvKeep") < js.index('$("go").addEventListener')
    assert "X-Hermes-Web" in js
    assert "관제탑" not in html and "뇌 열기" in html and "PC ${1 + 2}" in js
    # CSS = 통째로 한 층: 되돌림 → 기기 (* 는 상자 안으로 · pulse 는 hvpulse) → 꼬리에서 꺼낸 것 → 덧붙임
    assert css.split("\n", 1)[1].startswith(bd.LAYERS + "@layer hermes-device {\n#reset { all: revert }\n")
    assert ":where(#p2-devbox), :where(#p2-devbox) * { margin: 0 }" in css and "\n* {" not in css
    assert "#dev { color: red; animation: hvpulse 1s }" in css and "@keyframes hvpulse {" in css
    assert "#kL1.mupulse i" in css and not re.search(r"(?<![\w-])pulse(?![\w-])", css)
    assert css.index("#reset") < css.index("#dev { color: red") < css.index("#scr .hv { color: green }")
    assert "#scr .ai { color: blue }" in css and "주석" not in css and css.endswith("#x { color: blue }\n}\n")
    assert bd.check(files, scrub) == []
    assert _build(scrub) == (files, hits)                       # 다시 돌려도 같음


def test_build_stops_on_leftovers(scrub):
    # onclick 을 안 지우면 · 뇌에 없는 /api 가 남으면 · 실명 목록이 없으면 실패
    with pytest.raises(bd.BuildError, match="on\\* 속성"):
        _build(scrub, html_edits=())
    with pytest.raises(bd.BuildError, match="/api/upload"):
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
    # 틀에 기기 자리가 없으면 · * 규칙 · 애니메이션 이름 수가 다르면 · viewport 가 없으면 · 로고가 없으면 · 기기 화면 꼴이 다르면 멈춤
    with pytest.raises(bd.BuildError, match="기기 자리"):
        _build(scrub, frame="<div></div>")
    with pytest.raises(bd.BuildError, match="\\* 규칙"):
        _build(scrub, stars=2)
    with pytest.raises(bd.BuildError, match="애니메이션 이름"):
        _build(scrub, keyframes=(("nope", "x"),))
    with pytest.raises(bd.BuildError, match="viewport"):
        _build(scrub, page=FAKE_PAGE.replace('<meta name="viewport"', '<meta name="x"'))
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
    assert re.findall(r"<script[^>]*>", html) == ['<script src="/web/device.js" defer>', '<script type="module" src="/web/device-ui.js">']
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
    # 1.4.5: 새 세션 (/api/new) = 옆 칸 「＋ 새 세션」 탭만 (기기 화면엔 없음) · 녹음 · 사진 · 말 · 게임 경로 · 옛 X-Hermes 머리말은 감싸기에서 지움
    assert set(bd.BRAIN_API) == {"/api/state", "/api/session", "/api/settings", "/api/tell", "/api/new", "/api/stop", "/api/answer",
                                 "/api/voice", "/api/photo", "/api/meet/start", "/api/meet/chunk", "/api/meet/stop",
                                 "/api/rec", "/api/games", "/api/games/rom", "/api/games/file", "/api/view", "/api/view/page",
                                 "/api/pc/sessions", "/api/pc/pick",      # 1.4.7: 옆 칸 「세션 더하기」 (가상 기기만)
                                 "/api/push", "/api/push/sub", "/api/push/off", "/api/push/test", "/api/push/pin", "/api/push/login",   # 1.4.12: 폰 알림 (가상 기기만)
                                 "/api/meet/live", "/api/bell", "/api/phrases", "/api/pc/key",                  # 1.4.23: 회의 자막 · 끝나면 알림
                                 "/api/cut", "/api/outbox/cancel",       # 1.5.0: 끼어들기 · 대기열 말 빼기
                                 "/api/msgs", "/api/msgs/seen", "/api/msgs/hand", "/api/drafts/send", "/api/drafts/drop",
                                 "/api/recs/hand", "/api/gal/hand",      # 1.6.0: 받은 말 · 답장 · 녹음 · 사진 넘기기
                                 "/api/callhide"}                        # 1.6.26: 통화 상대 숨기기
    assert js.count("/api/pc/sessions") == 1 and js.count("/api/pc/pick") == 1
    assert js.count("/api/new") == 1 and 'h.delete("X-Hermes")' in js     # 허용 목록에만 (기기 화면 코드는 안 부름)
    assert not re.search(r'"X-Hermes"\s*[:\]]', js) and js.count('"X-Hermes"') == 1
    # 이진 본문 (말 · 사진 · 녹음 조각 · 세이브) 은 제 Content-Type 그대로: json 은 본문이 있고 Content-Type 이 없을 때만
    assert 'if (o.body != null && !h.has("Content-Type")) h.set("Content-Type", "application/json");' in js


def test_committed_device_apps():
    # 기기 칸 = [PC 세션들..., 녹음, 게임, 카메라, 갤러리, 설정] · 「새 세션」 칸 없음 · 세션 0 개면 첫 칸 = 녹음
    js = _files()["device.js"]
    kinds = re.search(r"const TABS = \[\n((?:  \{ k: \"\w+\".*\n)+)\];", js)
    assert kinds and re.findall(r'k: "(\w+)"', kinds.group(1)) == ["rec", "game", "cam", "gal", "set"]
    sync = js[js.index("function hvAiSync() {"):]
    sync = sync[:sync.index("\n}\n")]
    assert 'apps = TABS.filter(t => t.k !== "muse")' in sync and "...mid" in sync and "...apps" in sync
    # 「새 세션」 줄은 옛 claude 칸 목록에만 있음 (그 칸이 없어 안 그려짐) · 사진 보낼 세션 고르기에도 없음
    assert 'k: "new"' not in js and 'k: "claude"' not in js and "새 세션으로" not in js
    assert "newSession = none" in js and not re.search(r"function newSession\(", js)
    # 시안 2 의 네 앱 코드가 살아 있음
    for k in ("function recStart(", "function recStop(", "function fetchRec(", "function recAct(",
              'import("/emu/mgba.js")', "function camShoot(", "function photoSendSess(", "indexedDB.open("):
        assert k in js, k
    # 뺀 것: 스캔 · QR · 폰 · PC 로 보내기 · 받은 일 · 카톡 · 메일 카드 · 사용량 (그리는 코드의 갈래는 남아도 들어갈 길이 없음)
    for gone in ("function qrLoop(", "function photoToPc(", "function photoToPhone(", "function chatFeed(", "function mailHead(",
                 "function usageList(", "function multiSend("):
        assert gone not in js, gone
    assert 'const CAM_MODES = [["photo", "사진"]],' in js
    assert re.search(r"const usageList = nothing\b", js) and re.search(r"\bqrLoop = none\b", js)


def test_committed_device_l1():
    # L1 (키보드 L) = 누른 채 말하기 · 0.45 초보다 짧게 = 바깥 글 입력칸
    js = _files()["device.js"]
    assert "l1.t = Date.now();" in js and "if (Date.now() - (l1.t || 0) < TALK_MS) hdTalk();" in js
    assert "function hvTell(sid, text, spoken)" in js
    assert re.search(r'post\("/api/voice"|"/api/voice"', js)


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
    assert "#pad::after" in css and ".l1hit::after" in css
    assert "Math.max(r.width / 2 * 0.4, 22)" in js
    assert "interactive-widget=resizes-content" in f["device.html"]
    for id_ in ("pad", "kEsc", "kVoice", "l1a", "l1b"):
        assert 'id="%s"' % id_ in f["device.html"], id_


def test_committed_device_outer_ui_is_react():
    # 바깥 화면 (머리 · 글로 말하기 · 키 안내 · 대화 칸) 은 device.* 에서 빠지고 React (device-ui.*) 자리만 남음
    f = _files()
    html, js, css = f["device.html"], f["device.js"], f["device.css"]
    for gone in ("p2-talk", "p2-sb", "p2-t\"", "p2-seg", "p2-wrap", "p2-chat"):
        assert gone not in html and gone not in js and gone not in css, gone
    assert "글로 말하기" not in html                  # 기기 화면 안 L1 안내 글 (device.js) 은 그대로
    assert not re.search(r"\bp2(Chat|Focus|Talk|Seg)\b", js)
    assert html.count('id="p2-devbox"') == 1 and all(html.count('id="%s"' % i) == 1 for i in bd.UI_MOUNTS)
    assert '<link rel="stylesheet" href="/web/device-ui.css">' in html
    assert html.index('href="/web/device.css"') < html.index('href="/web/device-ui.css"')
    assert css.split("\n", 1)[1].startswith(bd.LAYERS + "@layer hermes-device {\n")


def test_committed_device_bridge():
    # React 와 기기 사이 다리 하나: window.HermesDevice (HV · HV_* 와 안 겹침)
    js = _files()["device.js"]
    assert js.count("window.HermesDevice = Object.freeze({") == 1
    for k in ("snapshot()", "subscribe(fn)", "select(id)", "send: hdSend", "answer: hdAnswer", "cancel()", "logo(kind)",
              "files(text)", "open: hdOpen", "view: hdView()"):
        assert k in js, k
    # tabs = 세션만 (select("") = 새 세션 없음) · 세션이 없으면 보내기 = nosession · 앱 칸이면 옆 칸 = 마지막 세션
    assert "select(id) { if (id) hvGo(hdStr(id)) }" in js
    assert 'error: "nosession"' in js and "HD.lastSid" in js
    assert 'window.dispatchEvent(new Event("hermesdevice"))' in js
    assert not re.search(r"\b(HV|HV_\w+)\s*=\s*window\.HermesDevice", js)
    src = (WEB.parent.parent / "web-src" / "src" / "device-ui" / "bridge.ts").read_text(encoding="utf-8")
    for k in ("snapshot", "subscribe", "select", "send", "answer", "cancel", "logo", "files", "open"):
        assert re.search(r"\b%s\(" % k, src), k
    ui = WEB.parent.parent / "web-src" / "src" / "device-ui"
    tabs = (ui / "session-tabs.tsx").read_text(encoding="utf-8")
    # 1.4.5: 맨 앞 「＋ 새 세션」 탭 (옆 칸만) · 기기 칸을 ""로 고르지 않음 · /api/new 는 옆 칸 본체 한 곳에서만
    assert "PlusIcon" in tabs and "새 세션" in tabs and 'select("")' not in tabs
    calls = [f.name for f in ui.rglob("*.ts*") if 'fetch("/api/new"' in f.read_text(encoding="utf-8")]
    assert calls == ["side-panel.tsx"], calls


def test_committed_device_logo_by_kind():
    # 더한 클로드 계정 (id = claude2:…) 도 클로드 로고: 줄의 agent (종류) 를 먼저, 없을 때만 id 앞부분
    js = _files()["device.js"]
    assert re.search(r"function hvKind\(id\) \{[^\n]*s\.agent", js)
    assert "function hvAi(id) { const k = hvKind(id);" in js


def _css_names(css):
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    cls = set()
    for sel in re.findall(r"([^{}@;]+)\{", css):
        cls |= {c.replace("\\", "") for c in re.findall(r"\.((?:\\.|[\w-])+)", sel)}
    return cls, set(re.findall(r"@keyframes\s+([\w-]+)", css))


def test_committed_device_css_no_clash_with_ui():
    # 기기 CSS 와 바깥 화면 CSS (Tailwind) 가 같은 문서: 애니메이션 이름 · 기기가 쓰는 클래스가 안 겹쳐야 함
    ui = WEB / "device-ui.css"
    if not ui.is_file():
        pytest.skip("hermes/web/device-ui.css 이 아직 없음")
    f = _files()
    dcls, dkf = _css_names(f["device.css"])
    ucls, ukf = _css_names(ui.read_text(encoding="utf-8"))
    assert not dkf & ukf
    # 기기 CSS 의 클래스 중 Tailwind 와 겹치는 건 "group" 하나 (Tailwind 는 :where(.group) 안 꼴로만 씀 → 모양 없음)
    assert dcls & ucls <= {"group"}
    assert not re.search(r"(^|[},])\s*\.group\s*\{", ui.read_text(encoding="utf-8"))


def test_committed_web_one_brand_orange():
    """주황은 로고와 같은 #E8590C 하나 (01/02 결정). 옛 밝은 주황 #FF8C42 가 다시 들어오면 잡음."""
    old = re.compile(r"#ff8c42|rgba?\(\s*255\s*,\s*140\s*,\s*66\b", re.I)
    hit = [f.name for f in sorted(WEB.glob("*.*")) if f.suffix in (".css", ".js", ".html") and old.search(f.read_text(encoding="utf-8"))]
    assert hit == []
    assert ".a-cl { --ac: #e8590c;" in (WEB / "device.css").read_text(encoding="utf-8")


def test_committed_device_doc_viewer():
    # 1.4 답 속 파일 뷰어: 기기 화면은 뇌가 그린 쪽 그림 (JPEG) 만 받아 보여 줌 (iframe · 브라우저 PDF 뷰어 금지 = 실물과 같음)
    js = _files()["device.js"]
    for k in ("const DOC_RX = ", "function docFiles(text)", "function docOpen(sid, f)", "async function docLoad(c)",
              "function pdfDraw(c, view)", "function pdfMove(c, dx, dy)", "function pdfZoom(c, ax, ay)"):
        assert k in js, k
    assert "/api/view?sid=" in js and "/api/view/page?id=" in js
    assert "<iframe" not in js and "<embed" not in js and "application/pdf" not in js
    assert re.search(r"\[360, 720, 1080\]", js)
    # 경로 찾기: 백틱 · 링크 · 슬래시 · UNC 를 원문 글자 그대로, 겹친 것 하나로
    rx = re.compile(re.search(r"const DOC_RX = /(.+?)/gi;", js).group(1), re.I)
    text = "봐요 `C:\\Work\\a b (1).pdf` · [안](C:/Work/site.HTML) · \\\\nas\\공유\\x.png · C:\\Work\\a b (1).pdf · C:\\x.docx"
    assert [m.group(0) for m in rx.finditer(text)] == ["C:\\Work\\a b (1).pdf", "C:/Work/site.HTML", "\\\\nas\\공유\\x.png", "C:\\Work\\a b (1).pdf"]
    ui = WEB.parent.parent / "web-src" / "src" / "device-ui" / "chat" / "file-list.tsx"
    src = ui.read_text(encoding="utf-8")
    assert '@/components/ui/item"' in src and '@/components/ui/spinner"' in src and '@/components/ui/alert"' in src
    # 1.4.10: 옆 칸 파일 = 큰 창 뷰어 (폰에서 기기 화면이 작아서). 쪽 그림은 X-Hermes-Web 머리말로 fetch, 기기 화면 열기는 창 안 단추
    assert "onClick={() => setOpen(f)}" in src and "<DocViewer sid={sid} file={open}" in src
    dv = (ui.parent / "doc-viewer.tsx").read_text(encoding="utf-8")
    assert "device()?.open(sid, file.path)" in dv and '"X-Hermes-Web": "1"' in dv and "/api/view/page?id=" in dv
    assert "const WIDTHS = [360, 720, 1080, 1440, 2160]" in dv and "DOC_WS = [360, 720, 1080, 1440, 2160]" in js


def test_committed_device_ask_answers():
    # 1.4 객관식 (AskUserQuestion): 세션 칸 · 옆 칸 모두 질문을 하나씩 받아 다 답하면 /api/answer {id, answers: {질문 글: 보기}} 한 번
    # (뇌는 모든 질문의 답을 한꺼번에 받음 · /api/tell 로 보내면 물음이 안 풀림). 여러 고르기 = 「, 」 로 이음
    js = _files()["device.js"]
    assert "queueSend({ r, body: { id: r.id, answers: Object.assign({}, A.ans) }" in js
    assert 'A.ans[q.q] = ' in js and '.join(", ")' in js
    assert 'toast("질문에 먼저 답해 줘 (선택지)")' in js
