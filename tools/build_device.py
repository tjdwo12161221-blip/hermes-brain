"""가상 기기 화면 만들기: 디자인 시안 2 (기기 화면) → hermes/web/device.html · device.js · device.css

  HERMES_SCRUB=<지울 실명 목록 파일> python tools/build_device.py <기기 html> <바깥 페이지 html> <로고 폴더> [--out 폴더]

  기기 html     = 시안 2 빌더가 만든 기기 화면 (style 1 · script 5 = 머리 · 얼굴 그림 · 정본 · 꼬리 · 시안 2 꼬리)
  바깥 페이지   = 시안 2 바깥 페이지 원본 (viewport 만 씀. 바깥 화면은 1.2 부터 React = web-src/src/device-ui)
  로고 폴더     = claude.png · gemini.png (data URI 로 넣음)

실명 목록 = 줄마다 「찾을=바꿀」 (= 없으면 지우기, # 줄은 건너뜀). 내용은 메모리에서만 씀 — 출력 · 로그에 안 냄.
다시 돌리면 같은 결과. 하는 일:
  1. 기기 화면을 한 문서 틀 (머리 · 기기 · 옆 칸) 에 (틀에 못 넣음 = frame-ancestors 'none'). 스타일 · 스크립트는 바깥 파일로,
     주석 지움. 머리 · 옆 칸 = React 자리 (/web/device-ui.js · device-ui.css 가 채움)
  2. 칸 = [뇌 세션 하나에 칸 하나..., 녹음, 게임, 카메라, 갤러리, 설정] (세션이 없으면 맨 앞 = 녹음) · 전환 키 = 세션 칸 ↔ 앱 칸.
     뮤즈 · 음악 · 받은 일 · 사용량 · 스캔 · QR · 폰으로 · PC 로 · 푸시 · 통화 숨기기는 뺌
     = 맨 위 수준 선언째 빼고 빈 껍데기 (STUBS) 로. 남은 코드가 부르는 이름은 다 껍데기에 있어야 함 (빌드가 셈)
  3. 꼬리 스크립트의 맨 위 묶음은 하나하나 남김 / 뺌 중 하나로 정해 둠 (모르는 묶음 = 멈춤)
  4. 바깥 화면과 잇는 다리 = window.HermesDevice 하나 (세션 목록 · 지금 세션 · select · send · answer · cancel · subscribe).
     글 = 바깥 글 입력칸 → /api/tell. L1 · 키보드 L = 누르는 동안 말하기 (/api/voice → 시안 2 규칙), 짧게 = 그 글 입력칸으로
  5. 같은 곳 /api/ 요청 = 머리말 X-Hermes-Web: 1 (fetch 감싸기 하나, X-Hermes 는 지움) · 뇌에 없는 /api 는 안 보냄 · 401 = 안내 한 줄
  6. device.css 는 통째로 @layer hermes-device (Tailwind base 뒤 · utilities 앞). 기기 상자 안은 all: revert 로
     Tailwind 기본값 (preflight) 을 걷어 내 예전 모양 그대로, 기기의 * 규칙은 기기 상자 안으로만,
     Tailwind 와 겹치는 애니메이션 이름 (pulse) 은 바꿈
  7. 검사 (check): 안쪽 스크립트 · 스타일 · on* · style= · javascript: · 바깥 주소 · eval · 뇌에 없는 /api ·
     정해 둔 것 밖 스크립트 · 스타일 파일 · release.py 개인 정보 꼴 · 내부 낱말 · 실명 · id 겹침 → 하나라도 있으면 실패
"""
import argparse
import base64
import hashlib
import importlib.util
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "hermes" / "web"
MADE = "tools/build_device.py 로 만든 파일, 손으로 고치지 말 것"
BRAIN_API = ("/api/state", "/api/session", "/api/settings", "/api/tell", "/api/new", "/api/stop", "/api/answer",
             "/api/voice", "/api/photo", "/api/meet/start", "/api/meet/chunk", "/api/meet/stop", "/api/meet/live", "/api/rec",
             "/api/games", "/api/games/rom", "/api/games/file", "/api/view", "/api/view/page",
             "/api/pc/sessions", "/api/pc/pick",       # 이 둘 = 가상 기기 옆 칸만 (기기 문엔 없음)
             "/api/push", "/api/push/sub", "/api/push/off", "/api/push/test", "/api/push/pin", "/api/push/login",
             "/api/bell", "/api/phrases", "/api/pc/key",                              # 1.4.23 끝나면 알림   # 1.4.12 폰 알림 (가상 기기만, 머리 줄 「알림」)
             "/api/outbox/cancel", "/api/cut",                                        # 1.5 보낼 말 취소 · 끼어들기
             "/api/msgs", "/api/msgs/seen", "/api/msgs/hand", "/api/drafts/send", "/api/drafts/drop",   # 1.6 텔레 · 메일 · 답장
             "/api/recs/hand", "/api/gal/hand",                                       # 1.6 녹음 · 사진 넘기기
             "/api/callhide")                                                         # 1.6.26 통화 상대 숨기기
LOCKED = "로그인이 필요해요"
LOGOS = ("claude", "gemini")
# 화면 글에서 바꿀 내부 낱말 (긴 것 먼저) · 바꾼 뒤 남으면 실패. 뇌와의 연결 = 「뇌」, 그 밖 = PC
WORDS = (("회사컴 관제탑", "뇌"), ("회사컴이", "PC가"), ("관제탑", "뇌"), ("회사컴에 못", "뇌에 못"), ("회사컴 응답", "뇌 응답"),
         ("회사컴 연결", "뇌 연결"), ("회사컴", "PC"), ("카톡", "톡"))
FORBID = ("관제탑", "회사컴", "카톡", "뮤즈")


class BuildError(Exception):
    pass


# ── JS 토큰 나누기 (문자열 · 템플릿 · 정규식 · 주석을 가려 주석만 지우고 맨 위 선언을 찾으려고) ──
WORD = re.compile(r"[A-Za-z_$\u0080-￿][\w$\u0080-￿]*")
NUM = re.compile(r"\d[\w.]*|\.\d\w*")
RX_KW = {"return", "typeof", "instanceof", "in", "of", "new", "delete", "void", "throw", "case", "do", "else", "yield", "await"}
WS = " \t\r\n\f\v﻿"


def _line(s, i):
    return s.count("\n", 0, i) + 1


def _str_end(s, i):
    q, i = s[i], i + 1
    while i < len(s):
        c = s[i]
        if c == "\\":
            i += 2
            continue
        if c == q:
            return i + 1
        if c == "\n":
            break
        i += 1
    raise BuildError("문자열이 안 끝남 (%d 줄)" % _line(s, i))


def _tmpl_parts(s, i):
    """템플릿 `…` 의 끝 자리 + ${ } 안쪽 범위들."""
    i, parts = i + 1, []
    while i < len(s):
        c = s[i]
        if c == "\\":
            i += 2
            continue
        if c == "`":
            return i + 1, parts
        if s.startswith("${", i):
            _, j = lex(s, i + 2, until_brace=True)
            parts.append((i + 2, j))
            i = j + 1
            continue
        i += 1
    raise BuildError("템플릿이 안 끝남 (%d 줄)" % _line(s, i))


def _rx_end(s, i):
    j, cls = i + 1, False
    while j < len(s):
        c = s[j]
        if c == "\n":
            return None
        if c == "\\":
            j += 2
            continue
        if cls:
            cls = c != "]"
        elif c == "[":
            cls = True
        elif c == "/":
            j += 1
            while j < len(s) and s[j].isalpha():
                j += 1
            return j
        j += 1
    return None


def lex(s, i=0, until_brace=False):
    """→ ([(종류, 시작, 끝)], 끝 자리). 종류 = ws · com · str · tmpl · rx · word · num · p (한 글자)"""
    out, depth, prev, n = [], 0, None, len(s)
    while i < n:
        c = s[i]
        if c in WS:
            j = i + 1
            while j < n and s[j] in WS:
                j += 1
            out.append(("ws", i, j))
            i = j
            continue
        if s.startswith("//", i):
            j = s.find("\n", i)
            j = n if j < 0 else j
            out.append(("com", i, j))
            i = j
            continue
        if s.startswith("/*", i):
            j = s.find("*/", i + 2)
            if j < 0:
                raise BuildError("주석이 안 끝남 (%d 줄)" % _line(s, i))
            out.append(("com", i, j + 2))
            i = j + 2
            continue
        if c in "'\"":
            j = _str_end(s, i)
            out.append(("str", i, j))
            prev, i = ("str", ""), j
            continue
        if c == "`":
            j, _ = _tmpl_parts(s, i)
            out.append(("tmpl", i, j))
            prev, i = ("tmpl", ""), j
            continue
        if c == "/" and (prev is None or (prev[0] == "p" and prev[1] not in ")]}")
                         or (prev[0] == "word" and prev[1] in RX_KW)):
            j = _rx_end(s, i)
            if j:
                out.append(("rx", i, j))
                prev, i = ("rx", ""), j
                continue
        m = WORD.match(s, i)
        if m:
            out.append(("word", i, m.end()))
            prev, i = ("word", m.group()), m.end()
            continue
        if c.isdigit() or (c == "." and i + 1 < n and s[i + 1].isdigit()):
            m = NUM.match(s, i)
            out.append(("num", i, m.end()))
            prev, i = ("num", ""), m.end()
            continue
        if until_brace:
            if c == "{":
                depth += 1
            elif c == "}":
                if not depth:
                    return out, i
                depth -= 1
        out.append(("p", i, i + 1))
        prev, i = ("p", c), i + 1
    if until_brace:
        raise BuildError("${ 가 안 끝남")
    return out, i


def strip_js(js):
    """주석 지우기 → 줄 끝 공백 · 빈 줄 정리 (문자열 · 템플릿 안은 그대로). 여러 줄 주석은 줄 바뀜 하나로 (ASI)."""
    toks, _ = lex(js)
    s = "".join(("\n" if "\n" in js[a:b] else (" " if js[a:b].startswith("/*") else "")) if k == "com" else js[a:b]
                for k, a, b in toks)
    toks, _ = lex(s)
    return "".join(("\n" + s[a:b].rsplit("\n", 1)[1]) if k == "ws" and "\n" in s[a:b] else s[a:b]
                   for k, a, b in toks).strip() + "\n"


def strip_css(css):
    out, i, n = [], 0, len(css)
    while i < n:
        c = css[i]
        if c in "'\"":
            j = css.find(c, i + 1)
            j = n if j < 0 else j + 1
            out.append(css[i:j])
            i = j
        elif css.startswith("/*", i):
            j = css.find("*/", i + 2)
            if j < 0:
                raise BuildError("CSS 주석이 안 끝남")
            i = j + 2
        else:
            out.append(c)
            i += 1
    lines = [ln.rstrip() for ln in "".join(out).split("\n")]
    return "\n".join(ln for ln in lines if ln.strip()) + "\n"


def _sig(js, toks):
    return [(k, a, b, js[a:b]) for k, a, b in toks if k not in ("ws", "com")]


def units(js):
    """맨 위 수준 문장 묶음 (깊이 0 에서 줄이 바뀌면 끝) → [{text, names, line}]"""
    toks, _ = lex(js)
    res, depth, start = [], 0, None

    def close(end):
        text = js[start:end]
        sig = _sig(text, lex(text)[0])
        if sig[-1][3] not in (";", "}"):
            raise BuildError("맨 위 문장이 ; · } 로 안 끝남 (%d 줄)" % _line(js, start))
        res.append({"text": text, "names": _names(sig, _line(js, start)), "line": _line(js, start)})

    for k, a, b in toks:
        t = js[a:b]
        if k == "ws":
            if depth == 0 and start is not None and "\n" in t:
                close(a)
                start = None
            continue
        if k == "com":
            continue
        if start is None:
            start = a
        if k == "p" and t in "{([":
            depth += 1
        elif k == "p" and t in "})]":
            depth -= 1
    if depth:
        raise BuildError("괄호 짝이 안 맞음")
    if start is not None:
        close(len(js))
    return res


def _names(sig, line):
    names, depth, at, decl, want = [], 0, True, False, False
    for i, (k, a, b, t) in enumerate(sig):
        nxt = sig[i + 1][3] if i + 1 < len(sig) else ""
        if depth == 0:
            if at:
                at = False
                if t == "async" and nxt == "function":
                    at = True
                    continue
                if t == "function":
                    j = i + 2 if nxt == "*" else i + 1
                    names.append(sig[j][3])
                elif t in ("const", "let", "var"):
                    decl = want = True
                    continue
                elif t == "class":
                    raise BuildError("class 선언은 모름 (%d 줄)" % line)
            if decl and want:
                if k != "word":
                    raise BuildError("모르는 선언 꼴 (%d 줄)" % line)
                names.append(t)
                want = False
                continue
            if decl and t == ",":
                want = True
            if t == ";":
                at, decl = True, False
        if k == "p" and t in "{([":
            depth += 1
        elif k == "p" and t in "})]":
            depth -= 1
            if depth == 0 and t == "}" and not decl:
                at = True
    return names


def refs(js):
    """식별자로 쓰인 낱말 (속성 · 객체 키 빼고, 템플릿 ${ } 안 포함)."""
    toks, _ = lex(js)
    out, sig = set(), _sig(js, toks)
    for i, (k, a, b, t) in enumerate(sig):
        if k == "tmpl":
            for x, y in _tmpl_parts(js, a)[1]:
                out |= refs(js[x:y])
            continue
        if k != "word":
            continue
        p = sig[i - 1][3] if i else ""
        nx = sig[i + 1][3] if i + 1 < len(sig) else ""
        if p == "." or (nx == ":" and p in ("{", ",")):
            continue
        out.add(t)
    return out


def edit(s, old, new, n=1, where="device.js"):
    """old 가 정확히 n 곳일 때만 바꿈 (정본이 바뀌어 자리가 없으면 멈춤)."""
    c = s.count(old)
    if c != n:
        raise BuildError("%s: 고칠 자리 %d 곳 (기대 %d): %s" % (where, c, n, old[:60]))
    return s.replace(old, new)


def edit_between(s, a, b, new, where="device.js"):
    """a 로 시작해 b 로 끝나는 한 곳을 new 로."""
    if s.count(a) != 1:
        raise BuildError("%s: 시작 자리 %d 곳: %s" % (where, s.count(a), a[:60]))
    i = s.index(a)
    j = s.find(b, i)
    if j < 0:
        raise BuildError("%s: 끝 자리 없음: %s" % (where, b[:60]))
    return s[:i] + new + s[j + len(b):]


def between(s, a, b, where):
    """a 와 b 사이 글 (a 는 한 곳만)."""
    if s.count(a) != 1:
        raise BuildError("%s: 시작 자리 %d 곳: %s" % (where, s.count(a), a[:60]))
    i = s.index(a) + len(a)
    j = s.find(b, i)
    if j < 0:
        raise BuildError("%s: 끝 자리 없음: %s" % (where, b[:60]))
    return s[i:j]


# ── 무엇을 빼고 무엇을 넣나 (정본 스크립트) ──
# 뺄 맨 위 이름 (한 묶음에 여러 이름이면 다 들어 있어야 함)
DROP = set("""
DEMO FEAT SETTINGS TABS MUSE
MUSMODE MUS musSave musTitle musPos musNext musPrev musGo musStep musRowText musOpen musRow musView musRoll musClick musLong musPad
recItem SKIN ME chatParse PERSON_SVG TG_GRAD avatar dayText FILE_SVG fileBox busyLine chatRow mailRow chatFeed mailHead
blobToCanvas qrLoop qrParse qrItems qrAct noteQ photoToPc photoToPhone multiItems multiSend qrSendSess newSession
DEMO_LINES DRAFT_APP drafts findDraft DEMO_ATT RU DEMO_TR DEMO_ROOMS FILE_ACTS PANEL TR trFor demoKaRead draftRow agoLong
draftBody confBody filePreview panelHead panelOps panelView panelDraw panelAct PDFC fileOf pdfFile pdfPage demoPage pdfThumb pdfDraw pdfMove
pdfZoom
ACCT_T ugWarn ugColor ugNow resetText usageList usageTop ringSvg usagePill USAGE_OLD usageAsked usageWant agoText usageItem usageAlert demoUsage
recLeave callHide attLoad
CONN connSave LINK_T bigSendOk batText PC_MOCK pcT pcText pcRow camOpenQr pcHere pcState pcRead pcGo lstOpen lstBack lstSpec qrMock
demoDrafts demoData u8 pushSetup imgEl
camShoot photoItems sessItems photoAct photoSendSess fetchRec recItems recAct
""".split())
# 이름이 두 번 선언된 것 중 뺄 한 묶음 = 이 글로 시작하는 묶음 (음악의 mmss · 녹음 카드의 mmss 는 남김)
DROP_UNIT = ("function mmss(s) {",)
# 뺄 맨 위 문장 (이름 없는 것) = 이 글이 든 묶음 하나씩
DROP_STMT = ("setInterval(musStep", "--tgpatL", "hermesConnMock",
             'QS.get("pc")', 'if (DEMO) { $("demo")', 'addEventListener("resize"', "loadSettings(); loadGames();",
             "navigator.getBattery", "poll(); setInterval(poll", "(function toChrome()")

# 꼬리 스크립트 (시안 2 의 꼬리 둘) 맨 위 묶음: 남김 / 뺌. 이름 있는 묶음 = 이름, 없는 문장 = 첫 글
TAIL_KEEP = ("hvIsMuse", "hvLayer0", "hvLayer", "HV_MS", "hvSlide", "hvDots", "hvHead", "hvLockLine", "hvScreen",
             "hvAutoK", "hvIsAuto", "hvAuto", "hvSide0", "hvDraw0", "hvPadSide0", "hvGo")
TAIL_KEEP_STMT = ("S.dimMin = 0;", 'try { localStorage.setItem("helpSeen"', 'addEventListener("pointerdown"',
                  "side = function", "draw = function", "padSide = function")
# 꼬리의 roll 덮어쓰기 (카메라 위아래 = 모드) 는 뺌 → 사진 모드 하나뿐이라 위아래 = 줌 (정본 roll0)
TAIL_DROP = ("kNow", "hvLeds0", "hvBuzz", "hvApply", "hvBase", "hvPoll", "hvNames", "hvPill", "hvSeen", "hvUnseen",
             "hvSessLed", "hvSaid", "hvRoll0", "hvAskPhoto", "HV_AIK", "hvLogo", "hvAiSync", "hvApply0")
TAIL_DROP_STMT = ("leds = function", "hvPoll(); setInterval", "setInterval(() => { if (!sleeping && MUSE.here() && HV.s",
                  "layout(); draw();", "HV.v2 = true;", 'S.theme = "light";', "kNow = function", "if (data) { data.sessions",
                  "setInterval(() => {\n  if (!sleeping && MUSE.here()) {", "roll = function",
                  '(() => { const st = document.createElement("style");', "hvApply = function", "hvNames(); layout(); draw();")
# 뺀 꼬리 묶음에서 가져올 CSS (시안 2 가 스크립트로 붙이던 로고 크기 규칙) + AI 색
TAIL_CSS = ('(() => { const st = document.createElement("style");', "st.textContent = `", "` + Object.entries(HV_AIK)")
AIK_CSS = ("#scr .mu .ai-claude, #scr .mu .ai-claude ~ .hvaitag { --aic: #d97757 }\n"
           "#scr .mu .ai-gemini, #scr .mu .ai-gemini ~ .hvaitag { --aic: #ffffff }\n")
TAIL_EDITS = (
    ("  if (game) return;\n  if (stack.length > 1 && !hvIsAuto())",
     "  if (game) return;\n  if (pendingSend) { cancelSend(); return }\n  if (stack.length > 1 && !hvIsAuto())"),
    ('(x ? (x[1] === "breathe" ? " w" : " u") : "")', '(x ? " " + x[2] : "")'),
    # 세션이 하나도 없으면 전환 키로 갈 세션 칸이 없음
    ("TABS.findIndex((t, i) => hvIsMuse(i) !== m);\n",
     'TABS.findIndex((t, i) => hvIsMuse(i) !== m);\n  if (to < 0) { edge(); toast("PC 세션 없음"); return }\n'),
)

# 맨 위 (use strict 바로 뒤): fetch 감싸기 · 401 안내 한 줄. 본문 Content-Type 은 부른 쪽 것을 지킴 (사진 · PCM · 세이브 = 이진)
SHIM = r'''
const BRAIN_API = [@@API@@];
const fetchRaw = window.fetch.bind(window);
function lockLine(on) { document.body.classList.toggle("locked", on); const p = document.getElementById("locked"); if (!p) return; p.hidden = !on; if (on && !p.querySelector(".pinf")) pinForm(p) }
// 1.4.12 홈 화면 앱 = 사파리 쿠키를 안 이어받음 → 로그인된 화면 「알림」 의 일회용 숫자 8 자리를 여기 넣고 들어감
function pinForm(p) {
  const f = document.createElement("form"), i = document.createElement("input"), b = document.createElement("button"), t = document.createElement("small");
  f.className = "pinf"; i.inputMode = "numeric"; i.autocomplete = "one-time-code"; i.maxLength = 9; i.placeholder = "로그인 숫자 8 자리";
  b.type = "submit"; b.textContent = "들어가기";
  const bad = /[?&]pin=bad/.test(location.search); if (bad) t.className = "bad";
  t.textContent = bad ? "숫자가 틀렸거나 지났어요. 새로 받아 주세요" : "또는 로그인된 사파리 Hermes 화면 → 알림 → 「앱 로그인 숫자 받기」";
  f.append(i, b, t);
  f.addEventListener("submit", e => { e.preventDefault(); const k = i.value.replace(/\D/g, ""); if (k.length === 8) location.href = "/open?k=" + k + "&to=device" });
  p.append(f);
}
window.fetch = function hermesFetch(url, opt) {
  const u = new URL(String(url), location.href);
  if (u.origin !== location.origin || !u.pathname.startsWith("/api/")) return fetchRaw(url, opt);
  if (!BRAIN_API.includes(u.pathname)) return Promise.resolve(new Response("{}", { status: 404, headers: { "Content-Type": "application/json" } }));
  const o = Object.assign({}, opt || {}), h = new Headers(o.headers || {});
  h.set("X-Hermes-Web", "1"); h.delete("X-Hermes");
  if (o.body != null && !h.has("Content-Type")) h.set("Content-Type", "application/json");
  o.headers = h; o.credentials = "same-origin";
  return fetchRaw(u.pathname + u.search, o).then(r => { lockLine(r.status === 401); return r });
};
'''.replace("@@API@@", ", ".join('"%s"' % x for x in BRAIN_API))

# 뺀 이름 중 남은 코드가 부르는 것 = 빈 껍데기 · 뇌용 값
STUBS = r'''
const DEMO = false, FEAT = false;
const SETTINGS = [
  { key: "zoom", label: "글자 크기", opts: [[0.65, "아주 작게"], [0.75, "더 작게"], [0.85, "작게"], [1, "보통"], [1.15, "크게"], [1.3, "아주 크게"]], def: 1 },
  { key: "repeatMs", label: "길게 누름 반복", opts: [[80, "빠르게"], [130, "보통"], [200, "느리게"]], def: 130 },
  { key: "alerts", label: "알림 소리", opts: [["all", "전부"], ["important", "질문 · 멈춤만"], ["off", "끔"]], def: "all" },
  { key: "sound", label: "소리", opts: [[true, "켬"], [false, "끔"]], def: true },
  { key: "haptic", label: "진동", opts: [[0, "끔"], [1, "약하게"], [2, "보통"], [3, "세게"]], def: 2 },
  { key: "hapWheel", label: "방향 누름 톡", opts: [[true, "켬"], [false, "끔"]], def: true },
  { key: "_help", label: "조작 안내", action: () => { stack.push({ v: "help" }); draw() } },
];
const MUS = { list: [] }, CONN = { rekey: false }, PANEL = [];
function none() {}
function no() { return false }
function nothing() { return [] }
function blank() { return el("span") }
const usageList = nothing, drafts = nothing, findDraft = none, usagePill = none, usageAlert = none, usageItem = blank;
const recItem = blank, fileBox = blank, musRowText = () => "", recLeave = none, pushSetup = none, newSession = none, bigSendOk = () => true;
const SKIN = { rec: "vm", game: "star", cam: "star", gal: "star" }, DRAFT_APP = {}, ACCT_T = {}, USAGE_OLD = 600;
const demoData = none, demoKaRead = none, usageWant = none, lstSpec = () => ({ title: "", rows: [] });
const musOpen = none, musView = none, musRoll = none, musClick = none, musLong = none, musPad = none;
const qrLoop = none, multiSend = none, qrSendSess = none, panelAct = none;
const qrItems = nothing, multiItems = nothing, panelOps = nothing;
const ugColor = () => "", ugNow = none, resetText = () => "", ringSvg = () => "";
const imgEl = blank, avatar = blank, chatFeed = blank, mailHead = blank, qrMock = blank;
'''

# 뇌 칸: 칸 목록 (TABS = 세션들 + 앱 칸) · 세션 칸 화면 (MUSE 자리, 시안 2 의 칸 모양 그대로) · 불빛 · 말 보내기 ·
# 뇌에 없는 길을 뺀 앱 함수 (카메라 찍기 = 사진만 · 사진 메뉴 · 세션 고르기 · 녹음 카드 일)
BRAIN_HEAD = r'''
const HV = { v2: true, last: {}, jump: null, aik: "", order: [], st: {} };
const HV_AIK = { claude: ["C", "#d97757"], gemini: ["G", "#ffffff"] };
const HV_LOGO = { claude: "__HV_LOGO_CLAUDE__", gemini: "__HV_LOGO_GEMINI__" };
function hvKind(id) { const s = data ? find(id) : null; return String((s && s.agent) || String(id || "").split(":")[0]) }
function hvAi(id) { const k = hvKind(id); return Object.keys(HV_AIK).includes(k) ? k : "x" }
function hvMark(id) { return (hvKind(id).charAt(0) || "?").toUpperCase() }
function hvLogoEl(T, cls) {
  if (HV_LOGO[T.ai]) { const im = document.createElement("img"); im.alt = ""; im.src = HV_LOGO[T.ai]; if (cls) im.className = cls; return im }
  return el("b", cls || null, T.mark || "?");
}
const TABS = [
  { k: "rec", t: "RC", n: "녹음", cls: "a-mt", led: "#ff5a5f" },
  { k: "game", t: "GM", n: "게임", cls: "a-gm", led: "#9be15d" },
  { k: "cam", t: "CM", n: "카메라", cls: "a-cam", led: "#5ac8fa" },
  { k: "gal", t: "GL", n: "갤러리", cls: "a-cam", led: "#ffd60a" },
  { k: "set", t: "ST", n: "설정", cls: "a-st", led: "#d1d1d6" },
];
function hvPill(T) {
  try {
    if (T.k === "rec") return meet ? "녹음 중" : recs().filter(r => !r.card.inbox).length + "건";
    if (T.k === "game") return tabItems(T).length + "개";
    if (T.k === "cam") return camStream ? "켜짐" : "꺼짐";
    if (T.k === "gal") return GAL.list.length + "장";
    if (T.k === "set") return data && Date.now() - lastOk < 10000 ? "연결됨" : "끊김";
  } catch (e) {}
  return "";
}
function hvUnseen(sid) { const s = sid ? find(sid) : null; return s && unseen(s) ? 1 : 0 }
function hvSessLed(sid) {
  const s = sid ? find(sid) : null; if (!s) return null;
  if (s.state === "working") return ["#0a84ff", "breathe", "w"];
  if (s.state === "question") return ["#ff9f0a", "solid", "q"];
  return unseen(s) ? ["#34c759", "solid", "u"] : null;
}
function hvAiSync() {
  if (!data) return;
  const L = all(), ids = L.map(s => s.id);
  L.forEach(s => {
    const was = HV.st[s.id]; HV.st[s.id] = s.state;
    if (was === "working" && (s.state === "done" || s.state === "question") && (sleeping || !MUSE.here() || tabNow().sid !== s.id)) HV.jump = s.id;
  });
  HV.order = HV.order.filter(id => ids.includes(id)).concat(ids.filter(id => !HV.order.includes(id)));
  const k = JSON.stringify(HV.order.map(id => [id, find(id).title]));
  if (k !== HV.aik) {
    const first = !HV.aik; HV.aik = k;
    const h = stack[0], cur0 = TABS[h.tab || 0], lm = HV.last.muse != null ? TABS[HV.last.muse] : null, la = HV.last.app != null ? TABS[HV.last.app] : null;
    const by = new Map(TABS.filter(t => t.sid).map(t => [t.sid, t])), apps = TABS.filter(t => t.k !== "muse");
    const mid = HV.order.map(id => {
      const t = by.get(id) || { k: "muse", sid: id, ai: hvAi(id), mark: hvMark(id), cls: "a-mu", led: "#e6d9c2" };
      t.n = String(find(id).title || "세션").slice(0, 16); t.t = t.n; return t;
    });
    TABS.length = 0; TABS.push(...mid, ...apps);
    const fix = T => { const i = T ? TABS.indexOf(T) : -1; return i < 0 ? null : i };
    let i = fix(cur0);
    if (first && stack.length === 1 && cur0 === apps[0]) i = 0;                  // 처음 = 첫 세션 (세션이 없으면 녹음)
    if (i == null) { h.tab = 0; h.key = null; h.sel = 0; stack = [h] } else h.tab = i;
    HV.last.muse = fix(lm); HV.last.app = fix(la); h.keys = {};
  }
}
// 세션에 말 · 글 넣기 (3 초 되돌리기). 말이 「1번」 꼴이고 선택지가 있으면 그 선택지로
function hvTell(sid, text, spoken) {
  const s = find(sid);
  if (!s) { edge(); toast("세션이 목록에서 빠짐"); return { ok: false, error: "gone" } }
  const O = spoken ? MUSE.opts(s) : null, no = O ? matchNo(text) : null, o = no ? O.list[no - 1] : null;
  if (o && (o.act === "text" || (o.act === "opt" && !/^[☐☑]/.test(o.t)))) { MUSE.pick(s, o); return { ok: true } }
  if (s.req && s.req.kind === "perm") { edge(); toast("허락 요청에 먼저 답해 줘"); return { ok: false, error: "perm" } }
  if (s.req && s.req.kind === "ask" && MUSE.opts(s)) { edge(); toast("질문에 먼저 답해 줘 (선택지)"); return { ok: false, error: "perm" } }
  MUSE.sent(); queueSend({ tell: true, sid: s.id, text, stay: true, msg: "보냄 · " + text });
  return { ok: true };
}
async function camShoot(c) {
  if (c.err || !camStream || !camVid.videoWidth) { edge(); return }
  if (c.busy) return;
  const cv = camFrame(c, 1600);
  beep([1800, 1200], 0.03, 0.12); hap("click"); c.flash = Date.now() + 250; draw(); setTimeout(() => { if (cur() === c) draw() }, 300);
  const ph = await galAdd(cv); if (!ph) { edge(); toast("못 찍었어요"); return }
  c.shots = (c.shots || 0) + 1; toast("갤러리에 저장 · " + GAL.list.length + "장");
}
function photoItems(c) {
  return [{ t: "세션으로 보내기", act: "sess" }, { t: c.armed ? "한 번 더 누르면 지움" : "지우기", act: "del", cls: "sub" + (c.armed ? " warn" : "") }];
}
function sessItems() {
  const A = all().filter(x => !(x.req && x.req.kind === "perm"));
  return A.filter(x => x.state !== "done").concat(A.filter(x => x.state === "done")).slice(0, 5).map((x, i) => ({ t: x.title, no: String(i + 1), sid: x.id }));
}
function photoAct(c, it) {
  const ph = galFind(c.id); if (!ph || c.sending) return;
  if (it.act === "sess") { if (!sessItems().length) { edge(); toast("보낼 PC 세션 없음"); return } stack.push({ v: "gsend", id: ph.id, sel: 0, note: ph.note || "" }); tick(); draw(); return }
  if (!c.armed) { c.armed = true; tick(); draw(); return }
  galDel(ph.id); stack.pop(); const g = cur(); if (g.v === "gal") g.sel = Math.min(g.sel || 0, Math.max(0, GAL.list.length - 1)); beep([392], 0.06, 0.1); toast("지움");
}
async function photoSendSess(c, it) {
  const ph = galFind(c.id); if (!ph || c.sending || !it.sid) return;
  const x = find(it.sid), name = x ? x.title : "세션";
  c.sending = true; draw();
  try {
    const j = await photoPost("sid=" + encodeURIComponent(it.sid) + (c.note ? "&note=" + encodeURIComponent(c.note) : ""), ph.blob);
    markSent(ph, name); beep([880, 1175], 0.06, 0.14); hap("tick"); c.sending = false;
    if (cur() === c) stack.pop();
    const pv = cur(); if (pv.v === "photo") pv.menu = false;
    toast(j.how === "queued" ? "사진 → " + name + " · 차례 끝나면" : "사진 → " + name);
    setTimeout(poll, 300);
  } catch (e) { c.sending = false; edge(); toast(photoErr(e)) }
}
async function fetchRec(cid) {
  try { const r = await fetch("/api/rec?id=" + encodeURIComponent(cid), { cache: "no-store" }); if (r.ok) { recDetail[cid] = await r.json(); if (cur().v === "rec" && cur().id === cid) draw() } } catch (e) {}
}
function recItems(c) {
  if (c.inbox) return [];
  if (c.status === "ready") return recTargets(c).map((s, i) => ({ t: s.title, no: String(i + 1), ds: s.id === c.session ? "추천 · 이 녹음과 같은 일" : "", act: "send", sid: s.id }))
    .concat([{ t: "그냥 둬", act: "done", cls: "sub" }]);
  if (c.status === "failed") return [{ t: "다시 받아 적기", act: "retry" }, { t: "그냥 둬", act: "done", cls: "sub" }];
  return [];
}
function recAct(c, it) {
  const v = cur(); if (v.v === "rec") v.acted = true;
  if (it.act === "send") { const s = find(it.sid); return queueSend({ rec: c.id, act: "send", sid: it.sid, home: true, msg: "녹음 → " + (s ? s.title : "세션") }) }
  if (it.act === "retry") return queueSend({ rec: c.id, act: "retry", now: true, home: true, msg: "다시 받아 적는 중" });
  queueSend({ rec: c.id, act: "done", home: true, msg: "녹음 카드 치움" });
}
// 답 속 파일 (1.4): AI 답 (끝난 글) 의 Windows 경로 (드라이브 · \\서버) 중 PDF · HTML · 그림. 경로는 원문 글자 그대로 뇌에 보냄.
// 뷰어 = 뇌가 그린 쪽 그림 (JPEG) 만 받아 보여 줌 — 실물 기기와 같음 (브라우저 PDF 뷰어 · iframe 안 씀)
const DOC_RX = /(?<![A-Za-z0-9_])(?:[A-Za-z]:[\\/]|\\\\)[^\n\r\t"`<>|*?:]*?\.(?:pdf|html|htm|png|jpeg|jpg)(?![A-Za-z0-9_])/gi;
const DOC_ERR = { 404: "답에 나온 파일이 아니거나 없음", 413: "파일이 너무 큼", 415: "볼 수 없는 종류", 503: "그리기 실패" };
const DOCI = new Map();
function docKind(p) { const e = (String(p).match(/\.(\w+)$/) || ["", ""])[1].toLowerCase(); return e === "pdf" ? "pdf" : e === "html" || e === "htm" ? "html" : "img" }
function docFiles(text) {
  const out = [];
  for (const m of String(text || "").matchAll(DOC_RX)) {
    const p = m[0]; if (!out.some(f => f.path === p)) out.push({ path: p, name: p.split(/[\\/]/).pop(), kind: docKind(p) });
  }
  return out;
}
function docFree(keep) { DOCI.forEach((e, k) => { if (!keep || !k.startsWith(keep + "#")) { if (e.url) URL.revokeObjectURL(e.url); DOCI.delete(k) } }) }
function docOpen(sid, f) {
  const c = { v: "pdf", sid, path: f.path, name: f.name, kind: f.kind, st: "load", err: "", why: "", id: "", pages: [], p: 0, z: 1, x: 0, y: 0 };
  docFree(); stack.push(c); tick(); draw(); hdNotify(); docLoad(c); return c;
}
async function docLoad(c) {
  let j = null, code = -1;
  try {
    const r = await fetch("/api/view?sid=" + encodeURIComponent(c.sid) + "&path=" + encodeURIComponent(c.path), { cache: "no-store" });
    code = r.status; j = await r.json().catch(() => null);
  } catch (e) {}
  if (code === 200 && j && j.id && Array.isArray(j.pages) && j.pages.length) Object.assign(c, { st: "ok", id: String(j.id), pages: j.pages, name: j.name || c.name, kind: j.kind || c.kind });
  else Object.assign(c, { st: "err", err: DOC_ERR[code] || (code < 0 ? "뇌에 못 붙음" : "못 열었어요"), why: String((j && j.error) || "") });
  if (cur() === c) draw(); hdNotify();
}
function docW(c) { const n = (c.vw || 360) * c.z; return n <= 360 ? 360 : n <= 720 ? 720 : 1080 }
function docImg(c, p, w) {
  const k = c.id + "#" + (p + 1) + "#" + w; let e = DOCI.get(k); if (e) return e;
  e = { img: new Image(), ok: false, bad: false, url: "" }; e.img.alt = ""; e.img.draggable = false; DOCI.set(k, e);
  fetch("/api/view/page?id=" + encodeURIComponent(c.id) + "&n=" + (p + 1) + "&w=" + w)
    .then(r => r.ok ? r.blob() : Promise.reject(r.status))
    .then(b => { if (DOCI.get(k) !== e) return; e.url = URL.createObjectURL(b); e.img.src = e.url; return e.img.decode().catch(() => {}) })
    .then(() => { if (DOCI.get(k) !== e) return; e.ok = true; const x = cur(); if (x.v === "pdf" && x.id === c.id && x.p === p) draw() })
    .catch(() => { e.bad = true; const x = cur(); if (x.v === "pdf" && x.id === c.id && x.p === p) draw() });
  return e;
}
function pdfDraw(c, view) {
  const hd = el("div", "mh"); hd.appendChild(el("span", "dot app doc " + c.kind)); hd.appendChild(el("span", "mt", c.name));
  if (c.z > 1) hd.appendChild(el("span", "mw", c.z + "×")); view.appendChild(hd);
  const box = el("div", "pdfv"); box.style.top = hd.offsetHeight + "px"; view.appendChild(box);
  if (c.st !== "ok") {
    const m = el("div", "calm");
    if (c.st === "load") { m.appendChild(el("b", null, "그리는 중…")); m.appendChild(el("span", null, c.kind === "html" ? "HTML 은 몇 초 걸려요" : "PC 에서 쪽 그림을 만드는 중")) }
    else { m.appendChild(el("b", null, c.err)); if (c.why) m.appendChild(el("span", null, c.why)) }
    box.appendChild(m); return [["Esc", "닫기"]];
  }
  const n = c.pages.length; c.p = Math.max(0, Math.min(n - 1, c.p));
  const pg = c.pages[c.p] || {}, vw = box.clientWidth, vh = box.clientHeight, PW = vw * c.z, PH = PW * (+pg.h || 1.414) / (+pg.w || 1);
  Object.assign(c, { vw, vh, PW, PH }); c.x = Math.max(0, Math.min(c.x || 0, PW - vw)); c.y = Math.max(0, Math.min(c.y || 0, Math.max(0, PH - vh)));
  const oy = PH < vh ? (vh - PH) / 2 : 0, w = docW(c), e = docImg(c, c.p, w);
  const shown = e.ok ? e : [360, 720, 1080].map(x => DOCI.get(c.id + "#" + (c.p + 1) + "#" + x)).find(x => x && x.ok);
  const sheet = shown ? shown.img : el("div", "pgwait", e.bad ? "쪽 그림을 못 받음" : "받는 중…");
  sheet.classList.add("pg"); sheet.style.width = PW + "px"; sheet.style.height = PH + "px"; sheet.style.transform = "translate(" + (-c.x) + "px," + (oy - c.y) + "px)"; box.appendChild(sheet);
  box.appendChild(el("div", "pgno", (c.p + 1) + " / " + n + " 쪽"));
  [c.p + 1, c.p - 1].forEach(q => { if (q >= 0 && q < n) docImg(c, q, w) });                 // 앞뒤 쪽 미리
  return c.z > 1 ? [["방향", "이동"], ["가운데", "원래 크기"], ["Esc", "닫기"]] : [["좌우", "쪽"], ["가운데", "2 배"], ["Esc", "닫기"]];
}
function pdfMove(c, dx, dy) {
  if (c.st !== "ok") { edge(); return }
  const n = c.pages.length, st = 90, maxY = Math.max(0, (c.PH || 0) - (c.vh || 0));
  const flip = d => { const p = c.p + d; if (p < 0 || p >= n) { edge(); return } c.p = p; c.x = 0; c.y = d < 0 ? 1e9 : 0; tick(); draw() };
  if (c.z === 1) {
    if (dx) return flip(dx);
    if ((dy < 0 && c.y <= 0) || (dy > 0 && c.y >= maxY)) return flip(dy);
    c.y = Math.max(0, Math.min(maxY, c.y + dy * st)); tick(); draw(); return;
  }
  const nx = Math.max(0, Math.min(c.PW - c.vw, c.x + dx * st)), ny = Math.max(0, Math.min(maxY, c.y + dy * st));
  if (nx === c.x && ny === c.y) { c.nb = (c.nb || 0) + 1; edge(); return }      // 확대 중 끝 = 닫지 않음 (왼쪽 끝 → 뒤로 가지 않게)
  c.x = nx; c.y = ny; tick(); draw();
}
function pdfZoom(c, ax, ay) {
  if (c.st !== "ok") { edge(); return }
  const z2 = c.z === 1 ? 2 : 1, r = z2 / c.z, vw = c.vw || 360, vh = c.vh || 500, oy = c.PH < vh ? (vh - c.PH) / 2 : 0;
  const px = ax == null ? vw / 2 : ax, py = ay == null ? vh / 2 : ay;
  c.x = z2 === 1 ? 0 : (c.x + px) * r - px; c.y = (c.y - oy + py) * r - py; c.z = z2; tick(); draw();
}
const MUSE = (() => {
  const PURPLE = "#af52de", GREEN = "#34c759", ORANGE = "#ff9f0a", RED = "#ff3b30", BLUE = "#0a84ff", FEED_N = 3;
  const M = { off: 0, osid: undefined, osel: 0, fsel: -1, fkey: "", open: {}, sig: {}, at: {}, busy: {}, sent: {}, ask: null };
  const here = () => !game && stack.length === 1 && stack[0].v === "home" && tabNow().k === "muse";
  const sess = () => { const T = tabNow(); return T && T.k === "muse" && T.sid ? find(T.sid) || null : null };
  const isLong = a => a.length > 90 || a.split("\n").length > 3;
  const plain = t => String(t || "").replace(/\*\*|__|`/g, "").replace(/^#{1,6}\s+/gm, "").trim();
  function stateText(s) {
    if (!data) return ["뇌에 붙는 중", ORANGE];
    if (Date.now() - lastOk > 10000) return ["끊김 · 다시 붙는 중", ORANGE];
    if (!s) return ["준비됨", GREEN];
    if (s.stopping) return ["멈추는 중", ORANGE];
    if (s.state === "working") return ["일하는 중" + (s.since != null ? " · " + durText(s.since) : ""), PURPLE];
    if (s.state === "question") return [s.req && s.req.kind === "perm" ? "허락 기다림" : "답 기다림", BLUE];
    if (s.state === "stalled") return ["멈춤", RED];
    return ["준비됨", GREEN];
  }
  async function load(id) {
    M.busy[id] = true;
    try {
      const r = await fetch("/api/session?id=" + encodeURIComponent(id) + "&n=" + FEED_N, { cache: "no-store" });
      if (r.ok) feeds[id] = await r.json();
    } catch (e) {}
    M.at[id] = Date.now(); M.busy[id] = false;   // 실패해도 5 초 쉼 (그리기마다 다시 부르지 않게)
    const s = sess(); if (s && s.id === id && here()) draw();
  }
  function want(s) {
    const sig = [s.state, s.note, s.text, s.ask, s.req ? s.req.id : ""].join("|");
    if (M.busy[s.id]) return;
    if (M.sig[s.id] !== sig || (s.state === "working" && Date.now() - (M.at[s.id] || 0) > 5000)) { M.sig[s.id] = sig; load(s.id) }
  }
  function turns(s) {
    if (!s) return [];
    const f = feeds[s.id], F = f && f.feed && f.feed.length ? f.feed : (s.ask || s.text ? [{ me: s.ask || "", items: s.text ? [{ t: s.text, final: s.state !== "working" }] : [] }] : []);
    return F.slice().reverse().map(t => {
      const its = (t.items || []).filter(x => x && x.t), fin = its.filter(x => x.final), mid = its.filter(x => !x.final);
      const raw = fin.map(x => x.t).join("\n\n");
      return { me: plain(t.me), a: plain(raw), raw, mid: mid.length ? plain(mid[mid.length - 1].t) : "" };
    });
  }
  // 마지막 답의 파일 (고른 줄은 목록이 바뀌면 풀림)
  function files(s) {
    const L = turns(s), e = L[L.length - 1], F = e && e.raw ? docFiles(e.raw) : [], k = (s ? s.id : "") + "|" + F.map(f => f.path).join("|");
    if (M.fkey !== k) { M.fkey = k; M.fsel = -1 }
    if (M.fsel >= F.length) M.fsel = F.length - 1;
    return F;
  }
  function opts(s) {
    const r = s && s.req; if (!r || M.sent[r.id]) return null;
    if (r.kind === "perm") return { head: "해도 돼?", list: [{ t: "허용", act: "allow" }].concat(r.always ? [{ t: "항상 허용 · " + r.always, act: "always" }] : [], [{ t: "거부", act: "deny" }]) };
    if (r.kind === "ask") {                      // 객관식: 질문을 하나씩 → 다 답하면 /api/answer {id, answers: {질문 글: 보기}} 한 번
      const A = askOf(r), q = A && r.questions[A.qi]; if (!q || !(q.options || []).length) return null;
      const n = r.questions.length, last = A.qi + 1 >= n;
      const list = q.options.map((o, i) => ({ t: (q.multi ? (A.multi.has(i) ? "☑ " : "☐ ") : "") + String(o.label), act: "opt", i }));
      if (q.multi) list.push({ t: "다 골랐어" + (A.multi.size ? " (" + A.multi.size + ")" : ""), act: "multiDone" });
      return { head: (q.header || q.q || "질문") + (n > 1 ? " · " + (A.qi + 1) + "/" + n : ""), desc: q.header && q.q !== q.header ? String(q.q || "") : "",
               list, go: q.multi ? "고르기" : last ? "보내기" : "다음" };
    }
    const L = r.options || [];
    return L.length ? { head: "▸ 다음", list: L.map(t => ({ t: String(t), act: "text" })) } : null;
  }
  function askOf(r) {
    if (!Array.isArray(r.questions) || !r.questions.length) return null;
    if (!M.ask || M.ask.rid !== r.id) M.ask = { rid: r.id, qi: 0, ans: {}, multi: new Set() };
    return M.ask;
  }
  function pick(s, it) {
    const r = s.req;
    if (it.act === "opt" || it.act === "multiDone") {
      const A = askOf(r), q = A && r.questions[A.qi]; if (!q) return;
      if (it.act === "opt" && q.multi) { A.multi.has(it.i) ? A.multi.delete(it.i) : A.multi.add(it.i); tick(); draw(); hdNotify(); return }
      if (it.act === "multiDone" && !A.multi.size) { edge(); return }
      A.ans[q.q] = it.act === "opt" ? String(q.options[it.i].label) : [...A.multi].sort((a, b) => a - b).map(i => String(q.options[i].label)).join(", ");
      if (A.qi + 1 < r.questions.length) { A.qi++; A.multi = new Set(); M.osel = 0; tick(); draw(); hdNotify(); return }
      M.sent[r.id] = 1; M.osel = 0; M.off = 0;
      queueSend({ r, body: { id: r.id, answers: Object.assign({}, A.ans) }, sid: s.id, stay: true, msg: "보냄 · " + Object.values(A.ans).join(" / ") });
      return;
    }
    M.sent[r.id] = 1; M.osel = 0; M.off = 0;
    if (it.act === "text") { queueSend({ tell: true, sid: s.id, text: it.t, rid: r.id, stay: true, msg: "보냄 · " + it.t }); return }
    queueSend({ r, body: { id: r.id, behavior: it.act === "deny" ? "deny" : "allow", always: it.act === "always" }, sid: s.id, stay: true,
                msg: it.act === "deny" ? "거부함" : it.act === "always" ? "항상 허용함" : "허용함" });
  }
  function unsent(p) { const id = p && (p.rid || (p.body && p.body.id)); if (id) { delete M.sent[id]; if (M.ask && M.ask.rid === id) M.ask = null } }
  function view(v, hint) {
    const T = tabNow(), s = sess(), [txt, col] = stateText(s);
    if (M.osid !== T.sid) { M.osid = T.sid; M.off = 0; M.osel = 0; M.fsel = -1 }
    const box = el("div", "mu v2"), hd = el("div", "muhd"), av = el("div", "muav hvai ai-" + T.ai);
    av.appendChild(hvLogoEl(T)); hd.appendChild(av); hd.appendChild(el("div", "mun", T.n));
    const st = el("div", "must"); st.appendChild(el("i")); st.appendChild(document.createTextNode(txt)); hd.appendChild(st);
    box.style.setProperty("--muc", col); box.appendChild(hd); v.appendChild(box);
    const b2 = el("div", "mu2"); box.appendChild(b2);
    const fd = el("div", "mufeed feed"); b2.appendChild(fd);
    if (s) want(s);
    const L = turns(s), O = opts(s), F = files(s), working = !!s && s.state === "working";
    if (!L.length && !O && !working) box.classList.add("hvempty");
    L.forEach((t, i) => {
      const last = i === L.length - 1, key = s.id + ":" + L.length;
      if (t.me) fd.appendChild(el("div", "me", t.me));
      if (t.a) { const fold = isLong(t.a) && !(last && M.open[key]); const b = el("div", "md" + (fold ? (last ? " fold" : " fold old") : ""), t.a); if (last) b.id = "muLast"; fd.appendChild(b) }
      else if (t.mid) fd.appendChild(el("div", "md", t.mid));
    });
    F.forEach((f, i) => {
      const r = el("div", "hvfile" + (i === M.fsel ? " sel" : "")); r.appendChild(el("b", "fk " + f.kind, f.kind === "img" ? "IMG" : f.kind.toUpperCase()));
      r.appendChild(el("span", null, f.name)); fd.appendChild(r);
    });
    if (working) { const b = el("div", "md hvtyping"), ph = -(Date.now() % 1200); for (let k = 0; k < 3; k++) { const d = el("i"); d.style.animationDelay = (ph + k * 160) + "ms"; b.appendChild(d) } fd.appendChild(b) }
    if (s && s.state === "stalled") fd.appendChild(el("div", "md err", s.note || "멈춤"));
    const max = Math.max(0, fd.scrollHeight - fd.clientHeight); M.off = Math.min(M.off, max); fd.scrollTop = max - M.off;
    if (O) {
      const r = s.req;
      if (r.kind === "perm") { const c = el("div", "hvcard"); c.appendChild(el("div", "ct", (r.tool || "도구") + " 허락 요청")); c.appendChild(el("div", "cx", r.desc || r.tool || "")); if (r.why) c.appendChild(el("div", "ca", r.why)); b2.appendChild(c) }
      M.osel = Math.max(0, Math.min(O.list.length - 1, M.osel));
      const ob = el("div", "hvopts"); ob.appendChild(el("div", "hvoh", O.head));
      O.list.forEach((o, i) => { const x = el("div", "hvopt" + (i === M.osel && M.fsel < 0 ? " sel" : "")); x.appendChild(el("b", null, String(i + 1))); x.appendChild(el("span", null, o.t)); ob.appendChild(x) });
      b2.appendChild(ob); fd.scrollTop = fd.scrollHeight;
      hint(["위아래", "고르기"], ["가운데", M.fsel >= 0 ? "열기" : O.go || "보내기"]);
    } else if (M.fsel >= 0) hint(["위아래", "고르기"], ["가운데", "열기"]);
    else hint(["L1", "누른 채 말하기"], ["좌우", "칸"]);
  }
  function roll(d) {
    const s = sess(), O = opts(s), F = files(s), nf = F.length;
    // 파일 줄은 선택지 위: 위로 가면 선택지 → 파일 줄, 아래로 가면 파일 줄 → 선택지
    if (O) {
      if (M.fsel >= 0) { const n = M.fsel + d; if (n < 0) { edge(); return true } if (n >= nf) { M.fsel = -1; M.osel = 0 } else M.fsel = n; tick(); draw(); return true }
      const n = M.osel + d; if (n < 0 && nf) { M.fsel = nf - 1; tick(); draw(); return true }
      if (n < 0 || n >= O.list.length) { edge(); return true } M.osel = n; tick(); draw(); return true;
    }
    if (nf && (M.fsel >= 0 || (d > 0 && !M.off))) {
      const n = M.fsel + d; if (n >= nf) { edge(); return true }
      M.fsel = n; tick(); draw(); return true;                  // 맨 위 줄에서 더 위 = 고르기 풀림 (그다음부터 대화 올려 보기)
    }
    const fd = document.querySelector("#scr .mufeed"); if (!fd) { edge(); return true }
    const max = Math.max(0, fd.scrollHeight - fd.clientHeight), off = Math.max(0, Math.min(max, M.off - d * 90));
    if (off === M.off) { edge(); return true }
    M.off = off; fd.scrollTop = max - off; tick(); return true;
  }
  function click() {
    const s = sess(), O = opts(s), F = files(s);
    if (s && M.fsel >= 0 && F[M.fsel]) { tick(); docOpen(s.id, F[M.fsel]); return true }
    if (O) { tick(); pick(s, O.list[Math.max(0, Math.min(O.list.length - 1, M.osel))]); return true }
    const L = turns(s), e = L[L.length - 1], key = s ? s.id + ":" + L.length : "";
    if (e && e.a && isLong(e.a)) { M.open[key] = !M.open[key]; M.off = 0; tick(); draw(); return true }
    tick(); hdTalk(); return true;
  }
  function hold() {
    const s = sess();
    if (s && s.state === "working" && !s.stopping) { stopSession(s); return true }
    edge(); return true;
  }
  function sent() { M.off = 0 }
  return { here, view, roll, click, hold, talk: () => false, led: () => null, turns, opts, files, pick, unsent, sent, stateText };
})();
'''

# 맨 끝: 불빛 · 그리기 · 크기 감싸기, 바깥 화면 (React) 과 잇는 다리 window.HermesDevice, 시작
BRAIN_TAIL = r'''
const hvLeds0 = leds;
leds = function () {
  hvLeds0();
  const L = TABS.filter(t => t.sid).slice(0, 3);
  [1, 2, 3].forEach(i => {
    const h = $("h" + i); if (!h) return;
    const x = L[i - 1] ? hvSessLed(L[i - 1].sid) : null, col = x ? x[0] : "", key = x ? x.join("|") : "";
    if (h.dataset.hv === key) return; h.dataset.hv = key;
    h.style.background = col; h.style.boxShadow = col ? `0 0 calc(var(--k) * 1.2px) calc(var(--k) * .4px) ${col}` : "";
    h.style.animation = !col ? "" : x[1] === "breathe" ? "hvbreathe 2.4s ease-in-out infinite" : "none";
  });
};
const hvDraw1 = draw;
draw = function () { hvAiSync(); hvDraw1(); hdNotify() };
function hdFit() {                                      // 눕힌 기기 (게임 · 가로) = 상자 너비에 맞게 줄이고 가운데로
  // #dev 는 transform 이 1.2 초 동안 바뀜 (transition) → 돌린 뒤 모양을 재지 않고, 안 돌린 자리 (offset*) 로 셈.
  // 가운데 축 90° 돌림: 가로 = 세로 범위 (y), 세로 = 가로 범위 (x). L1 귀처럼 몸통 밖 조각도 넣음 (안 보이는 누름 자리 l1hit 는 뺌).
  const box = $("p2-devbox"), k = kNow(), dev = $("dev"), W = box.clientWidth, w = BODY.w * k, h = BODY.h * k;
  let x0 = 0, x1 = w, y0 = 0, y1 = h;
  for (const e of dev.children) {
    if (e.classList.contains("l1hit") || !e.offsetWidth) continue;
    x0 = Math.min(x0, e.offsetLeft); x1 = Math.max(x1, e.offsetLeft + e.offsetWidth);
    y0 = Math.min(y0, e.offsetTop); y1 = Math.max(y1, e.offsetTop + e.offsetHeight);
  }
  devScale = Math.min(1, (W - 8) / (y1 - y0)); devXf();
  dev.style.left = (W / 2 - w / 2 + devScale * ((y0 + y1) / 2 - h / 2)) + "px";
  dev.style.top = (52 - h / 2 - devScale * (x0 - w / 2)) + "px";
  box.style.height = Math.round((x1 - x0) * devScale + 64) + "px";
}
const hvLayout1 = layout;
layout = function () {
  hvLayout1();
  const box = $("p2-devbox"), k = kNow(), dev = $("dev"), W = box.clientWidth;
  if (game || land) {                                    // 게임 = 기기를 눕힘 (가운데 축으로 90°) · 그린 뒤 (draw) 한 번 더 맞춤
    hdFit(); requestAnimationFrame(() => { if (game || land) hdFit() });
    return;
  }
  box.style.height = Math.round(BODY.h * k + 64) + "px";
  dev.style.left = ((W - CONTENT_W * k) / 2 - CONTENT_X0 * k) + "px"; dev.style.top = "52px";
};
// 뷰어가 열려 있으면 화면 키 = 닫기 (전환 키도 닫기 = 다른 쌓인 화면과 같음). 화면 끄기는 닫은 뒤
const hvScreen1 = hvScreen;
hvScreen = function (off) { if (!off && !sleeping && !game && cur().v === "pdf") { esc(); return } hvScreen1(off) };
const hvCancel0 = cancelSend;
cancelSend = function () { const p = pendingSend; hvCancel0(); MUSE.unsent(p) };
function hvSeenTick() {
  if (sleeping || !MUSE.here()) return;
  const T = tabNow(), s = T.sid ? find(T.sid) : null;
  if (s && unseen(s)) { seen.add(qkey(s)); leds(); draw() }
}
const HD = { subs: new Set(), snap: null, sig: "", talk: 0, w: -1, lastSid: null };
// 바깥 화면이 보는 세션 = 기기가 세션 칸이면 그 칸, 앱 칸이면 마지막으로 본 세션 (없으면 첫 세션, 세션이 없으면 null)
function hdTab() {
  const T = tabNow(); if (T && T.k === "muse") { HD.lastSid = T.sid; return T }
  return TABS.find(t => t.k === "muse" && t.sid === HD.lastSid) || TABS.find(t => t.k === "muse") || null;
}
function hdStr(v) { return v == null ? "" : String(v) }
function hdSnap() {
  const T = hdTab(), sid = hdStr(T && T.sid), s = sid ? find(sid) : null, O = s ? MUSE.opts(s) : null, r = s ? s.req : null, p = pendingSend;
  return {
    conn: !data ? "wait" : Date.now() - lastOk < 10000 ? "on" : "off",
    tabs: TABS.filter(t => t.k === "muse" && t.sid).map(t => {
      const x = find(t.sid) || {};
      return { id: t.sid, title: hdStr((data && data.full && data.full[t.sid]) || x.title || t.n), kind: hdStr(x.agent || hvAi(t.sid)), acct: hdStr(x.acct), state: hdStr(x.state),
               note: hdStr(x.note), text: hdStr(x.text), ask: hdStr(x.ask), unseen: !!hvUnseen(t.sid) };
    }),
    current: sid,
    prompt: O && r ? { sid, rid: hdStr(r.id), kind: hdStr(r.kind), head: hdStr(O.head), tool: hdStr(r.tool), desc: hdStr(O.desc || r.desc), why: hdStr(r.why),
                       options: O.list.map(o => hdStr(o.t)) } : null,
    pending: p ? { sid: hdStr(p.sid), label: hdStr(p.label), until: p.at || 0 } : null,
    talk: HD.talk,
    view: hdView(),
    accts: ((data && data.accts) || []).map(a => ({ key: hdStr(a.key), kind: hdStr(a.kind), label: hdStr(a.label), def: !!a.def })),
  };
}
function hdView() {
  const c = stack.find(x => x.v === "pdf");
  return c ? { sid: hdStr(c.sid), path: hdStr(c.path), name: hdStr(c.name), state: c.st, error: hdStr(c.err), page: c.p + 1, pages: c.pages.length } : null;
}
function hdOpen(sid, path) {
  const s = find(hdStr(sid)), p = hdStr(path), f = docFiles(p)[0];
  if (!s || game || !f || f.path !== p) { edge(); return false }
  input(); if (tabNow().sid !== s.id) hvGo(s.id); stack = [stack[0]]; docOpen(s.id, f); return true;
}
function hdNotify() {
  const s = hdSnap(), k = JSON.stringify(s);
  if (k === HD.sig) return;
  HD.sig = k; HD.snap = s;
  HD.subs.forEach(f => { try { f(s) } catch (e) { setTimeout(() => { throw e }, 0) } });
}
function hdTalk() { HD.talk++; hdNotify() }
function hdSend(text) {
  const t = hdStr(text).trim(), T = hdTab();
  if (!t) { edge(); return { ok: false, error: "empty" } }
  if (!T || !T.sid) { edge(); toast("PC 세션 없음"); return { ok: false, error: "nosession" } }
  return hvTell(T.sid, t);
}
function hdAnswer(sid, rid, i) {
  const s = find(hdStr(sid)), O = s ? MUSE.opts(s) : null, it = O ? O.list[i] : null;
  if (!it || hdStr(s.req.id) !== hdStr(rid)) { edge(); return false }
  input(); MUSE.pick(s, it); return true;
}
window.HermesDevice = Object.freeze({
  version: 1,
  snapshot() { if (!HD.snap) hdNotify(); return HD.snap },
  subscribe(fn) { if (typeof fn !== "function") return () => {}; HD.subs.add(fn); return () => { HD.subs.delete(fn) } },
  select(id) { if (id) hvGo(hdStr(id)) },
  send: hdSend,
  answer: hdAnswer,
  cancel() { if (!pendingSend) return false; cancelSend(); return true },
  logo(kind) { return HV_LOGO[kind] || "" },
  files(text) { return docFiles(text).map(f => Object.assign({}, f)) },
  open: hdOpen,
});
// 뷰어 손가락: 끌어서 이동 · 옆으로 밀면 쪽 넘김 (원래 크기) · 두 번 탭 = 2 배. 화면 배율 (기기 크기 · 글자 크기) 을 나눠 화면 px 로
(() => {
  const scr = $("scr"); let g = null, tap = { t: 0, x: 0, y: 0 }, raf = 0;
  const pdf = () => { const c = cur(); return c.v === "pdf" && c.st === "ok" && !game ? c : null };
  const kOf = () => (scr.getBoundingClientRect().width / scr.offsetWidth) || 1;
  scr.addEventListener("pointerdown", e => {
    const c = pdf(), box = e.target.closest && e.target.closest(".pdfv"); if (!c || !box) return;
    const k = kOf(), r = box.getBoundingClientRect();
    g = { id: e.pointerId, x: e.clientX, y: e.clientY, cx: c.x, cy: c.y, k, bx: (e.clientX - r.left) / k, by: (e.clientY - r.top) / k, moved: false };
    try { scr.setPointerCapture(e.pointerId) } catch (x) {}
  });
  scr.addEventListener("pointermove", e => {
    if (!g || e.pointerId !== g.id) return; const c = pdf(); if (!c) { g = null; return }
    const dx = (e.clientX - g.x) / g.k, dy = (e.clientY - g.y) / g.k;
    if (!g.moved && Math.hypot(dx, dy) < 8) return; g.moved = true;
    c.x = g.cx - dx; c.y = g.cy - dy;
    if (!raf) raf = requestAnimationFrame(() => { raf = 0; if (pdf()) draw() });
  });
  const end = e => {
    if (!g || e.pointerId !== g.id) return; const c = pdf(), a = g; g = null; if (!c) return;
    const dx = (e.clientX - a.x) / a.k, dy = (e.clientY - a.y) / a.k;
    if (a.moved) { if (c.z === 1 && Math.abs(dx) > 60 && Math.abs(dx) > Math.abs(dy) * 1.5) { c.x = a.cx; c.y = a.cy; pdfMove(c, dx < 0 ? 1 : -1, 0) } return }
    const now = Date.now();
    if (now - tap.t < 320 && Math.hypot(a.bx - tap.x, a.by - tap.y) < 30) { tap.t = 0; pdfZoom(c, a.bx, a.by); return }
    tap = { t: now, x: a.bx, y: a.by };
  };
  scr.addEventListener("pointerup", end); scr.addEventListener("pointercancel", e => { if (g && e.pointerId === g.id) g = null });
})();
S.theme = "light";
addEventListener("resize", () => { layout(); draw() });
addEventListener("keydown", () => { if (!audio) try { audio = new (window.AudioContext || window.webkitAudioContext)(); audio.resume() } catch (e) {} }, true);
layout(); draw(); loadSettings(); loadGames();
if (window.ResizeObserver) new ResizeObserver(() => { const w = $("p2-devbox").clientWidth; if (w !== HD.w) { HD.w = w; layout(); draw() } }).observe($("p2-devbox"));
poll(); setInterval(poll, 2000); setInterval(leds, 2000); setInterval(hvSeenTick, 300);
window.dispatchEvent(new Event("hermesdevice"));
'''

# 남은 코드 고칠 곳 (정확히 그 수만큼 있어야 함)
JS_EDITS = (
    ('"불빛 1 · 2 · 3 = 고정 세션 · L1 빛 = 새 소식 · 뮤즈 (듣기 파랑 · 생각 보라)"', '""'),
    ('    out.push({ t: "PC에서 답하기", act: "pc", cls: "sub" });\n', ""),
    ('out.push({ t: "거부", act: "deny", cls: "deny" }, { t: "PC에서 답하기", act: "pc", cls: "sub" });',
     'out.push({ t: "거부", act: "deny", cls: "deny" });'),
    ('"말로 할 일 → 회사컴에 새 세션 (리모트 켜짐)"', '""'),
    ("keepAwake(); if (!K && !guessK()) openCal();", "keepAwake();"),
    ("else if (it.newSess) stack.push({ v: \"new\", sel: 0 });", "else if (it.newSess) { hdTalk(); return }"),
    ('if (it.connItem) { if (CONN.rekey) camOpenQr(); else lstOpen({ v: "lst", kind: "conn", sel: 0 }); return }',
     'if (it.connItem) { edge(); toast("뇌에 다시 붙는 중"); return }'),
    ('" · 누르면 연결 화면"', '""'),
    (' xmlns="http://www.w3.org/2000/svg"', ""),
    ('im.src = "/api/attach/img?msg=" + c.msg + "&name=" + encodeURIComponent(c.name); ', ""),
    ('send(r, { behavior: it.act }, ', 'send(r, { behavior: it.act, always: false }, '),
    ('const NOTIFY_T = { dev: "기기 진동", phone: "폰 알림", tg: "텔레" }, NOTIFY_RO = { dev: "기기 진동으로", phone: "폰 알림으로", tg: "텔레로" }, NOTIFY_OPTS = ["", "dev", "phone", "tg"];',
     'const NOTIFY_T = { dev: "기기 진동" }, NOTIFY_RO = { dev: "기기 진동으로" }, NOTIFY_OPTS = ["", "dev"];'),
    # 시안 2 → 뇌 (12/18)
    ("function kNow() { return K || guessK() || 6.01 }",
     'function kNow() { const b = $("p2-devbox"), w = b ? b.clientWidth : innerWidth; return Math.max(2, Math.min((w - 30) / BODY.w, 9)) }'),
    ("if (d && Object.keys(d).length) { Object.assign(S, d); saveLocal();",
     'if (d && Object.keys(d).length) { Object.assign(S, d, { theme: "light", dimMin: 0 }); saveLocal();'),
    ("t = setTimeout(() => { held = true; if (!input()) toggleLand() }, LAND_MS)", "t = setTimeout(() => { held = true; input() }, LAND_MS)"),
    ("else if (p && p.sid && find(p.sid)) { stack = [stack[0]]; openSession(p.sid) }",
     "else if (p && p.sid && find(p.sid)) { stack = [stack[0]]; hvGo(p.sid) }"),
    ('"Esc 누르면 취소"', '"전환 키 = 취소"'),
    # 답 속 파일 뷰어 (1.4): 화면 키 = 닫기 (확대 중이어도) · 받은 쪽 그림 풀어 줌
    ('if (c.v === "pdf" && c.z > 1) { c.z = 1; c.x = 0; c.y = 0; beep([392], 0.06, 0.1); draw(); return }',
     'if (c.v === "pdf") { stack.pop(); docFree(); beep([392], 0.06, 0.1); draw(); hdNotify(); return }'),
    # 손가락 (12/18): 휠 가운데 누름 자리 지름 44px 이상
    ('dir = Math.hypot(dx, dy) < r.width / 2 * 0.4 ? "C"', 'dir = Math.hypot(dx, dy) < Math.max(r.width / 2 * 0.4, 22) ? "C"'),
    # 앱 칸 (1.3): 녹음 칸 = 녹음 카드 줄만 · 카메라 = 사진만 · 갤러리 여러 장 고르기 없음
    ('    else if (s.draft) { if (!(items[i - 1] && items[i - 1].draft)) view.appendChild(el("div", "dsec", "보낼 준비 " + items.filter(x => x.draft).length)); const d = findDraft(s.draft); if (d) view.appendChild(draftRow(d, sel, sk)) }\n', ""),
    ('view.appendChild(sk === "ml" ? mailRow(s, sel) : sk === "vm" ? memoRow(s, sel) : chatRow(s, sel, K))', "view.appendChild(memoRow(s, sel))"),
    ('"사진 · 스캔 · QR"', '"사진"'),
    ('const CAM_MODES = [["photo", "사진"], ["scan", "스캔"], ["qr", "QR"]]', 'const CAM_MODES = [["photo", "사진"]]'),
    ('["좌우", "모드"], ["위아래", "줌"]', '["좌우", "칸"], ["위아래", "줌"]'),
    ('hint(["가운데", "크게"], ["길게", "여러 장"], ["Esc", "뒤로"])', 'hint(["가운데", "크게"], ["Esc", "뒤로"])'),
    ('    if (!c.multi) { c.multi = new Set([ph.id]); tick(); draw(); return }\n'
     '    if (!c.multi.size) { edge(); toast("먼저 사진을 골라 줘"); return }\n'
     '    stack.push({ v: "gmulti", ids: [...c.multi], sel: 0 }); tick(); draw();\n', "    edge();\n"),
    ('galOpen().then(() => { if (cur().v === "home" && tabNow().k === "game") draw() });', 'galOpen().then(() => { if (cur().v === "home") draw() });'),
    ('d: "가로로 돌려서 · 진짜 게임은 기기 microSD"', 'd: "가로로 돌려서 · 롬은 PC 의 games 폴더"'),
    # 세션 열기 = 그 세션 칸으로
    ("} else openSession(it.id); tick(); draw();", "} else { hvGo(it.id); tick(); return } tick(); draw();"),
    ("if (hits.length === 1) { openSession(hits[0].id); tick(); draw(); return }", "if (hits.length === 1) { hvGo(hits[0].id); tick(); return }"),
    # 머리말 X-Hermes 는 안 씀 (감싸기가 지우기도 함)
    ('headers: { "X-Hermes": "1", "Content-Type": "application/octet-stream" }', 'headers: { "Content-Type": "application/octet-stream" }'),
    ('headers: { "Content-Type": "image/jpeg", "X-Hermes": "1" }', 'headers: { "Content-Type": "image/jpeg" }'),
    # L1 (1.3): 누르는 동안 = 말하기, 0.45 초 미만 = 바깥 글 입력칸 · 세션 칸에서 말하면 그 세션에
    ("if (l1.down) return; l1.down = true;", "if (l1.down) return; l1.down = true; l1.t = Date.now();"),
    ('voiceHeld = false; if (rec) recStop(); else { const c = cur(); if (c.v === "voice" && c.phase === "rec") { stack.pop(); draw() } }',
     'voiceHeld = false; if (rec) recStop(); else { const c = cur(); if (c.v === "voice" && c.phase === "rec") { stack.pop(); draw() } }\n'
     '  if (Date.now() - (l1.t || 0) < 450) hdTalk();'),
    ('target = cur().v === "read" ? cur().id : null;', 'target = cur().v === "read" ? cur().id : MUSE.here() ? tabNow().sid : null;'),
    ('  if (c.target) {\n    const s = voiceTarget({ id: c.target });\n    if (s) return sendSpoken(s, text);\n    const s2 = find(c.target);\n'
     '    if (!s2) { edge(); toast("세션이 목록에서 빠짐"); draw(); return }\n'
     '    if (s2.req && s2.req.kind === "perm") { edge(); toast("허락 요청에 먼저 답해 줘"); draw(); return }\n'
     '    if (s2.state === "stalled" && /^오류/.test(s2.note || "")) { edge(); toast("오류로 멈춘 세션이라 못 넣어요"); draw(); return }\n'
     '    return queueSend({ tell: true, sid: s2.id, text, msg: "보냄 · " + text });\n  }\n',
     '  if (c.target) { hvTell(c.target, text, true); draw(); return }\n'),
)
DOSEND = (("  if (DEMO) {\n    ok = true; const s = find(p.sid);", "  } else try {\n", "  try {\n"),
          ('    const res = p.draft ? await post("/api/draft"', ': await post("/api/answer", p.body);',
           '    const res = p.stop ? await post("/api/stop", { id: p.sid })\n'
           '              : p.rec ? await post("/api/rec", { id: p.rec, act: p.act, sid: p.sid })\n'
           '              : p.tell ? await post("/api/tell", { sid: p.sid, text: p.text })\n'
           '              : await post("/api/answer", p.body);'))
# 꼴로 고칠 곳 (정규식, 몇 곳) — 계정 이름처럼 이 파일에 적지 않을 글
RX_EDITS = ((r' \+ \(s\.acct === "\w+" \? " · 둘째" : ""\)', "", 1),
            (r'  if \(dup && s\.acct === "\w+" && twins\.some\(x => x\.acct !== "\w+"\)\) tt\.appendChild\(el\("span", "tag acct", "둘째"\)\);\n', "", 1))
HELP_A, HELP_B = '[["위 · 아래", ', '["불빛", "1 · 2 · 3 = 고정 세션 · L1 = 다른 앱 새 소식"]]'
HELP = ('[["위 · 아래", "선택지 · 답 속 파일 고르기 · 지난 대화 올려 보기"], ["가운데", "고른 것 보내기 · 파일 열기 · 긴 답 펼치기 · 글 입력칸"], '
        '["파일 뷰어", "좌우 = 쪽 · 위아래 = 이동 · 가운데 = 2 배 · 화면 키 = 닫기"], '
        '["가운데 길게", "일하는 세션 멈추기"], ["왼 · 오", "칸 넘기기 (세션 칸끼리 · 앱 칸끼리)"], '
        '["화면 (위 키)", "화면 끄기 · 켜기"], ["전환 (아래 키)", "세션 칸 ↔ 앱 칸 (녹음 · 게임 · 카메라 · 갤러리 · 설정) · 보내기 취소"], '
        '["L1 · 키보드 L", "누른 채 말하기: 세션 칸 = 그 세션에 · 녹음 카드 = 말한 세션으로 · 사진 = 메모 · 짧게 = 글 입력칸"], '
        '["키보드", "↑ ↓ ← → · Enter · Esc = 화면 · Tab = 전환 · H = 길게"], ["불빛", "1 · 2 · 3 = 앞 세션 칸 셋"]]')

HTML_EDITS = (
    ("(소리 · 화면 켜 두기 · L1 마이크)", "(소리 · 화면 켜 두기)"),
    ("<b>/hermes</b>", "<b>Hermes</b>"),
    ('<a id="toChrome" href="#">크롬으로 열기 (삼성 인터넷은 다크 모드가 색을 바꿈)</a>', ""),
)
BELOW = '<div id="below"><span></span><br><a href="#" id="calopen">크기 맞추기</a></div>'

# 한 문서 틀: 머리 · 옆 칸 · 키 안내 = React 자리 (web-src/src/device-ui → /web/device-ui.js), 기기 = 가운데 상자 (기기 코드가 p2-devbox 를 씀)
BOX = "p2-devbox"
UI_MOUNTS = ("hd-head", "hd-side", "hd-keys")
FRAME = """<div class="hd-page">
<header class="hd-head" id="hd-head"></header>
<div class="hd-dev"><div class="p2-devbox" id="p2-devbox">
@@DEVICE@@
</div></div>
<div class="hd-side" id="hd-side"></div>
<div class="hd-keys" id="hd-keys"></div>
</div>"""
SCRIPTS = ('<script src="/web/device.js" defer></script>', '<script type="module" src="/web/device-ui.js"></script>')
# 폰 알림 (1.4.12): 아이폰 「홈 화면에 추가」 = 홈 화면 앱 (웹 푸시는 이 앱에서만 됨) → 이름표 · 아이콘
HOME_APP = (*('<link rel="icon" type="image/png" sizes="%dx%d" href="/web/icon-%d.png">' % (s, s, s) for s in (16, 32, 192)),
            '<link rel="manifest" href="/manifest.webmanifest">', '<link rel="apple-touch-icon" href="/web/icon-180.png">',
            '<meta name="apple-mobile-web-app-capable" content="yes">', '<meta name="apple-mobile-web-app-title" content="Hermes">')
STYLES = ('<link rel="stylesheet" href="/web/device.css">', '<link rel="stylesheet" href="/web/device-ui.css">')
# device.css 통째로 이 층 (Tailwind 층 순서 사이). 순서 선언은 device.css 가 먼저 읽혀서 정함
LAYER = "hermes-device"
LAYERS = "@layer properties, theme, base, %s, components, utilities;\n" % LAYER
# 기기 상자 안 = Tailwind preflight · 공용 base 를 걷어 냄 (0 구체도라 기기 규칙이 다 이김) + 예전 바깥 페이지가 기기 단추에 주던 것
RESET_CSS = """
:where(#p2-devbox), :where(#p2-devbox) *, :where(#p2-devbox) ::before, :where(#p2-devbox) ::after { all: revert }
:where(#p2-devbox) :where(button, input, textarea) { font: inherit; color: inherit; letter-spacing: inherit }
"""

# 기기 애니메이션 이름 중 device-ui.css (Tailwind) 와 겹치는 것 → 바꿈 (층 밖 @keyframes 가 층 안 것을 이겨서 기기 모양이 바뀜)
KEYFRAMES = (("pulse", "hvpulse"),)

# 기기 CSS 뒤에 붙일 것: 한 문서 틀 (PC = 기기 왼쪽 · 옆 칸 오른쪽, 폰 = 위아래) · 손가락 자리 · 허락 점 · 401 안내
EXTRA_CSS = """
html, body { height: auto; overflow: visible; background: var(--background, #f5f5f7); touch-action: manipulation }
body { font-family: Pretendard, -apple-system, "Apple SD Gothic Neo", "Noto Sans KR", "Malgun Gothic", sans-serif; color: var(--foreground, #1d1d1f); -webkit-font-smoothing: antialiased }
.hd-page { max-width: 1080px; margin: 0 auto; padding: 0 20px 48px; display: grid; gap: 8px 28px; grid-template-columns: 420px minmax(0, 1fr); grid-template-areas: "head head" "dev side" "keys side"; grid-template-rows: auto auto 1fr; align-items: start }
.hd-head { grid-area: head; min-width: 0; min-height: 72px }
.hd-dev { grid-area: dev; min-width: 0 }
.hd-side { grid-area: side; min-width: 0 }
.hd-keys { grid-area: keys; min-width: 0 }
@media (max-width: 900px) {
  .hd-page { grid-template-columns: minmax(0, 1fr); grid-template-areas: "head" "dev" "side" "keys"; grid-template-rows: none; padding: 0 12px 32px; gap: 8px }
  .hd-head { min-height: 60px }
  .hd-dev { width: 100%; max-width: 440px; margin: 0 auto }
}
.p2-devbox { position: relative; width: 100%; height: 560px; line-height: normal; letter-spacing: normal; -webkit-font-smoothing: auto; color: #ddd; font-family: -apple-system, "Pretendard", "Noto Sans KR", "Malgun Gothic", sans-serif; -webkit-tap-highlight-color: transparent }
.p2-devbox { -webkit-user-select: none; user-select: none; -webkit-touch-callout: none; touch-action: manipulation }
.p2-devbox { overflow-x: clip }
#pad::after { content: ""; position: absolute; inset: -14px; border-radius: 50% }
.l1hit::after { content: ""; position: absolute; left: -14px; top: -14px; right: 0; bottom: 0 }
#scr .hvdots i.q { background: #ff9f0a }
#scr .mu .mufeed .hvfile { display: flex; align-items: center; gap: 10px; margin: 8px 0 2px; padding: 9px 12px; border-radius: 14px; background: var(--cell); font-size: 17px; font-weight: 600; line-height: 1.3; color: var(--tx) }
#scr .mu .mufeed .hvfile span { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap }
#scr .mu .mufeed .hvfile.sel { box-shadow: inset 0 0 0 2.5px var(--blue) }
#scr .mu .hvfile .fk, #scr .mh .dot.doc { flex: none; background: #e5484d }
#scr .mu .hvfile .fk { width: 40px; padding: 4px 0; border-radius: 6px; font-size: 11px; font-weight: 800; color: #fff; text-align: center; letter-spacing: .3px }
#scr .mu .hvfile .fk.html, #scr .mh .dot.doc.html { background: #0a84ff }
#scr .mu .hvfile .fk.img, #scr .mh .dot.doc.img { background: #30a46c }
#scr .view .pdfv .pg { position: absolute; left: 0; top: 0; display: block; max-width: none; transform-origin: 0 0; box-shadow: 0 2px 10px rgba(0,0,0,.22); background: #fff }
#scr .view .pdfv .pgwait { display: flex; align-items: center; justify-content: center; font-size: 17px; color: #85858b }
#scr .view .pdfv .pgno { position: absolute; left: 50%; bottom: 10px; transform: translateX(-50%); padding: 4px 12px; border-radius: 12px; background: rgba(0,0,0,.62); color: #fff; font-size: 15px; font-weight: 600; white-space: nowrap; pointer-events: none }
#locked { position: fixed; left: 0; right: 0; top: 45%; z-index: 9; margin: 0; padding: 0 16px; text-align: center; font-size: 17px; color: var(--foreground, #1d1d1f) }
#locked[hidden] { display: none }
body.locked > :not(#locked) { display: none !important }
#locked .pinf { display: flex; flex-wrap: wrap; justify-content: center; gap: 8px; margin-top: 18px }
#locked .pinf input { width: 10em; font-size: 22px; letter-spacing: 2px; text-align: center; padding: 8px 10px; border: 1px solid #c7c7cc; border-radius: 10px; background: #fff; color: #1d1d1f }
#locked .pinf button { font-size: 17px; padding: 8px 18px; border: 0; border-radius: 10px; background: #0a84ff; color: #fff }
#locked .pinf small { flex-basis: 100%; font-size: 13px; color: #6e6e73 }
#locked .pinf small.bad { color: #d70015 }
"""
# 위 전부 = 이 정본용 설정 (시험은 작은 가짜 정본에 맞춘 설정을 넘김)
SPEC = {"drop": DROP, "drop_stmt": DROP_STMT, "drop_unit": DROP_UNIT, "between": ((HELP_A, HELP_B, HELP),) + DOSEND, "edits": JS_EDITS, "rx": RX_EDITS,
        "tail_keep": TAIL_KEEP, "tail_keep_stmt": TAIL_KEEP_STMT, "tail_drop": TAIL_DROP, "tail_drop_stmt": TAIL_DROP_STMT,
        "tail_edits": TAIL_EDITS, "tail_css": TAIL_CSS, "aik_css": AIK_CSS,
        "head": STUBS + BRAIN_HEAD, "tail": BRAIN_TAIL, "html_edits": HTML_EDITS, "below": BELOW,
        "frame": FRAME, "reset_css": RESET_CSS, "stars": 1, "keyframes": KEYFRAMES, "css": EXTRA_CSS, "logos": LOGOS,
        "vp_add": ",interactive-widget=resizes-content"}


def _private():
    """tools/release.py 의 개인 정보 꼴 (같은 목록을 씀)."""
    spec = importlib.util.spec_from_file_location("hermes_release", ROOT / "tools" / "release.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.PRIVATE


def scrub_pairs(path):
    """실명 목록 → [(찾을, 바꿀)] (긴 것 먼저). 내용은 어디에도 안 냄."""
    if not path:
        raise BuildError("HERMES_SCRUB (실명 목록 파일 경로) 가 없어요")
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        raise BuildError("HERMES_SCRUB 파일을 못 읽었어요") from None
    pairs = []
    for ln in text.splitlines():
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        a, _, b = ln.partition("=")
        if a.strip():
            pairs.append((a.strip(), b.strip()))
    return sorted(pairs, key=lambda p: -len(p[0]))


def check(files, scrub=()):
    """만든 파일 검사 → 문제 목록 (빈 목록 = 통과). files = {이름: 글}. 실명은 몇 번째 낱말 · 몇 줄만."""
    bad = []
    html, js, css = files.get("device.html", ""), files.get("device.js", ""), files.get("device.css", "")
    if re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html, re.I):
        bad.append("device.html: 안쪽 <script>")
    if re.search(r"<style", html, re.I):
        bad.append("device.html: 안쪽 <style>")
    if re.search(r"\sstyle\s*=", html, re.I):
        bad.append("device.html: style= 속성")
    if re.search(r"\son[a-z]+\s*=", html, re.I):
        bad.append("device.html: on* 속성")
    if re.findall(r"<script\b[^>]*>", html, re.I) != [t[:t.index(">") + 1] for t in SCRIPTS]:
        bad.append("device.html: 정해 둔 것 밖 스크립트 (device.js · device-ui.js 만)")
    if [t for t in re.findall(r"<link\b[^>]*>", html, re.I) if t not in HOME_APP] != list(STYLES):
        bad.append("device.html: 정해 둔 것 밖 link (device.css · device-ui.css 만)")
    for i in (BOX,) + UI_MOUNTS:
        if html.count('id="%s"' % i) != 1:
            bad.append("device.html: 자리 없음 " + i)
    if re.search(r"<iframe|<object|<embed", html, re.I):
        bad.append("device.html: 틀 · 끼움 요소")
    ids = re.findall(r'\sid="([^"]+)"', html)
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        bad.append("device.html: id 겹침 " + " ".join(dup))
    for name, s in files.items():
        if re.search(r"https?:|//[a-z0-9.-]+\.[a-z]{2,}/", s, re.I):
            bad.append(name + ": 바깥 주소")
        if re.search(r"javascript:", s, re.I):
            bad.append(name + ": javascript: 주소")
        for p in sorted(set(re.findall(r"/api/[\w/]*", s))):
            if p != "/api/" and p not in BRAIN_API:      # "/api/" = 감싸기의 앞머리 검사
                bad.append("%s: 뇌에 없는 주소 %s" % (name, p))
        for rx, what in _private():
            if re.search(rx, s):
                bad.append("%s: %s" % (name, what))
        for w in FORBID:
            if w in s:
                bad.append("%s: 내부 낱말 %s (%d 줄)" % (name, w, _line(s, s.index(w))))
        for i, (w, _) in enumerate(scrub, 1):
            if w in s:
                bad.append("%s: 실명 목록 %d 번째 낱말 (%d 줄)" % (name, i, _line(s, s.index(w))))
    if re.search(r"\beval\s*\(|new\s+Function\b|setTimeout\(\s*['\"`]|setInterval\(\s*['\"`]", js):
        bad.append("device.js: eval · 글 실행")
    if "X-Hermes-Web" not in js or "hermesFetch" not in js:
        bad.append("device.js: X-Hermes-Web 감싸기 없음")
    if re.search(r"@import|@font-face|url\((?!\s*['\"]?data:)", css, re.I):
        bad.append("device.css: 바깥 파일 · 글꼴")
    body = css.split("\n", 1)[1] if "\n" in css else ""
    if not (body.startswith(LAYERS + "@layer %s {\n" % LAYER) and body.endswith("\n}\n")
            and body.count("@layer") == 2 and not _css_outside(body[len(LAYERS):])):
        bad.append("device.css: @layer %s 밖 규칙" % LAYER)
    for name in ("device.html", "device.js", "device.css"):
        if MADE not in files.get(name, ""):
            bad.append(name + ": 맨 위 안내 줄 없음")
    return bad


def _css_outside(css):
    """@layer 한 덩어리 뒤에 남은 글이 있나 (중괄호 짝으로 셈, 글 · 주석 안 중괄호는 strip_css 가 이미 처리)."""
    depth, end = 0, None
    for i, c in enumerate(css):
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                end = i
                break
    return end is None or bool(css[end + 1:].strip())


def _pick(us, sp):
    """꼬리 묶음 → (남김, 뺌). 묶음마다 정해 둔 표시가 꼭 하나 맞아야 함 · 표시마다 꼭 한 번 쓰여야 함."""
    keep_n, drop_n = set(sp["tail_keep"]), set(sp["tail_drop"])
    keep_s, drop_s = tuple(sp["tail_keep_stmt"]), tuple(sp["tail_drop_stmt"])
    if keep_n & drop_n or set(keep_s) & set(drop_s):
        raise BuildError("꼬리: 남김 · 뺌 둘 다에 있는 표시")
    kept, dropped, used = [], [], []
    for u in us:
        if u["names"]:
            key = " ".join(u["names"])
            hit = [("k", key)] if key in keep_n else [("d", key)] if key in drop_n else []
        else:
            hit = [("k", m) for m in keep_s if u["text"].startswith(m)] + [("d", m) for m in drop_s if u["text"].startswith(m)]
        if len(hit) != 1:
            raise BuildError("꼬리 %d 줄 묶음을 %s: %s" % (u["line"], "모름" if not hit else "여러 표시가 가리킴",
                                                        " ".join(u["names"]) or u["text"][:40]))
        used.append(hit[0][1])
        (kept if hit[0][0] == "k" else dropped).append(u)
    left = (keep_n | drop_n | set(keep_s) | set(drop_s)) - set(used)
    if left:
        raise BuildError("꼬리에 없는 표시: " + " · ".join(sorted(left)))
    if len(used) != len(set(used)):
        raise BuildError("꼬리: 한 표시가 두 묶음을 가리킴")
    return kept, dropped


def build_js(src_js, tail_js, logos, spec=None, need_only=False):
    """정본 스크립트 + 꼬리 → (device.js 글, 꼬리에서 가져온 CSS)."""
    sp = spec or SPEC
    DROP, DROP_STMT = set(sp["drop"]), sp["drop_stmt"]
    js = strip_js(src_js)
    us = units(js)
    declared = {n for u in us for n in u["names"]}
    miss = DROP - declared
    if miss:
        raise BuildError("뺄 이름이 정본에 없음: " + " ".join(sorted(miss)))
    kept, dropped, used_stmt = [], [], set()
    DROP_UNIT, used_unit = tuple(sp.get("drop_unit", ())), []
    for u in us:
        names = u["names"]
        hit = [m for m in DROP_UNIT if u["text"].startswith(m)]
        if hit:
            used_unit += hit
            dropped.append(u)
            continue
        if names and any(n in DROP for n in names):
            rest = [n for n in names if n not in DROP]
            if rest:
                raise BuildError("%d 줄 묶음에 안 뺄 이름도 있음: %s" % (u["line"], " ".join(rest)))
            dropped.append(u)
            continue
        hit = [m for m in DROP_STMT if not names and m in u["text"]]
        if len(hit) > 1:
            raise BuildError("%d 줄 문장이 뺄 글 둘에 걸림" % u["line"])
        if hit:
            if hit[0] in used_stmt:
                raise BuildError("뺄 문장 글이 두 곳: " + hit[0])
            used_stmt.add(hit[0])
            dropped.append(u)
            continue
        kept.append(u)
    if set(DROP_STMT) - used_stmt:
        raise BuildError("뺄 문장을 못 찾음: " + " · ".join(sorted(set(DROP_STMT) - used_stmt)))
    if sorted(used_unit) != sorted(DROP_UNIT):
        raise BuildError("뺄 묶음이 꼭 한 곳씩이 아님: " + " · ".join(DROP_UNIT))
    if kept[0]["text"] != '"use strict";':
        raise BuildError('정본 스크립트 첫 줄이 "use strict"; 가 아님')
    body = "\n".join(u["text"] for u in kept[1:]) + "\n"
    for a, z, new in sp["between"]:
        body = edit_between(body, a, z, new)
    for e in sp["edits"]:
        body = edit(body, *e)
    for rx, new, n in sp.get("rx", ()):
        body, c = re.subn(rx, new, body)
        if c != n:
            raise BuildError("꼴로 고칠 자리 %d 곳 (기대 %d)" % (c, n))
    # 꼬리: 묶음마다 남김 / 뺌
    tus = units(strip_js(tail_js))
    tkept, tdropped = _pick(tus, sp)
    tail = "".join(u["text"] + "\n" for u in tkept)
    for e in sp["tail_edits"]:
        tail = edit(tail, *e, where="꼬리")
    css = ""
    if sp.get("tail_css"):
        mark, a, z = sp["tail_css"]
        unit = [u for u in tdropped if u["text"].startswith(mark)]
        if len(unit) != 1:
            raise BuildError("꼬리 CSS 묶음이 한 곳이 아님")
        css = between(unit[0]["text"], a, z, "꼬리 CSS").strip("\n") + "\n" + sp.get("aik_css", "")
    head = strip_js(SHIM + sp["head"])
    end = strip_js(sp["tail"])
    for k in sp.get("logos", ()):
        mark = "__HV_LOGO_%s__" % k.upper()
        if head.count(mark) != 1 or k not in logos:
            raise BuildError("로고 자리 · 그림이 안 맞음: " + k)
        head = head.replace(mark, logos[k])
    if "__HV_LOGO_" in head + end:
        raise BuildError("로고 자리표가 남음")
    kept_names = {n for u in kept + tkept for n in u["names"]}
    gone = {n for u in dropped + tdropped for n in u["names"]} - kept_names      # 꼬리가 다시 쓰던 이름 (kNow) 은 정본 것이 남음
    want = (refs(body) | refs(tail) | refs(head) | refs(end)) & gone
    have = {n for u in units(head) + units(end) for n in u["names"]}
    if need_only:
        return sorted(want - have)
    if want - have:
        raise BuildError("뺀 이름을 남은 코드가 부름 (껍데기 필요): " + " ".join(sorted(want - have)))
    if have & kept_names:
        raise BuildError("껍데기 이름이 남은 코드와 겹침: " + " ".join(sorted(have & kept_names)))
    return '"use strict";\n' + head + body + tail + end, css


def _parts(dev_text, page_text):
    m = re.search(r"<style>(.*?)</style>", dev_text, re.S)
    scripts = re.findall(r"<script>(.*?)</script>", dev_text, re.S)
    b = re.search(r"<body>(.*?)<script>", dev_text, re.S)
    if not (m and b) or len(scripts) != 5:
        raise BuildError("기기 화면 꼴이 달라요 (style 1 · script 5 · body)")
    pv = re.findall(r'<meta name="viewport" content="([^"]*)">', page_text)
    if len(pv) != 1:
        raise BuildError("바깥 페이지 꼴이 달라요 (viewport 1)")
    return m.group(1), scripts, b.group(1), pv[0]


def device_css(dcss, sp):
    """기기 CSS → @layer 한 덩어리. 기기의 맨 위 * 규칙은 기기 상자 안으로만 (예전엔 문서 전체)."""
    css = strip_css(dcss)
    if sp.get("stars") is not None:
        css, n = re.subn(r"(?m)^\*(\s*\{)", r":where(#%s), :where(#%s) *\1" % (BOX, BOX), css)
        if n != sp["stars"]:
            raise BuildError("기기 CSS: * 규칙 %d 곳 (기대 %d)" % (n, sp["stars"]))
    if re.search(r"(?m)^\s*\*", css):
        raise BuildError("기기 CSS: 모르는 * 규칙")
    return css


def build(dev_text, page_text, logo_bytes, scrub, spec=None):
    """기기 html 글 · 바깥 페이지 글 (viewport) · {로고 이름: png 바이트} · 실명 목록 → ({파일: 글}, 실명 바꾼 수)"""
    sp = spec or SPEC
    dcss, scripts, dbody, vp = _parts(dev_text, page_text)
    vp += sp.get("vp_add", "")
    h = hashlib.sha256()
    for part in (dev_text, page_text) + tuple(logo_bytes[k] for k in sorted(logo_bytes)):
        h.update(part if isinstance(part, bytes) else part.encode("utf-8"))
        h.update(b"\0")
    sha = h.hexdigest()[:12]
    logos = {k: "data:image/png;base64," + base64.b64encode(v).decode("ascii") for k, v in logo_bytes.items()}
    js, tcss = build_js(scripts[2], scripts[3] + "\n" + scripts[4], logos, sp)
    if js.count("data:image/png;base64,") != len(sp.get("logos", ())):
        raise BuildError("device.js: 로고 그림 수가 달라요")
    inner = sp.get("reset_css", "").lstrip("\n") + device_css(dcss, sp) + tcss + sp["css"].lstrip("\n")
    for a, z in sp.get("keyframes", ()):
        inner, n = re.subn(r"(@keyframes\s+|animation(?:-name)?\s*:\s*)%s(?![\w-])" % re.escape(a), r"\g<1>" + z, inner)
        if not n or re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(a), inner):
            raise BuildError("기기 CSS: 애니메이션 이름 %s 을 다 못 바꿈" % a)
    css = LAYERS + "@layer %s {\n%s}\n" % (LAYER, inner)
    device = re.sub(r"<!--.*?-->", "", dbody, flags=re.S).strip("\n")
    for e in sp["html_edits"]:
        device = edit(device, *e, where="device.html")
    if sp["below"]:
        if len(re.findall(r'<div id="below">.*?</div>', device)) != 1:
            raise BuildError("device.html: #below 가 한 곳이 아님")
        device = re.sub(r'<div id="below">.*?</div>', sp["below"], device)
    frame = sp.get("frame", FRAME)
    if frame.count("@@DEVICE@@") != 1:
        raise BuildError("틀: 기기 자리가 한 곳이 아님")
    markup = frame.replace("@@DEVICE@@", device)
    html = ("<!doctype html>\n<!-- %s · 시안 sha256 %s -->\n<html lang=\"ko\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"%s\">\n<meta name=\"referrer\" content=\"no-referrer\">\n"
            "<meta name=\"color-scheme\" content=\"light dark\">\n<title>Hermes 가상 기기</title>\n"
            + "\n".join(HOME_APP) + "\n%s\n%s\n</head>\n<body>\n<p id=\"locked\" hidden>%s</p>\n%s\n</body>\n</html>\n"
            ) % (MADE, sha, vp, "\n".join(STYLES), "\n".join(SCRIPTS), LOCKED, markup)
    files = {"device.html": html,
             "device.js": "// %s · 시안 sha256 %s\n%s" % (MADE, sha, js),
             "device.css": "/* %s · 시안 sha256 %s */\n%s" % (MADE, sha, css)}
    hits = 0
    for name in files:
        s = files[name]
        for a, z in WORDS:
            s = s.replace(a, z)
        for a, z in scrub:
            hits += s.count(a)
            s = s.replace(a, z)
        files[name] = s
    bad = check(files, scrub)
    if bad:
        raise BuildError("검사 실패:\n  " + "\n  ".join(bad))
    return files, hits


def read_logos(folder, names=LOGOS):
    out = {}
    for k in names:
        p = Path(folder) / (k + ".png")
        try:
            out[k] = p.read_bytes()
        except OSError:
            raise BuildError("로고가 없어요: " + p.name) from None
        if out[k][:8] != b"\x89PNG\r\n\x1a\n":
            raise BuildError("로고가 PNG 가 아니에요: " + p.name)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="가상 기기 화면 만들기")
    ap.add_argument("dev", help="시안 2 기기 화면 html (빌드된 것)")
    ap.add_argument("page", help="시안 2 바깥 페이지 html (원본)")
    ap.add_argument("logos", help="로고 폴더 (claude.png · gemini.png)")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--need", action="store_true", help="껍데기가 더 필요한 이름만 보기")
    a = ap.parse_args(argv)
    try:
        dev = Path(a.dev).read_text(encoding="utf-8")
        page = Path(a.page).read_text(encoding="utf-8")
        logos = read_logos(a.logos)
        if a.need:
            s = _parts(dev, page)[1]
            print(" ".join(build_js(s[2], s[3] + "\n" + s[4], {k: "data:image/png;base64," for k in logos}, need_only=True)))
            return 0
        files, hits = build(dev, page, logos, scrub_pairs(os.environ.get("HERMES_SCRUB")))
    except BuildError as e:
        print("빌드 실패:", e, file=sys.stderr)
        return 1
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for name, s in files.items():
        (out / name).write_text(s, encoding="utf-8", newline="\n")
        print("%s  %d 바이트" % (name, len(s.encode("utf-8"))))
    print("실명 바꾼 곳 %d" % hits)
    return 0


if __name__ == "__main__":
    sys.exit(main())
