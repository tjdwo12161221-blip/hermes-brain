"""가상 기기 화면 만들기: 디자인 시안 2 (기기 화면 + 바깥 페이지) → hermes/web/device.html · device.js · device.css

  HERMES_SCRUB=<지울 실명 목록 파일> python tools/build_device.py <기기 html> <바깥 페이지 html> <로고 폴더> [--out 폴더]

  기기 html     = 시안 2 빌더가 만든 기기 화면 (style 1 · script 5 = 머리 · 얼굴 그림 · 정본 · 꼬리 · 시안 2 꼬리)
  바깥 페이지   = 시안 2 바깥 페이지 원본 (style 1 · shell() 템플릿 · 자리표 그대로)
  로고 폴더     = claude.png · gemini.png (data URI 로 넣음)

실명 목록 = 줄마다 「찾을=바꿀」 (= 없으면 지우기, # 줄은 건너뜀). 내용은 메모리에서만 씀 — 출력 · 로그에 안 냄.
다시 돌리면 같은 결과. 하는 일:
  1. 기기 화면 + 바깥 페이지를 한 문서로 (틀에 못 넣음 = frame-ancestors 'none'). 스타일 · 스크립트는 바깥 파일로, 주석 지움
  2. 뇌 세션 하나 = 옆으로 넘기는 칸 하나 (맨 앞 = 새 세션 칸) · 전환 키 = 설정. 뮤즈 · 앱 칸 (녹음 · 게임 · 카메라 · 갤러리) 은 뺌
     = 맨 위 수준 선언째 빼고 빈 껍데기 (STUBS) 로. 남은 코드가 부르는 이름은 다 껍데기에 있어야 함 (빌드가 셈)
  3. 꼬리 스크립트의 맨 위 묶음은 하나하나 남김 / 뺌 중 하나로 정해 둠 (모르는 묶음 = 멈춤)
  4. 말하기 = 바깥 페이지 글 입력칸 (L1 · 키보드 L · 큰 단추) → 세션 칸이면 /api/tell, 새 세션 칸이면 /api/new
  5. 같은 곳 /api/ 요청 = 머리말 X-Hermes-Web: 1 (fetch 감싸기 하나) · 뇌에 없는 /api 는 안 보냄 · 401 = 안내 한 줄
  6. 검사 (check): 안쪽 스크립트 · 스타일 · on* · style= · javascript: · 바깥 주소 · eval · 뇌에 없는 /api ·
     release.py 개인 정보 꼴 · 내부 낱말 · 실명 · id 겹침 → 하나라도 있으면 실패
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
BRAIN_API = ("/api/state", "/api/session", "/api/settings", "/api/tell", "/api/new", "/api/stop", "/api/answer")
LOCKED = "터미널에서 hermes open 으로 여세요"
LOGOS = ("claude", "gemini")
# 화면 글에서 바꿀 내부 낱말 (긴 것 먼저) · 바꾼 뒤 남으면 실패
WORDS = (("회사컴 관제탑", "뇌"), ("회사컴이", "PC가"), ("관제탑", "뇌"), ("회사컴", "PC"), ("카톡", "톡"))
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


# ── 바깥 페이지 CSS: 클래스 · 변수 · 애니메이션 이름 앞에 p2- (기기 CSS 와 안 겹치게), 뺀 칸 규칙은 버림 ──
def _css_blocks(css):
    """맨 위 규칙 → [(앞글, 안글)] (안글 = 중괄호 안, @media 는 다시 나눔)."""
    out, i, n = [], 0, len(css)
    while i < n:
        j = css.find("{", i)
        if j < 0:
            if css[i:].strip():
                raise BuildError("CSS 끝에 남은 글")
            break
        depth, k = 0, j
        while k < n:
            if css[k] == "{":
                depth += 1
            elif css[k] == "}":
                depth -= 1
                if not depth:
                    break
            k += 1
        if depth:
            raise BuildError("CSS 중괄호 짝이 안 맞음")
        out.append((css[i:j].strip(), css[j + 1:k]))
        i = k + 1
    return out


def page_css(css, sp):
    css = strip_css(css)
    css = re.sub(r"--(%s)\b" % "|".join(sp["page_vars"]), r"--p2-\1", css)
    dead = set(sp["page_dead"])

    def sel_ok(sel):
        if any(re.search(r"(^|[\s>+~,(])%s\b" % t, sel) for t in sp["page_dead_tags"]):
            return False
        return not (set(re.findall(r"\.(-?[A-Za-z_][\w-]*)", sel)) & dead)

    def rules(text):
        res = []
        for pre, body in _css_blocks(text):
            if pre.startswith("@media"):
                inner = rules(body)
                if inner:
                    res.append(pre + "{\n" + "".join(inner) + "}\n")
                continue
            if pre.startswith("@keyframes"):
                res.append(re.sub(r"@keyframes\s+([\w-]+)", r"@keyframes p2\1", pre) + "{" + body + "}\n")
                continue
            if pre.startswith("@"):
                raise BuildError("바깥 페이지 CSS: 모르는 @ 규칙 " + pre[:30])
            sels = [s.strip() for s in pre.split(",") if s.strip() and s.strip() != "*" and sel_ok(s.strip())]
            if not sels:
                continue
            sels = [re.sub(r"\.(-?[A-Za-z_][\w-]*)", r".p2-\1", s) for s in sels]
            for name in sp["page_anims"]:
                body = re.sub(r"(animation\s*:\s*)%s\b" % name, r"\1p2" + name, body)
            res.append(",".join(sels) + "{" + body.strip() + "}\n")
        return res

    return "".join(rules(css))


def page_markup(tmpl, sp):
    """shell() 템플릿 → 바깥 페이지 마크업 (클래스 · id 에 p2-). 기기 자리 = @@DEVICE@@"""
    for a, z in sp["page_cut"]:
        tmpl = edit_between(tmpl, a, z, "", where="바깥 페이지")
    for e in sp["page_edits"]:
        tmpl = edit(tmpl, *e, where="바깥 페이지")
    if "${" in tmpl or "<iframe" in tmpl:
        raise BuildError("바깥 페이지: 템플릿 자리표 · iframe 이 남음")
    tmpl = re.sub(r'class="([^"]*)"', lambda m: 'class="%s"' % " ".join("p2-" + c for c in m.group(1).split()), tmpl)
    tmpl = re.sub(r'\bid="([^"]*)"', r'id="p2-\1"', tmpl)
    tmpl = re.sub(r'\bfor="([^"]*)"', r'for="p2-\1"', tmpl)
    lines = [ln.rstrip() for ln in tmpl.split("\n")]
    return "\n".join(ln for ln in lines if ln.strip())


# ── 무엇을 빼고 무엇을 넣나 (정본 스크립트) ──
# 뺄 맨 위 이름 (한 묶음에 여러 이름이면 다 들어 있어야 함)
DROP = set("""
DEMO FEAT SETTINGS TABS MUSE
MUSMODE MUS musSave musTitle mmss musPos musNext musPrev musGo musStep musRowText musOpen musRow musView musRoll musClick musLong musPad
recWhen recLine APP appCls recItem
SKIN ME chatParse kClock kTime PERSON_SVG TG_GRAD avatar dayText whenLong durLong FILE_SVG fileBox busyLine chatRow mailRow wave memoRow
recBtn miniRow PHOTOS_SVG starGrid appRows chatFeed mailHead memoHead
camStream camBusy camVid camBox camOpen camStart camStop camErrText CAM_MODES ZOOMS qrT camMode camSide camZoom camFrame thumbOf toBlobP
blobToCanvas newId galAdd camShoot qrLoop qrParse qrItems qrAct GAL galOpen galStore galPut galFind galUrl galDel galView markSent photoItems
sessItems photoAct photoErr photoPost noteQ photoSendSess photoToPc photoToPhone multiItems multiSend qrSendSess
recDetail openRec DEMO_LINES DRAFT_APP drafts findDraft DEMO_ATT RU DEMO_TR DEMO_ROOMS FILE_ACTS PANEL TR trFor demoKaRead draftRow agoLong
draftBody confBody filePreview panelHead panelOps panelView panelDraw panelAct PDFC fileOf pdfFile pdfPage demoPage pdfThumb pdfDraw pdfMove
pdfZoom fetchRec recTargets recItems recAct recSpoken
ACCT_T ugWarn ugColor ugNow resetText usageList usageTop ringSvg usagePill USAGE_OLD usageAsked usageWant agoText usageItem usageAlert demoUsage
recLeave callHide attLoad photoStep SPEEDS gameSpeed
CONN connSave LINK_T bigSendOk batText PC_MOCK pcT pcText pcRow camOpenQr pcHere pcState pcRead pcGo lstOpen lstBack lstSpec qrMock
GAMES newRound EMU_BTN loadGames emuInit gfile emuStart emuUp noteSlot savSig emuSave emuState emuAll saveItems whenText gameStart gameStop
GAME_LONG_MS GAME_MENU_MS GMENU gameMenu menuClose menuShow menuHd slotItems listAct menuAct gtap gpad gameStep gameRender gameDraw gameHud
gameLoop toPcm16 MEET_SLICE_S meetClock meetStart meetTick meetFlush meetSend meetStop recStart recStop l1Down l1Up
demoDrafts demoData u8 pushSetup imgEl
""".split())
# 뺄 맨 위 문장 (이름 없는 것) = 이 글이 든 묶음 하나씩
DROP_STMT = ("setInterval(musStep", "--tgpatL", 'galOpen().then(() => { if (cur().v === "home"', "hermesConnMock",
             'QS.get("pc")', 'if (DEMO) { $("demo")', 'addEventListener("resize"', "loadSettings(); loadGames();",
             "navigator.getBattery", "poll(); setInterval(poll", "(function toChrome()")

# 꼬리 스크립트 (시안 2 의 꼬리 둘) 맨 위 묶음: 남김 / 뺌. 이름 있는 묶음 = 이름, 없는 문장 = 첫 글
TAIL_KEEP = ("hvIsMuse", "hvLayer0", "hvLayer", "HV_MS", "hvSlide", "hvDots", "hvHead", "hvLockLine", "hvScreen",
             "hvAutoK", "hvIsAuto", "hvAuto", "hvSide0", "hvDraw0", "hvGo")
TAIL_KEEP_STMT = ("S.dimMin = 0;", 'try { localStorage.setItem("helpSeen"', 'addEventListener("pointerdown"',
                  "side = function", "draw = function")
TAIL_DROP = ("kNow", "hvLeds0", "hvBuzz", "hvApply", "hvBase", "hvPoll", "hvNames", "hvPill", "hvSeen", "hvUnseen",
             "hvSessLed", "hvSaid", "hvPadSide0", "hvRoll0", "hvAskPhoto", "HV_AIK", "hvLogo", "hvAiSync", "hvApply0")
TAIL_DROP_STMT = ("leds = function", "hvPoll(); setInterval", "setInterval(() => { if (!sleeping && MUSE.here() && HV.s",
                  "layout(); draw();", "HV.v2 = true;", 'S.theme = "light";', "kNow = function", "if (data) { data.sessions",
                  "setInterval(() => {\n  if (!sleeping && MUSE.here()) {", "padSide = function", "roll = function",
                  '(() => { const st = document.createElement("style");', "hvApply = function", "hvNames(); layout(); draw();")
# 뺀 꼬리 묶음에서 가져올 CSS (시안 2 가 스크립트로 붙이던 로고 크기 규칙) + AI 색
TAIL_CSS = ('(() => { const st = document.createElement("style");', "st.textContent = `", "` + Object.entries(HV_AIK)")
AIK_CSS = ("#scr .mu .ai-claude, #scr .mu .ai-claude ~ .hvaitag { --aic: #d97757 }\n"
           "#scr .mu .ai-gemini, #scr .mu .ai-gemini ~ .hvaitag { --aic: #ffffff }\n")
TAIL_EDITS = (
    ("  if (game) return;\n  if (stack.length > 1 && !hvIsAuto())",
     "  if (game) return;\n  if (pendingSend) { cancelSend(); return }\n  if (stack.length > 1 && !hvIsAuto())"),
    ('(x ? (x[1] === "breathe" ? " w" : " u") : "")', '(x ? " " + x[2] : "")'),
)

# 맨 위 (use strict 바로 뒤): fetch 감싸기 · 401 안내 한 줄
SHIM = r'''
const BRAIN_API = ["/api/state", "/api/session", "/api/settings", "/api/tell", "/api/new", "/api/stop", "/api/answer"];
const fetchRaw = window.fetch.bind(window);
function lockLine(on) { document.body.classList.toggle("locked", on); const p = document.getElementById("locked"); if (p) p.hidden = !on }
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
'''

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
const MUS = { list: [] }, GAL = { list: [] }, CONN = { rekey: false }, recDetail = {}, PANEL = [], GAMES = [];
const GAME_LONG_MS = 1500, GAME_MENU_MS = 3000;
function none() {}
function no() { return false }
function nothing() { return [] }
function blank() { return el("span") }
const appRows = no, usageList = nothing, drafts = nothing, findDraft = none, usagePill = none, usageAlert = none, usageItem = blank;
const recItem = blank, fileBox = blank, musRowText = () => "", meetClock = () => "", recLeave = none, openRec = none, loadGames = none;
const pushSetup = none, camStop = none, gameSpeed = none, gameMenu = none, menuClose = none, menuAct = none, gpad = none, gtap = none;
const gameDraw = none, gameStart = none, emuAll = none, emuSave = none, meetStart = none, meetStop = none;
const SKIN = {}, DRAFT_APP = {}, ACCT_T = {}, USAGE_OLD = 600, CAM_MODES = [["photo", ""]], ZOOMS = [1], PHOTOS_SVG = "";
let camStream = null, camBusy = false;
const camVid = null, galFind = none, demoData = none, demoKaRead = none, usageWant = none, lstSpec = () => ({ title: "", rows: [] });
const musOpen = none, musView = none, musRoll = none, musClick = none, musLong = none, musPad = none;
const camOpen = none, camStart = none, camSide = none, camZoom = none, camShoot = none, qrLoop = none, galView = none, photoStep = none;
const photoAct = none, photoSendSess = none, multiSend = none, qrSendSess = none, panelAct = none, pdfMove = none, pdfZoom = none, recAct = none;
const qrItems = nothing, photoItems = nothing, sessItems = nothing, multiItems = nothing, panelOps = nothing, recItems = nothing, saveItems = nothing;
const kTime = () => "", camErrText = () => "", camMode = () => "photo", galUrl = () => "", ugColor = () => "", ugNow = none;
const resetText = () => "", ringSvg = () => "", whenText = () => "", recWhen = () => "", recLine = () => "", appCls = () => "";
const imgEl = blank, avatar = blank, chatFeed = blank, mailHead = blank, memoHead = blank, qrMock = blank;
'''

# 뇌 칸: 칸 목록 (TABS) · 세션 칸 화면 (MUSE 자리, 시안 2 의 칸 모양 그대로) · 불빛 · L1
BRAIN_HEAD = r'''
const HV = { v2: true, last: {}, jump: null, aik: "", order: [], st: {}, ids: new Set(), wantNew: 0 };
const HV_AIK = { claude: ["C", "#d97757"], gemini: ["G", "#ffffff"] };
const HV_LOGO = { claude: "__HV_LOGO_CLAUDE__", gemini: "__HV_LOGO_GEMINI__" };
function hvAi(id) { const k = String(id || "").split(":")[0]; return Object.keys(HV_AIK).includes(k) ? k : "x" }
function hvMark(id) { return (String(id || "").split(":")[0].charAt(0) || "?").toUpperCase() }
function hvLogoEl(T, cls) {
  if (HV_LOGO[T.ai]) { const im = document.createElement("img"); im.alt = ""; im.src = HV_LOGO[T.ai]; if (cls) im.className = cls; return im }
  return el("b", cls || null, T.mark || "?");
}
const TABS = [
  { k: "muse", sid: null, t: "NEW", n: "새 세션", ai: "claude", mark: "C", cls: "a-mu", led: "#e6d9c2" },
  { k: "set", t: "ST", n: "설정", cls: "a-st", led: "#d1d1d6" },
];
function hvPill(T) { return T.k === "set" ? (data && Date.now() - lastOk < 10000 ? "연결됨" : "끊김") : "" }
function hvUnseen(sid) { const s = sid ? find(sid) : null; return s && unseen(s) ? 1 : 0 }
function hvSessLed(sid) {
  const s = sid ? find(sid) : null; if (!s) return null;
  if (s.state === "working") return ["#0a84ff", "breathe", "w"];
  if (s.state === "question") return ["#ff9f0a", "solid", "q"];
  return unseen(s) ? ["#34c759", "solid", "u"] : null;
}
function hvAiSync() {
  if (!data) return;
  const L = all(), ids = L.map(s => s.id), born = ids.filter(id => !HV.ids.has(id));
  ids.forEach(id => HV.ids.add(id));
  L.forEach(s => {
    const was = HV.st[s.id]; HV.st[s.id] = s.state;
    if (was === "working" && (s.state === "done" || s.state === "question") && (sleeping || !MUSE.here() || tabNow().sid !== s.id)) HV.jump = s.id;
  });
  HV.order = HV.order.filter(id => ids.includes(id)).concat(ids.filter(id => !HV.order.includes(id)));
  const k = JSON.stringify(HV.order.map(id => [id, find(id).title]));
  if (k !== HV.aik) {
    HV.aik = k;
    const h = stack[0], cur0 = TABS[h.tab || 0], lm = HV.last.muse != null ? TABS[HV.last.muse] : null, la = HV.last.app != null ? TABS[HV.last.app] : null;
    const by = new Map(TABS.filter(t => t.sid).map(t => [t.sid, t])), first = TABS.find(t => t.k === "muse" && !t.sid), set = TABS.find(t => t.k === "set");
    const mid = HV.order.map(id => {
      const t = by.get(id) || { k: "muse", sid: id, ai: hvAi(id), mark: hvMark(id), cls: "a-mu", led: "#e6d9c2" };
      t.n = String(find(id).title || "세션").slice(0, 16); t.t = t.n; return t;
    });
    TABS.length = 0; TABS.push(first, ...mid, set);
    const fix = T => { const i = T ? TABS.indexOf(T) : -1; return i < 0 ? null : i };
    const i = fix(cur0); if (i == null) { h.tab = 0; h.key = null; h.sel = 0; stack = [h] } else h.tab = i;
    HV.last.muse = fix(lm); HV.last.app = fix(la); h.keys = {};
  }
  if (HV.wantNew && born.length && Date.now() - HV.wantNew < 120000) { HV.wantNew = 0; hvGo(born[born.length - 1]) }
}
function l1Down() { $("kL1").dataset.down = "1"; leds(); if (!sleeping) hap("tick"); input(); p2Focus() }
function l1Up() { delete $("kL1").dataset.down; leds() }
const MUSE = (() => {
  const PURPLE = "#af52de", GREEN = "#34c759", ORANGE = "#ff9f0a", RED = "#ff3b30", BLUE = "#0a84ff", FEED_N = 3;
  const M = { off: 0, osid: undefined, osel: 0, open: {}, sig: {}, at: {}, busy: {}, sent: {} };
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
      if (r.ok) { feeds[id] = await r.json(); M.at[id] = Date.now() }
    } catch (e) {}
    M.busy[id] = false;
    const s = sess(); if (s && s.id === id && here()) draw(); else p2Chat();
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
      return { me: plain(t.me), a: plain(fin.map(x => x.t).join("\n\n")), mid: mid.length ? plain(mid[mid.length - 1].t) : "" };
    });
  }
  function opts(s) {
    const r = s && s.req; if (!r || M.sent[r.id]) return null;
    if (r.kind === "perm") return { head: "해도 돼?", list: [{ t: "허용", act: "allow" }].concat(r.always ? [{ t: "항상 허용 · " + r.always, act: "always" }] : [], [{ t: "거부", act: "deny" }]) };
    const q = r.kind === "ask" && r.questions ? r.questions[0] : null, L = q ? (q.options || []).map(o => o.label) : (r.options || []);
    return L.length ? { head: q ? q.header || q.q || "질문" : "▸ 다음", list: L.map(t => ({ t: String(t), act: "text" })) } : null;
  }
  function pick(s, it) {
    const r = s.req; M.sent[r.id] = 1; M.osel = 0; M.off = 0;
    if (it.act === "text") { queueSend({ tell: true, sid: s.id, text: it.t, rid: r.id, stay: true, msg: "보냄 · " + it.t }); return }
    queueSend({ r, body: { id: r.id, behavior: it.act === "deny" ? "deny" : "allow", always: it.act === "always" }, sid: s.id, stay: true,
                msg: it.act === "deny" ? "거부함" : it.act === "always" ? "항상 허용함" : "허용함" });
  }
  function unsent(p) { const id = p && (p.rid || (p.body && p.body.id)); if (id) delete M.sent[id] }
  function view(v, hint) {
    const T = tabNow(), s = sess(), [txt, col] = stateText(s);
    if (M.osid !== T.sid) { M.osid = T.sid; M.off = 0; M.osel = 0 }
    const box = el("div", "mu v2"), hd = el("div", "muhd"), av = el("div", "muav hvai ai-" + T.ai);
    av.appendChild(hvLogoEl(T)); hd.appendChild(av); hd.appendChild(el("div", "mun", T.n));
    const st = el("div", "must"); st.appendChild(el("i")); st.appendChild(document.createTextNode(txt)); hd.appendChild(st);
    box.style.setProperty("--muc", col); box.appendChild(hd); v.appendChild(box);
    const b2 = el("div", "mu2"); box.appendChild(b2);
    const fd = el("div", "mufeed feed"); b2.appendChild(fd);
    if (s) want(s);
    const L = turns(s), O = opts(s), working = !!s && s.state === "working";
    if (!L.length && !O && !working) box.classList.add("hvempty");
    L.forEach((t, i) => {
      const last = i === L.length - 1, key = s.id + ":" + L.length;
      if (t.me) fd.appendChild(el("div", "me", t.me));
      if (t.a) { const fold = isLong(t.a) && !(last && M.open[key]); const b = el("div", "md" + (fold ? (last ? " fold" : " fold old") : ""), t.a); if (last) b.id = "muLast"; fd.appendChild(b) }
      else if (t.mid) fd.appendChild(el("div", "md", t.mid));
    });
    if (working) { const b = el("div", "md hvtyping"), ph = -(Date.now() % 1200); for (let k = 0; k < 3; k++) { const d = el("i"); d.style.animationDelay = (ph + k * 160) + "ms"; b.appendChild(d) } fd.appendChild(b) }
    if (s && s.state === "stalled") fd.appendChild(el("div", "md err", s.note || "멈춤"));
    const max = Math.max(0, fd.scrollHeight - fd.clientHeight); M.off = Math.min(M.off, max); fd.scrollTop = max - M.off;
    if (O) {
      const r = s.req;
      if (r.kind === "perm") { const c = el("div", "hvcard"); c.appendChild(el("div", "ct", (r.tool || "도구") + " 허락 요청")); c.appendChild(el("div", "cx", r.desc || r.tool || "")); if (r.why) c.appendChild(el("div", "ca", r.why)); b2.appendChild(c) }
      M.osel = Math.max(0, Math.min(O.list.length - 1, M.osel));
      const ob = el("div", "hvopts"); ob.appendChild(el("div", "hvoh", O.head));
      O.list.forEach((o, i) => { const x = el("div", "hvopt" + (i === M.osel ? " sel" : "")); x.appendChild(el("b", null, String(i + 1))); x.appendChild(el("span", null, o.t)); ob.appendChild(x) });
      b2.appendChild(ob); fd.scrollTop = fd.scrollHeight;
      hint(["위아래", "고르기"], ["가운데", "보내기"]);
    } else hint(["L1", s ? "글로 말하기" : "할 일 적기"], ["좌우", "칸"]);
  }
  function roll(d) {
    const s = sess(), O = opts(s);
    if (O) { const n = M.osel + d; if (n < 0 || n >= O.list.length) { edge(); return true } M.osel = n; tick(); draw(); return true }
    const fd = document.querySelector("#scr .mufeed"); if (!fd) { edge(); return true }
    const max = Math.max(0, fd.scrollHeight - fd.clientHeight), off = Math.max(0, Math.min(max, M.off - d * 90));
    if (off === M.off) { edge(); return true }
    M.off = off; fd.scrollTop = max - off; tick(); return true;
  }
  function click() {
    const s = sess(), O = opts(s);
    if (O) { tick(); pick(s, O.list[Math.max(0, Math.min(O.list.length - 1, M.osel))]); return true }
    const L = turns(s), e = L[L.length - 1], key = s ? s.id + ":" + L.length : "";
    if (e && e.a && isLong(e.a)) { M.open[key] = !M.open[key]; M.off = 0; tick(); draw(); return true }
    tick(); l1Down(); l1Up(); return true;
  }
  function hold() {
    const s = sess();
    if (s && s.state === "working" && !s.stopping) { stopSession(s); return true }
    edge(); return true;
  }
  function sent() { M.off = 0 }
  return { here, view, roll, click, hold, talk: () => false, led: () => null, turns, opts, pick, unsent, sent, stateText };
})();
'''

# 맨 끝: 불빛 · 그리기 · 크기 감싸기, 바깥 페이지 (세션 단추 줄 · 대화 · 말하기 칸 · 접기), 시작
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
draw = function () { hvAiSync(); hvDraw1(); p2Sync() };
const hvLayout1 = layout;
layout = function () {
  hvLayout1();
  const box = $("p2-devbox"), k = kNow(), dev = $("dev");
  box.style.height = Math.round(BODY.h * k + 64) + "px";
  dev.style.left = ((box.clientWidth - CONTENT_W * k) / 2 - CONTENT_X0 * k) + "px"; dev.style.top = "52px";
};
const hvCancel0 = cancelSend;
cancelSend = function () { const p = pendingSend; hvCancel0(); MUSE.unsent(p) };
function hvSeenTick() {
  if (sleeping || !MUSE.here()) return;
  const T = tabNow(), s = T.sid ? find(T.sid) : null;
  if (s && unseen(s)) { seen.add(qkey(s)); leds(); draw() }
}
const P2 = { seg: "", chat: "", ses: undefined, at: undefined };
function p2Tab() { const T = tabNow(); if (T && T.k === "muse") return T; const L = HV.last.muse != null ? TABS[HV.last.muse] : null; return L && L.k === "muse" ? L : TABS[0] }
function p2Sync() { p2Seg(); p2Chat(); p2Conn() }
function p2Fade() {
  const g = $("p2-seg"); if (!g) return;
  const L = g.scrollLeft > 2, R = g.scrollLeft + g.clientWidth < g.scrollWidth - 2;
  const m = (L || R) ? `linear-gradient(90deg, ${L ? "transparent 0, #000 28px" : "#000 0"}, ${R ? "#000 calc(100% - 28px), transparent 100%" : "#000 100%"})` : "";
  g.style.webkitMaskImage = m; g.style.maskImage = m;
}
function p2Seg() {
  const g = $("p2-seg"), T = p2Tab(), M = TABS.filter(t => t.k === "muse"), sig = JSON.stringify([M.map(t => [t.sid, t.n]), T.sid]);
  if (sig === P2.seg) return; P2.seg = sig;
  const x = g.scrollLeft; g.textContent = "";
  M.forEach((t, i) => {
    const b = el("button", (t.sid ? "p2-ai" : "p2-mu") + (t === T ? " p2-on" : "")); b.type = "button"; b.title = t.n;
    b.appendChild(t.sid ? hvLogoEl(t, "p2-lg") : el("span", "p2-lg p2-new", "+")); b.appendChild(document.createTextNode(t.n));
    b.addEventListener("click", () => hvGo(t.sid)); g.appendChild(b);
    if (!i && M.length > 1) g.appendChild(el("span", "p2-sep"));
  });
  $("p2-ph").textContent = T.n; $("p2-t").placeholder = T.sid ? T.n + " 에 할 말" : "새 세션에 맡길 일";
  g.scrollLeft = x;
  const on = g.querySelector(".p2-on");
  if (on && P2.ses !== T.sid) {
    P2.ses = T.sid;
    if (on.offsetLeft < g.scrollLeft) g.scrollLeft = on.offsetLeft - 24;
    else if (on.offsetLeft + on.offsetWidth > g.scrollLeft + g.clientWidth) g.scrollLeft = on.offsetLeft + on.offsetWidth - g.clientWidth + 24;
  }
  p2Fade();
}
function p2Chat() {
  const T = p2Tab(), s = T.sid ? find(T.sid) : null, box = $("p2-chat"), O = s ? MUSE.opts(s) : null, L = MUSE.turns(s);
  const sig = JSON.stringify([T.sid, L, s && s.state, s && s.note, O && O.list.map(o => o.t)]);
  if (sig === P2.chat) return; P2.chat = sig;
  const atEnd = box.scrollHeight - box.scrollTop - box.clientHeight < 40;
  box.textContent = "";
  const bub = (cls, text) => { const w = el("div", cls); w.appendChild(el("div", "p2-b", text)); box.appendChild(w) };
  if (!L.length && !O && !(s && s.state === "working")) { box.appendChild(el("div", "p2-empty", T.sid ? "아직 대화가 없어요." : "할 일을 적으면 PC 에 새 세션이 열려요.")); P2.at = T.sid; return }
  L.forEach(t => { if (t.me) bub("p2-me", t.me); if (t.a) bub("p2-mu", t.a); else if (t.mid) bub("p2-mu p2-wait", t.mid) });
  if (s && s.state === "working") bub("p2-mu p2-wait", "일하는 중…");
  if (s && s.state === "stalled") bub("p2-mu p2-err", s.note || "멈춤");
  if (O) {
    const r = s.req;
    if (r.kind === "perm") bub("p2-mu", (r.tool || "도구") + " 허락 요청\n" + (r.desc || "") + (r.why ? "\n" + r.why : ""));
    const ob = el("div", "p2-opts");
    O.list.forEach(it => { const b = el("button", null, it.t); b.type = "button"; b.addEventListener("click", () => { const x = find(T.sid); if (x && MUSE.opts(x)) { input(); MUSE.pick(x, it) } }); ob.appendChild(b) });
    box.appendChild(ob);
  }
  if (atEnd || P2.at !== T.sid) box.scrollTop = box.scrollHeight; P2.at = T.sid;
}
function p2Conn() {
  const c = $("p2-conn"), on = !!data && Date.now() - lastOk < 10000, t = !data ? "뇌에 붙는 중" : on ? "뇌 연결됨" : "뇌 끊김";
  if (c.textContent !== t) { c.textContent = t; c.className = "p2-pill" + (data ? (on ? " p2-on" : " p2-off") : "") }
}
function p2Show() { $("p2-f").scrollIntoView({ block: "nearest" }) }
function p2Focus() { const t = $("p2-t"); setTimeout(() => { t.focus({ preventScroll: true }); p2Show() }, 0) }
function p2Send() {
  const t = $("p2-t"), text = t.value.trim(), T = p2Tab();
  if (!text) { edge(); return }
  if (!T.sid) { t.value = ""; newSession(text); return }
  const s = find(T.sid);
  if (!s) { edge(); toast("세션이 목록에서 빠짐"); return }
  if (s.req && s.req.kind === "perm") { edge(); toast("허락 요청에 먼저 답해 줘"); return }
  t.value = ""; MUSE.sent(); queueSend({ tell: true, sid: s.id, text, stay: true, msg: "보냄 · " + text });
}
(function p2Init() {
  const g = $("p2-seg"), t = $("p2-t");
  g.addEventListener("scroll", p2Fade, { passive: true });
  g.addEventListener("wheel", e => { if (Math.abs(e.deltaY) > Math.abs(e.deltaX) && g.scrollWidth > g.clientWidth) { g.scrollLeft += e.deltaY; e.preventDefault() } }, { passive: false });
  document.querySelectorAll(".p2-fold .p2-fh").forEach(h => h.addEventListener("click", e => {
    if (!matchMedia("(max-width:900px)").matches || e.target.closest("input,label,select,textarea,button")) return;
    h.closest(".p2-fold").classList.toggle("p2-open");
  }));
  $("p2-talk").addEventListener("click", () => { l1Down(); l1Up() });
  $("p2-f").addEventListener("submit", e => { e.preventDefault(); p2Send() });
  t.addEventListener("keydown", e => {
    e.stopPropagation(); if (e.isComposing || e.keyCode === 229) return;
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); p2Send() } else if (e.key === "Escape") { e.preventDefault(); t.blur() }
  });
  t.addEventListener("keyup", e => e.stopPropagation());
  if (window.visualViewport) visualViewport.addEventListener("resize", () => { if (document.activeElement === t) p2Show() });
})();
S.theme = "light";
addEventListener("resize", () => { layout(); draw(); p2Fade() });
layout(); draw(); loadSettings();
poll(); setInterval(poll, 2000); setInterval(leds, 2000); setInterval(hvSeenTick, 300);
'''

# 남은 코드 고칠 곳 (정확히 그 수만큼 있어야 함)
JS_EDITS = (
    ('"불빛 1 · 2 · 3 = 고정 세션 · L1 빛 = 새 소식 · 뮤즈 (듣기 파랑 · 생각 보라)"', '""'),
    ('    out.push({ t: "PC에서 답하기", act: "pc", cls: "sub" });\n', ""),
    ('out.push({ t: "거부", act: "deny", cls: "deny" }, { t: "PC에서 답하기", act: "pc", cls: "sub" });',
     'out.push({ t: "거부", act: "deny", cls: "deny" });'),
    ('"말로 할 일 → 회사컴에 새 세션 (리모트 켜짐)"', '"할 일을 적으면 PC 에 새 세션"'),
    ('"새 세션 여는 중 · 리모트 켜짐"', '"새 세션 여는 중"'),
    ("keepAwake(); if (!K && !guessK()) openCal();", "keepAwake();"),
    ("else if (it.newSess) stack.push({ v: \"new\", sel: 0 });", "else if (it.newSess) { l1Down(); l1Up(); return }"),
    ('if (it.connItem) { if (CONN.rekey) camOpenQr(); else lstOpen({ v: "lst", kind: "conn", sel: 0 }); return }',
     'if (it.connItem) { edge(); toast("뇌에 다시 붙는 중"); return }'),
    ('" · 누르면 연결 화면"', '""'),
    (' xmlns="http://www.w3.org/2000/svg"', ""),
    ('im.src = "/api/attach/img?msg=" + c.msg + "&name=" + encodeURIComponent(c.name); ', ""),
    ('  if (DEMO) { stack = [stack[0]]; toast("보기용 예시 · 새 세션은 안 열어요"); return }\n', ""),
    ('headers: { "Content-Type": "application/json", "X-Hermes": "1" }', 'headers: { "Content-Type": "application/json" }'),
    ('"회사컴에 못 보냈어요"', '"뇌에 못 보냈어요"', 2),
    ('send(r, { behavior: it.act }, ', 'send(r, { behavior: it.act, always: false }, '),
    ('const NOTIFY_T = { dev: "기기 진동", phone: "폰 알림", tg: "텔레" }, NOTIFY_RO = { dev: "기기 진동으로", phone: "폰 알림으로", tg: "텔레로" }, NOTIFY_OPTS = ["", "dev", "phone", "tg"];',
     'const NOTIFY_T = { dev: "기기 진동" }, NOTIFY_RO = { dev: "기기 진동으로" }, NOTIFY_OPTS = ["", "dev"];'),
    # 시안 2 → 뇌 (12/18)
    ("function kNow() { return K || guessK() || 6.01 }",
     'function kNow() { const b = $("p2-devbox"), w = b ? b.clientWidth : innerWidth; return Math.max(2, Math.min((w - 30) / BODY.w, 9)) }'),
    ("if (d && Object.keys(d).length) { Object.assign(S, d); saveLocal();",
     'if (d && Object.keys(d).length) { Object.assign(S, d, { theme: "light", dimMin: 0 }); saveLocal();'),
    ("t = setTimeout(() => { held = true; if (!input()) toggleLand() }, LAND_MS)", "t = setTimeout(() => { held = true; input() }, LAND_MS)"),
    ('const h = stack[0]; h.tab = TABS.findIndex(t => t.k === "claude"); h.key = null; h.sel = 0; stack = [h];', "HV.wantNew = Date.now();"),
    ("else if (p && p.sid && find(p.sid)) { stack = [stack[0]]; openSession(p.sid) }",
     "else if (p && p.sid && find(p.sid)) { stack = [stack[0]]; hvGo(p.sid) }"),
    ('"Esc 누르면 취소"', '"전환 키 = 취소"'),
    # 손가락 (12/18): 휠 가운데 누름 자리 지름 44px 이상
    ('dir = Math.hypot(dx, dy) < r.width / 2 * 0.4 ? "C"', 'dir = Math.hypot(dx, dy) < Math.max(r.width / 2 * 0.4, 22) ? "C"'),
)
DOSEND = (("  if (DEMO) {\n    ok = true; const s = find(p.sid);", "  } else try {\n", "  try {\n"),
          ('    const res = p.draft ? await post("/api/draft"', ': await post("/api/answer", p.body);',
           '    const res = p.stop ? await post("/api/stop", { id: p.sid })\n'
           '              : p.tell ? await post("/api/tell", { sid: p.sid, text: p.text })\n'
           '              : await post("/api/answer", p.body);'))
# 꼴로 고칠 곳 (정규식, 몇 곳) — 계정 이름처럼 이 파일에 적지 않을 글
RX_EDITS = ((r' \+ \(s\.acct === "\w+" \? " · 둘째" : ""\)', "", 1),
            (r'  if \(dup && s\.acct === "\w+" && twins\.some\(x => x\.acct !== "\w+"\)\) tt\.appendChild\(el\("span", "tag acct", "둘째"\)\);\n', "", 1))
HELP_A, HELP_B = '[["위 · 아래", ', '["불빛", "1 · 2 · 3 = 고정 세션 · L1 = 다른 앱 새 소식"]]'
HELP = ('[["위 · 아래", "선택지 고르기 · 지난 대화 올려 보기"], ["가운데", "고른 것 보내기 · 긴 답 펼치기 · 글 입력칸"], '
        '["가운데 길게", "일하는 세션 멈추기"], ["왼 · 오", "세션 칸 넘기기 (맨 앞 = 새 세션)"], '
        '["화면 (위 키)", "화면 끄기 · 켜기"], ["전환 (아래 키)", "세션 칸 ↔ 설정 · 보내기 취소"], '
        '["L1 · 키보드 L", "글 입력칸: 세션 칸 = 그 세션에 · 새 세션 칸 = 새 세션"], '
        '["키보드", "↑ ↓ ← → · Enter · Esc = 화면 · Tab = 전환 · H = 길게"], ["불빛", "1 · 2 · 3 = 앞 세션 칸 셋"]]')

HTML_EDITS = (
    ("(소리 · 화면 켜 두기 · L1 마이크)", "(소리 · 화면 켜 두기)"),
    ("<b>/hermes</b>", "<b>Hermes</b>"),
    ('<a id="toChrome" href="#">크롬으로 열기 (삼성 인터넷은 다크 모드가 색을 바꿈)</a>', ""),
)
BELOW = '<div id="below"><span></span><br><a href="#" id="calopen">크기 맞추기</a></div>'

# 바깥 페이지 (shell 템플릿) 고칠 곳 · 뺄 칸
PAGE_CUT = (('<div class="card setbox fold">', "</details>"),)
PAGE_EDITS = (
    ('<span class="tag">가상 기기 · 시안 2</span>', '<span class="tag">가상 기기</span>'),
    ('<div class="devbox"><iframe id="devf" src="${base}device" title="Hermes 기기 화면" allow="microphone"></iframe></div>',
     '<div class="devbox" id="devbox">@@DEVICE@@</div>'),
    ("<span>누른 채 말하기</span>", "<span>글로 말하기</span>"),
    ('<li><b>전환 (아래 키)</b><span>뮤즈 ↔ 앱 · 안에서는 나오기</span>', '<li><b>전환 (아래 키)</b><span>세션 칸 ↔ 설정 · 보내기 취소</span>'),
    ('<li><b>좌우</b><span>넘기기 · 안에서 왼쪽 = 나오기</span>', '<li><b>좌우</b><span>세션 칸 넘기기 (맨 앞 = 새 세션)</span>'),
    ('<li><b>위아래 · 가운데</b><span>고르기 · 보내기</span>', '<li><b>위아래 · 가운데</b><span>허락 · 선택지 고르기 · 보내기</span>'),
    ('<li><b>가운데 길게</b><span>바로가기</span>', '<li><b>가운데 길게</b><span>일하는 세션 멈추기</span>'),
    ('<li><b>L1 누른 채</b><span>말하기 (위의 큰 단추와 같음)</span>', '<li><b>L1</b><span>글로 말하기 (위의 큰 단추와 같음)</span>'),
    ('<h2 id="ph">뮤즈</h2>', '<h2 id="ph">새 세션</h2>'),
    ('placeholder="뮤즈에게 할 말" maxlength="1000"', 'placeholder="새 세션에 맡길 일" maxlength="2000"'),
)
PAGE_VARS = ("ink", "sub", "faint", "line", "bg", "card", "blue", "soft")
PAGE_DEAD = ("setbox", "aibox", "sethd", "sgrid", "scard", "sn", "ss", "sh", "nm", "teamsw", "aisub", "ailist", "aimk",
             "pc", "ai-claude2", "ai-pc")
PAGE_DEAD_TAGS = ("iframe", "details", "summary")
PAGE_ANIMS = ("tk",)

# 기기 CSS 뒤에 붙일 것: 한 문서 (바깥 페이지 안 기기) · 글 고르기 · 새 세션 표시 · 허락 점 · 401 안내
EXTRA_CSS = """
html, body { height: auto; overflow: visible; background: var(--p2-bg); touch-action: manipulation }
body { font-family: Pretendard, -apple-system, "Apple SD Gothic Neo", "Noto Sans KR", "Malgun Gothic", sans-serif; color: var(--p2-ink); -webkit-font-smoothing: antialiased; letter-spacing: -.1px }
.p2-devbox { position: relative; width: 100%; height: 560px; letter-spacing: normal; -webkit-font-smoothing: auto; color: #ddd; font-family: -apple-system, "Pretendard", "Noto Sans KR", "Malgun Gothic", sans-serif; -webkit-tap-highlight-color: transparent }
.p2-devbox, .p2-talk { -webkit-user-select: none; user-select: none; -webkit-touch-callout: none; touch-action: manipulation }
.p2-chat, .p2-chat *, .p2-send textarea { -webkit-user-select: text; user-select: text }
#pad::after { content: ""; position: absolute; inset: -14px; border-radius: 50% }
.l1hit::after { content: ""; position: absolute; left: -14px; top: -14px; right: 0; bottom: 0 }
@media (max-width: 900px), (pointer: coarse) {
  form.p2-send button { width: 44px; height: 44px }
  .p2-seg button { padding-top: 13px; padding-bottom: 13px }
  .p2-opts button { min-height: 44px }
}
.p2-seg .p2-new { display: inline-flex; align-items: center; justify-content: center; background: var(--p2-blue); color: #fff; font-size: 15px; font-weight: 800; line-height: 1 }
.p2-seg b.p2-lg { display: inline-flex; align-items: center; justify-content: center; background: #636366; color: #fff; font-size: 11px }
.p2-opts button:disabled { opacity: .4 }
#scr .hvdots i.q { background: #ff9f0a }
#locked { position: fixed; left: 0; right: 0; top: 45%; z-index: 9; margin: 0; padding: 0 16px; text-align: center; font-size: 17px; color: var(--p2-ink) }
#locked[hidden] { display: none }
body.locked > :not(#locked) { display: none !important }
"""
# 위 전부 = 이 정본용 설정 (시험은 작은 가짜 정본에 맞춘 설정을 넘김)
SPEC = {"drop": DROP, "drop_stmt": DROP_STMT, "between": ((HELP_A, HELP_B, HELP),) + DOSEND, "edits": JS_EDITS, "rx": RX_EDITS,
        "tail_keep": TAIL_KEEP, "tail_keep_stmt": TAIL_KEEP_STMT, "tail_drop": TAIL_DROP, "tail_drop_stmt": TAIL_DROP_STMT,
        "tail_edits": TAIL_EDITS, "tail_css": TAIL_CSS, "aik_css": AIK_CSS,
        "head": STUBS + BRAIN_HEAD, "tail": BRAIN_TAIL, "html_edits": HTML_EDITS, "below": BELOW,
        "page_cut": PAGE_CUT, "page_edits": PAGE_EDITS, "page_vars": PAGE_VARS, "page_dead": PAGE_DEAD,
        "page_dead_tags": PAGE_DEAD_TAGS, "page_anims": PAGE_ANIMS, "css": EXTRA_CSS, "logos": LOGOS,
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
    if re.search(r"<script[^>]*\bsrc=", html, re.I) and not re.search(r'<script src="/web/device\.js"', html):
        bad.append("device.html: 다른 스크립트 파일")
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
    for name in ("device.html", "device.js", "device.css"):
        if MADE not in files.get(name, ""):
            bad.append(name + ": 맨 위 안내 줄 없음")
    return bad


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
    for u in us:
        names = u["names"]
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
    pm = re.findall(r"<style>(.*?)</style>", page_text, re.S)
    pv = re.search(r'<meta name="viewport" content="([^"]*)">', page_text)
    tm = re.findall(r"\$\('#app'\)\.innerHTML = `(.*?)`;\n", page_text, re.S)
    if len(pm) != 1 or not pv or len(tm) != 1:
        raise BuildError("바깥 페이지 꼴이 달라요 (style 1 · viewport · shell 템플릿 1)")
    return m.group(1), scripts, b.group(1), pm[0], pv.group(1), tm[0]


def build(dev_text, page_text, logo_bytes, scrub, spec=None):
    """기기 html 글 · 바깥 페이지 글 · {로고 이름: png 바이트} · 실명 목록 → ({파일: 글}, 실명 바꾼 수)"""
    sp = spec or SPEC
    dcss, scripts, dbody, pcss, vp, tmpl = _parts(dev_text, page_text)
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
    css = page_css(pcss, sp) + strip_css(dcss) + tcss + sp["css"].lstrip("\n")
    device = re.sub(r"<!--.*?-->", "", dbody, flags=re.S).strip("\n")
    for e in sp["html_edits"]:
        device = edit(device, *e, where="device.html")
    if sp["below"]:
        if len(re.findall(r'<div id="below">.*?</div>', device)) != 1:
            raise BuildError("device.html: #below 가 한 곳이 아님")
        device = re.sub(r'<div id="below">.*?</div>', sp["below"], device)
    page = page_markup(tmpl, sp)
    if page.count("@@DEVICE@@") != 1:
        raise BuildError("바깥 페이지: 기기 자리가 한 곳이 아님")
    markup = page.replace("@@DEVICE@@", "\n" + device + "\n")
    html = ("<!doctype html>\n<!-- %s · 시안 sha256 %s -->\n<html lang=\"ko\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"%s\">\n<meta name=\"referrer\" content=\"no-referrer\">\n"
            "<meta name=\"color-scheme\" content=\"light\">\n<title>Hermes 가상 기기</title>\n<link rel=\"icon\" href=\"data:,\">\n"
            "<link rel=\"stylesheet\" href=\"/web/device.css\">\n<script src=\"/web/device.js\" defer></script>\n"
            "</head>\n<body>\n<p id=\"locked\" hidden>%s</p>\n%s\n</body>\n</html>\n") % (MADE, sha, vp, LOCKED, markup)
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
