"""가상 기기 화면 만들기: 디자인 정본 (한 장 HTML) → hermes/web/device.html · device.js · device.css

  HERMES_SCRUB=<지울 실명 목록 파일> python tools/build_device.py <정본 html> [--out 폴더]

실명 목록 = 줄마다 「찾을=바꿀」 (= 없으면 지우기, # 줄은 건너뜀). 내용은 메모리에서만 씀 — 출력 · 로그에 안 냄.
다시 돌리면 같은 결과. 하는 일:
  1. <style> · 둘째 <script> 를 바깥 파일로 (CSP default-src 'self' = 안쪽 스크립트 · 스타일 · on* 속성 못 씀), 주석 지움
  2. 뇌에 없는 기능 (음성 · 회의 녹음 · 카메라 · 갤러리 · 게임 · 음악 · 받은 일 · 보낼 준비 · 사용량 · 폰 알림 · 연결 · 보기용 예시)
     = 맨 위 수준 선언째 빼고 빈 껍데기 (STUBS) 로. 남은 코드가 부르는 이름은 다 껍데기에 있어야 함 (빌드가 셈)
  3. 말하기 = 화면 안 글 입력칸 (L1 · 키보드 L · 「새 세션」 줄) → 연 세션이면 /api/tell, 아니면 /api/new
  4. 같은 곳 /api/ 요청 = 머리말 X-Hermes-Web: 1 (fetch 감싸기 하나) · 뇌에 없는 /api 는 안 보냄 · 401 = 안내 한 줄
  5. 검사 (check): 안쪽 스크립트 · 스타일 · on* · style= · javascript: · 바깥 주소 · eval · 뇌에 없는 /api ·
     release.py 개인 정보 꼴 · 내부 낱말 · 실명 → 하나라도 있으면 실패
"""
import argparse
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


# ── 무엇을 빼고 무엇을 넣나 ──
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
  { key: "theme", label: "화면 색", opts: [["light", "라이트"], ["dark", "다크"]], def: "light" },
  { key: "repeatMs", label: "길게 누름 반복", opts: [[80, "빠르게"], [130, "보통"], [200, "느리게"]], def: 130 },
  { key: "alerts", label: "알림 소리", opts: [["all", "전부"], ["important", "질문 · 멈춤만"], ["off", "끔"]], def: "all" },
  { key: "sound", label: "소리", opts: [[true, "켬"], [false, "끔"]], def: true },
  { key: "haptic", label: "진동", opts: [[0, "끔"], [1, "약하게"], [2, "보통"], [3, "세게"]], def: 2 },
  { key: "hapWheel", label: "방향 누름 톡", opts: [[true, "켬"], [false, "끔"]], def: true },
  { key: "dimMin", label: "화면 어둡게", opts: [[10, "10분 뒤"], [30, "30분 뒤"], [0, "안 함"]], def: 10 },
  { key: "_help", label: "조작 안내", action: () => { stack.push({ v: "help" }); draw() } },
  { key: "_calib", label: "실제 크기 맞추기", action: () => openCal() },
];
const TABS = [
  { k: "claude", t: "CL", n: "클로드", cls: "a-cl", led: "#ff8c42" },
  { k: "set", t: "ST", n: "설정", cls: "a-st", led: "#d1d1d6" },
];
const MUSE = { here: () => false, view() {}, talk: () => false, roll: () => false, click: () => false, led: () => null };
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
const SKIN = {}, DRAFT_APP = {}, ACCT_T = {}, USAGE_OLD = 600, CAM_MODES = [["photo", ""]], ZOOMS = [1];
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

# 글 입력칸 (L1 · 키보드 L · 「새 세션」 줄) — 화면 위 따로 층 (draw 가 #scr 를 다시 그려도 안 지워짐)
TEXT_INPUT = r'''
const TXT = { open: false, sid: null };
function txtOpen(sid) {
  input(); const s = sid ? find(sid) : null; TXT.open = true; TXT.sid = s ? s.id : null;
  $("txtTo").textContent = s ? "「" + s.title + "」 에 보내기" : "새 세션 할 일";
  $("txtIn").value = ""; $("txtLayer").hidden = false; setTimeout(() => $("txtIn").focus(), 0);
}
function txtClose() { TXT.open = false; $("txtLayer").hidden = true; $("txtIn").blur() }
function txtSend() {
  const text = $("txtIn").value.trim(), sid = TXT.sid; if (!text) { edge(); return }
  txtClose();
  if (!sid) { newSession(text); return }
  const s = find(sid);
  if (!s) { edge(); toast("세션이 목록에서 빠짐"); return }
  if (s.req && s.req.kind === "perm") { edge(); toast("허락 요청에 먼저 답해 줘"); return }
  queueSend({ tell: true, sid, text, stay: true, msg: "보냄 · " + text });
}
function l1Down() {
  if (game) return;
  $("kL1").dataset.down = "1"; leds();
  if (TXT.open) { txtClose(); return }
  const c = cur(); txtOpen(c.v === "read" ? c.id : null);
}
function l1Up() { delete $("kL1").dataset.down; leds() }
'''

# 맨 끝: 감싸기 · 입력칸 키 · 시작
ADAPTER = r'''
const click0 = click, esc0 = esc, layout0 = layout;
click = function () { if (TXT.open) { txtSend(); return } click0() };
esc = function () { if (TXT.open) { txtClose(); return } esc0() };
layout = function () { layout0(); const s = $("scr"), t = $("txtLayer"); t.style.width = s.style.width; t.style.height = s.style.height; t.style.transform = s.style.transform };
$("txtIn").addEventListener("keydown", e => {
  e.stopPropagation(); if (e.isComposing || e.keyCode === 229) return;
  if (e.key === "Enter") { e.preventDefault(); txtSend() } else if (e.key === "Escape") { e.preventDefault(); txtClose() }
});
$("txtIn").addEventListener("keyup", e => e.stopPropagation());
$("txtGo").addEventListener("click", () => txtSend());
addEventListener("resize", () => { layout(); draw() });
layout(); draw(); loadSettings();
poll(); setInterval(poll, 3000); setInterval(leds, 2000);
'''

# 남은 코드 고칠 곳 (정확히 그 수만큼 있어야 함)
JS_EDITS = (
    ('"불빛 1 · 2 · 3 = 고정 세션 · L1 빛 = 새 소식 · 뮤즈 (듣기 파랑 · 생각 보라)"',
     '"L1 · 키보드 L = 글로 말하기 · 방향키 · Enter · Esc"'),
    ('    out.push({ t: "PC에서 답하기", act: "pc", cls: "sub" });\n', ""),
    ('out.push({ t: "거부", act: "deny", cls: "deny" }, { t: "PC에서 답하기", act: "pc", cls: "sub" });',
     'out.push({ t: "거부", act: "deny", cls: "deny" });'),
    ('"말로 할 일 → 회사컴에 새 세션 (리모트 켜짐)"', '"할 일을 적으면 PC 에 새 세션"'),
    ('"새 세션 여는 중 · 리모트 켜짐"', '"새 세션 여는 중"'),
    ("keepAwake(); if (!K && !guessK()) openCal();", "keepAwake();"),
    ("else if (it.newSess) stack.push({ v: \"new\", sel: 0 });", "else if (it.newSess) { txtOpen(null); return }"),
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
HELP = ('[["위 · 아래", "고르기 · 글 내리기 (누르고 있으면 계속)"], ["가운데", "열기 · 보내기"], '
        '["가운데 길게", "세션 고정 · 작업 멈추기"], ["왼 · 오", "클로드 ↔ 설정"], '
        '["Esc", "뒤로 · 보내기 취소 · 길게 = 어디서든 홈"], ["L1 · 키보드 L", "글 입력칸: 연 세션에 말하기 · 아니면 새 세션"], '
        '["바로 (위 키)", "기다리는 것으로 차례대로 · 길게 = 가로 ↔ 세로"], ["키보드", "↑ ↓ ← → · Enter · Esc · H = 길게 · Home"], '
        '["불빛", "1 · 2 · 3 = 고정 세션"]]')

HTML_EDITS = (
    ('<div id="camLayer"></div><div id="scr"></div></div>',
     '<div id="camLayer"></div><div id="scr"></div><div id="txtLayer" hidden><div class="txbar">'
     '<div class="txto" id="txtTo"></div><div class="txrow"><input id="txtIn" type="text" maxlength="2000" '
     'autocomplete="off" enterkeyhint="send" aria-label="보낼 글"><button id="txtGo" type="button">보내기</button></div>'
     '<div class="txhint">Enter 보내기 · Esc 닫기</div></div></div></div>'),
    ("(소리 · 화면 켜 두기 · L1 마이크)", "(소리 · 화면 켜 두기 · L1 = 글로 말하기)"),
    ("<b>/hermes</b>", "<b>Hermes</b>"),
    ('<a id="toChrome" href="#">크롬으로 열기 (삼성 인터넷은 다크 모드가 색을 바꿈)</a>', ""),
)
BELOW = '<div id="below"><span></span><br><a href="#" id="calopen">크기 맞추기</a></div>'

EXTRA_CSS = """
#txtLayer { position: absolute; left: 0; top: 0; width: 360px; height: 640px; transform-origin: 0 0; pointer-events: none; z-index: 2 }
#txtLayer[hidden] { display: none }
#txtLayer .txbar { position: absolute; left: 0; right: 0; bottom: 0; padding: 12px 12px 14px; background: rgba(242, 242, 247, .97); border-top: 1px solid #d1d1d6; pointer-events: auto }
#txtLayer .txto { font-size: 15px; color: #6e6e73; margin: 0 6px 8px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis }
#txtLayer .txrow { display: flex; gap: 8px }
#txtLayer input { flex: 1; min-width: 0; font: inherit; font-size: 20px; padding: 9px 16px; border: 1px solid #c7c7cc; border-radius: 22px; background: #fff; color: #000; outline: none; -webkit-user-select: text; user-select: text }
#txtLayer input:focus { border-color: #0a84ff }
#txtLayer button { font: inherit; font-size: 17px; font-weight: 600; padding: 0 16px; border: 0; border-radius: 22px; background: #0a84ff; color: #fff }
#txtLayer .txhint { font-size: 13px; color: #8e8e93; margin: 8px 6px 0 }
#locked { position: fixed; left: 0; right: 0; top: 45%; z-index: 9; margin: 0; padding: 0 16px; text-align: center; font-size: 17px; color: #ffd60a }
body.locked #dev, body.locked #below, body.locked #start, body.locked #cal { display: none }
#locked[hidden] { display: none }
"""
# 위 전부 = 이 정본용 설정 (시험은 작은 가짜 정본에 맞춘 설정을 넘김)
SPEC = {"drop": DROP, "drop_stmt": DROP_STMT, "between": ((HELP_A, HELP_B, HELP),) + DOSEND, "edits": JS_EDITS, "rx": RX_EDITS,
        "head": STUBS + TEXT_INPUT, "tail": ADAPTER, "html_edits": HTML_EDITS, "below": BELOW, "css": EXTRA_CSS}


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


def build_js(src_js, spec=None, need_only=False):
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
    extra = SHIM + sp["head"]
    gone = {n for u in dropped for n in u["names"]}
    want = (refs(body) | refs(sp["tail"])) & gone
    have = {n for u in units(strip_js(extra)) for n in u["names"]}
    kept_names = {n for u in kept for n in u["names"]}
    if need_only:
        return sorted(want - have)
    if want - have:
        raise BuildError("뺀 이름을 남은 코드가 부름 (껍데기 필요): " + " ".join(sorted(want - have)))
    if have & kept_names:
        raise BuildError("껍데기 이름이 남은 코드와 겹침: " + " ".join(sorted(have & kept_names)))
    return '"use strict";\n' + strip_js(extra) + body + strip_js(sp["tail"])


def build(src_text, scrub, spec=None):
    sp = spec or SPEC
    m = re.search(r"<style>(.*?)</style>", src_text, re.S)
    scripts = re.findall(r"<script>(.*?)</script>", src_text, re.S)
    b = re.search(r"<body>(.*?)<script>", src_text, re.S)
    vp = re.search(r'<meta name="viewport" content="([^"]*)">', src_text)
    if not (m and b and vp) or len(scripts) != 2:
        raise BuildError("정본 꼴이 달라요 (style 1 · script 2 · body · viewport)")
    sha = hashlib.sha256(src_text.encode("utf-8")).hexdigest()[:12]
    js = build_js(scripts[1], sp)
    css = strip_css(m.group(1)) + sp["css"].lstrip("\n")
    markup = b.group(1).strip("\n")
    markup = re.sub(r"<!--.*?-->", "", markup, flags=re.S)
    for e in sp["html_edits"]:
        markup = edit(markup, *e, where="device.html")
    if sp["below"]:
        if len(re.findall(r'<div id="below">.*?</div>', markup)) != 1:
            raise BuildError("device.html: #below 가 한 곳이 아님")
        markup = re.sub(r'<div id="below">.*?</div>', sp["below"], markup)
    html = ("<!doctype html>\n<!-- %s · 정본 sha256 %s -->\n<html lang=\"ko\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"%s\">\n<meta name=\"referrer\" content=\"no-referrer\">\n"
            "<meta name=\"color-scheme\" content=\"dark\">\n<title>Hermes 가상 기기</title>\n<link rel=\"icon\" href=\"data:,\">\n"
            "<link rel=\"stylesheet\" href=\"/web/device.css\">\n<script src=\"/web/device.js\" defer></script>\n"
            "</head>\n<body>\n<p id=\"locked\" hidden>%s</p>\n%s\n</body>\n</html>\n") % (MADE, sha, vp.group(1), LOCKED, markup)
    files = {"device.html": html,
             "device.js": "// %s · 정본 sha256 %s\n%s" % (MADE, sha, js),
             "device.css": "/* %s · 정본 sha256 %s */\n%s" % (MADE, sha, css)}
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


def main(argv=None):
    ap = argparse.ArgumentParser(description="가상 기기 화면 만들기")
    ap.add_argument("src", help="디자인 정본 html")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--need", action="store_true", help="껍데기가 더 필요한 이름만 보기")
    a = ap.parse_args(argv)
    try:
        src = Path(a.src).read_text(encoding="utf-8")
        if a.need:
            print(" ".join(build_js(re.findall(r"<script>(.*?)</script>", src, re.S)[1], need_only=True)))
            return 0
        files, hits = build(src, scrub_pairs(os.environ.get("HERMES_SCRUB")))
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
