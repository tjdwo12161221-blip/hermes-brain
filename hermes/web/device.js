// tools/build_device.py 로 만든 파일, 손으로 고치지 말 것 · 정본 sha256 9369f1d5ae7e
"use strict";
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
const BODY = { w: 70.22, h: 78.18 };
const WIN = { x: 4.50, y: 3.80, w: 38.22, h: 66.78 };
const VIS_IN = 0.25, ACT_IN = 0.50;
const COL = { x: 46.52, w: 19.20 };
const WELL = { y: 3.80, h: 38.25 };
const IND_Y = 47.23, IND_DX = [-8.384, -4.192, 0, 4.192, 8.384], IND_D = 1.232;
const PAD = { cx: 56.12, cy: 61.33, d: 18.0, hole: 18.5, c: 5.2 };
const L1 = { w: 12.25, h: 9.43 };
const CAP = 18.0, CAP_IN = 0.6, PITCH = 19.05;
const CONTENT_X0 = 4.50, CONTENT_W = 61.22;
const NOTIFY_T = { dev: "기기 진동" }, NOTIFY_RO = { dev: "기기 진동으로" }, NOTIFY_OPTS = ["", "dev"];
const NOTIFY = (() => { try { return JSON.parse(localStorage.getItem(DEMO ? "hermesNotifyDemo" : "hermesNotify") || "{}") || {} } catch (e) { return {} } })();
function notifySave() { try { localStorage.setItem(DEMO ? "hermesNotifyDemo" : "hermesNotify", JSON.stringify(NOTIFY)) } catch (e) {} }
const BELL_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15z"/><path d="M10 20.5a2.2 2.2 0 0 0 4 0"/></svg>';
const LITE = !/[?&]lite=0/.test(location.search); if (LITE) document.documentElement.classList.add("lite");
const S = {};
SETTINGS.forEach(d => { if (!d.action) S[d.key] = d.def });
try { const saved = localStorage.getItem("hermesSettings"); if (saved) Object.assign(S, JSON.parse(saved)); else if (localStorage.getItem("hidePersonal") === "1") S.hidePersonal = true } catch (e) {}
function saveLocal() { try { localStorage.setItem("hermesSettings", JSON.stringify(S)) } catch (e) {} }
async function loadSettings() {
  if (DEMO) return;
  try { const r = await fetch("/api/settings", { cache: "no-store" }); if (r.ok) { const d = await r.json(); if (d && Object.keys(d).length) { Object.assign(S, d); saveLocal(); layout(); draw() } } } catch (e) {}
}
function setSetting(k, v) {
  S[k] = v; saveLocal(); layout(); draw();
  if (!DEMO) fetch("/api/settings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ [k]: v }) }).catch(() => {});
}
function valText(d) { const o = d.opts.find(o => o[0] === S[d.key]); return o ? o[1] : String(S[d.key]) }
let K = null;
try { K = parseFloat(localStorage.getItem("pxPerMm")) || null } catch (e) {}
function guessK() {
  const w = screen.width, h = screen.height, r = devicePixelRatio, s = Math.min(w, h), l = Math.max(w, h);
  if (/iPhone/.test(navigator.userAgent)) {
    if (s === 375 && l >= 600 && r === 3) return 458 / 25.4 / 3;
    if (s === 414 && l >= 700 && r === 2) return 326 / 25.4 / 2;
  }
  return null;
}
const $ = id => document.getElementById(id);
function place(el, x, y, w, h) { Object.assign(el.style, { left: `calc(var(--k) * ${x}px)`, top: `calc(var(--k) * ${y}px)`, width: `calc(var(--k) * ${w}px)`, height: `calc(var(--k) * ${h}px)` }) }
function kNow() { return K || guessK() || 6.01 }
function skinCanvas(w, h, draw) {
  const r = Math.min(devicePixelRatio || 1, 3), c = document.createElement("canvas");
  c.width = Math.max(1, Math.round(w * r)); c.height = Math.max(1, Math.round(h * r));
  const g = c.getContext("2d"); g.scale(c.width / w, c.height / h); draw(g, w, h); return "url(" + c.toDataURL("image/png") + ")";
}
function rrect(g, x, y, w, h, rad) { g.beginPath(); g.moveTo(x + rad, y); g.arcTo(x + w, y, x + w, y + h, rad); g.arcTo(x + w, y + h, x, y + h, rad); g.arcTo(x, y + h, x, y, rad); g.arcTo(x, y, x + w, y, rad); g.closePath() }
function cssLinear(g, w, h, deg, stops) {
  const a = deg * Math.PI / 180, dx = Math.sin(a), dy = -Math.cos(a), len = Math.abs(w * dx) + Math.abs(h * dy);
  const gr = g.createLinearGradient(w / 2 - dx * len / 2, h / 2 - dy * len / 2, w / 2 + dx * len / 2, h / 2 + dy * len / 2);
  stops.forEach((c, i) => gr.addColorStop(i / (stops.length - 1), c)); return gr;
}
let skinKey = "";
function skin(k) {
  const rot = land && !game, key = k + ":" + devicePixelRatio + ":" + rot; if (key === skinKey) return; skinKey = key;
  try {
    const dev = $("dev"), W = BODY.w * k, H = BODY.h * k;
    dev.style.backgroundImage = skinCanvas(W, H, (g, w, h) => {
      g.fillStyle = cssLinear(g, w, h, 160, ["#e9e9e6", "#c9c9c4"]); g.fillRect(0, 0, w, h);
      g.strokeStyle = "#9f9f99"; g.lineWidth = 1; rrect(g, 0.5, 0.5, w - 1, h - 1, Math.max(0, 3.5 * k - 0.5)); g.stroke();
    }); dev.classList.add("skin");
    const pd = $("pad"), D = PAD.d * k, ri = (PAD.c / 2 + 0.45) * k;
    pd.style.backgroundImage = skinCanvas(D, D, (g, w, h) => {
      const cx = w / 2, cy = h / 2, R = w / 2;
      g.save(); g.beginPath(); g.arc(cx, cy, R, 0, 7); g.clip();
      const gr = g.createRadialGradient(cx, cy, ri, cx, cy, R);
      [[0, "#7d7e80"], [0.12, "#bfc0c2"], [0.5, "#f1f1f0"], [0.86, "#c3c4c6"], [1, "#8c8d8f"]].forEach(([o, c]) => gr.addColorStop(o, c));
      g.fillStyle = gr; g.fillRect(0, 0, w, h);
      g.fillStyle = cssLinear(g, w, h, 160, ["rgba(255,255,255,.28)", "rgba(0,0,0,.18)"]); g.fillRect(0, 0, w, h);
      g.fillStyle = "#2c2c2e"; g.beginPath(); g.arc(cx, cy, ri, 0, 7); g.fill();
      g.restore(); g.strokeStyle = "rgba(0,0,0,.35)"; g.lineWidth = 1; g.beginPath(); g.arc(cx, cy, R - 0.5, 0, 7); g.stroke();
    }); pd.classList.add("skin");
    const pc = $("padc"), C = PAD.c * k;
    pc.style.backgroundImage = skinCanvas(C, C, (g, w, h) => {
      const gr = g.createRadialGradient(w * 0.4, h * 0.35, 0, w / 2, h / 2, w / 2); gr.addColorStop(0, "#f7f7f6"); gr.addColorStop(1, "#a9aaac");
      g.fillStyle = gr; g.beginPath(); g.arc(w / 2, h / 2, w / 2, 0, 7); g.fill();
    }); pc.classList.add("skin");
    [["kEsc", "바로"], ["kVoice", "Esc"]].forEach(([id, label]) => {
      const el = $(id), S2 = CAP * k;
      el.style.backgroundImage = skinCanvas(S2, S2, (g, w, h) => {
        g.save(); rrect(g, 0, 0, w, h, 1.6 * k); g.clip();
        g.fillStyle = cssLinear(g, w, h, 180, ["#f2f2ef", "#c4c4bf"]); g.fillRect(0, 0, w, h);
        g.strokeStyle = "#a9a9a4"; g.lineWidth = 2; rrect(g, 0, 0, w, h, 1.6 * k); g.stroke(); g.restore();
        const fx = w * 0.14, fy = h * 0.10, fw = w * 0.72, fh = h * 0.70;
        g.save(); g.translate(fx, fy); g.fillStyle = cssLinear(g, fw, fh, 180, ["#e2e2de", "#f4f4f1"]); rrect(g, 0, 0, fw, fh, 1.4 * k); g.fill(); g.restore();
        g.fillStyle = "#55554f"; g.font = `600 ${2.3 * k}px -apple-system, "Pretendard", "Malgun Gothic", sans-serif`; g.textAlign = "center"; g.textBaseline = "middle";
        if (rot) { g.translate(w / 2, h / 2); g.rotate(-Math.PI / 2); g.fillText(label, 0, 0) } else g.fillText(label, w / 2, h / 2);
      }); el.classList.add("skin");
    });
  } catch (e) { skinKey = "" }
}
function layout() {
  const k = game || land ? kNow() : Math.min(kNow(), (innerWidth - 8) / BODY.w); document.documentElement.style.setProperty("--k", k);
  const sab = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--sab")) || 0, belowH = $("below").offsetHeight || 48;
  const dev = $("dev");
  let left, top, belowTop;
  if (game || land) {
    const vw = BODY.h * k, vh = BODY.w * k; devScale = Math.min(1, (innerWidth - 16) / vw);
    const cy = Math.max(52 + vh * devScale / 2, innerHeight - vh * devScale / 2 - 10 - belowH - Math.max(sab, 12));
    left = innerWidth / 2 - BODY.w * k / 2; top = cy - BODY.h * k / 2; belowTop = cy + vh * devScale / 2 + 10;
  } else {
    left = (innerWidth - CONTENT_W * k) / 2 - CONTENT_X0 * k; top = Math.max(52, Math.round(innerHeight - BODY.h * k - 10 - belowH - Math.max(sab, 12))); belowTop = top + BODY.h * k + 10;
  }
  Object.assign(dev.style, { left: left + "px", top: top + "px", width: BODY.w * k + "px", height: BODY.h * k + "px" }); devXf();
  place($("win"), WIN.x, WIN.y, WIN.w, WIN.h);
  const vi = VIS_IN + ACT_IN; place($("scrwrap"), vi, vi, WIN.w - 2 * vi, WIN.h - 2 * vi);
  const z = game ? 1 : S.zoom || 1, scr = $("scr");
  const sc = (WIN.w - 2 * vi) * k / 360 * z, L = land && !game;
  scr.style.width = ((L ? 640 : 360) / z) + "px"; scr.style.height = ((L ? 360 : 640) / z) + "px";
  scr.style.transform = L ? `translateY(${640 / z * sc}px) rotate(-90deg) scale(${sc})` : `scale(${sc})`;
  scr.classList.toggle("land", L); document.body.classList.toggle("land", L);
  const cl = $("camLayer"); cl.style.width = scr.style.width; cl.style.height = scr.style.height; cl.style.transform = scr.style.transform;
  place($("padwell"), PAD.cx - PAD.hole / 2, PAD.cy - PAD.hole / 2, PAD.hole, PAD.hole);
  place($("pad"), PAD.cx - PAD.d / 2, PAD.cy - PAD.d / 2, PAD.d, PAD.d); place($("padc"), (PAD.d - PAD.c) / 2, (PAD.d - PAD.c) / 2, PAD.c, PAD.c);
  const holes = $("holes"); holes.textContent = "";
  IND_DX.forEach((dx, i) => { const h = document.createElement("div"); h.className = "abs hole" + (i >= 1 && i <= 3 ? " led" : ""); h.id = "h" + i; place(h, COL.x + COL.w / 2 + dx - IND_D / 2, IND_Y - IND_D / 2, IND_D, IND_D); holes.appendChild(h) });
  place($("well"), COL.x, WELL.y, COL.w, WELL.h);
  place($("kEsc"), COL.x + CAP_IN, WELL.y + CAP_IN, CAP, CAP); place($("kVoice"), COL.x + CAP_IN, WELL.y + CAP_IN + PITCH, CAP, CAP);
  place($("kL1"), -1.3, -1.3, L1.w, L1.h);
  place($("l1a"), -7, -7, L1.w + 7, 7.6); place($("l1b"), -7, -7, 7.6, L1.h + 7);
  $("below").style.top = belowTop + "px";
  $("below").firstChild.textContent = game ? "게임 모드 · 가운데 3 초 = 메뉴 (나가기 · 저장 · 불러오기)" : land ? "가로 · 바로 길게 = 세로로" : "L1 · 키보드 L = 글로 말하기 · 방향키 · Enter · Esc";
  skin(k);
}
const ST = { question: "질문 대기", stalled: "멈춤", working: "작업 중", done: "다 됨" };
let data = null, prev = null, lastInput = Date.now(), lastChange = Date.now();
let stack = [{ v: "home", sel: 0 }];
let banner = null, bannerT = null, toastT = null, sleeping = false, sleepAt = 0;
const LOCK_DIM_MS = 60000;
const QS = new URLSearchParams(location.search);
const devStat = { battery: DEMO ? +(QS.get("bat") || 76) : null, charging: DEMO && QS.get("chg") === "1", demoLink: QS.get("link") || "wifi" };
let batWarn = 100;
function devLink() { if (DEMO) return devStat.demoLink; return data && Date.now() - lastOk > 10000 ? "off" : "wifi" }
function batSet(level, charging) {
  devStat.battery = level == null ? null : Math.round(level); devStat.charging = !!charging;
  const b = devStat.battery;
  if (b == null || charging || b >= 25) batWarn = 100;
  else for (const th of [10, 20]) if (b <= th && batWarn > th) {
    batWarn = th; hap("long"); const t = "배터리 " + b + "%";
    if (game) game.flash = { t, until: Date.now() + 2000 }; else toast(t);
    break;
  }
  if (!game) draw();
}
const ICON_WIFI = '<path d="M2 6.5a15 15 0 0 1 20 0"/><path d="M5.5 10a10 10 0 0 1 13 0"/><path d="M9 13.4a5 5 0 0 1 6 0"/><circle cx="12" cy="16.4" r="1.3" fill="currentColor" stroke="none"/>';
const ICON = {
  wifi: ICON_WIFI,
  hotspot: '<circle cx="12" cy="9" r="2.1" fill="currentColor" stroke="none"/><path d="M8 4.8a6 6 0 0 0 0 8.4"/><path d="M16 4.8a6 6 0 0 1 0 8.4"/><path d="M4.8 1.8a10.4 10.4 0 0 0 0 14.4"/><path d="M19.2 1.8a10.4 10.4 0 0 1 0 14.4"/>',
  ble: '<path d="M7.5 5.2l9 7.4-4.5 4V1.4l4.5 4-9 7.4" stroke-linejoin="round"/>',
  off: ICON_WIFI + '<path d="M3 1.5l18 15"/>',
};
function batIcon(b, chg) {
  const w = b == null ? 0 : Math.max(1.5, 19 * Math.min(100, b) / 100), col = chg ? "#30d158" : b != null && b <= 10 ? "#ff453a" : b != null && b <= 20 ? "#ff9f0a" : "currentColor";
  return '<svg viewBox="0 0 29 14" width="27" height="13"><rect x="1" y="1" width="23" height="12" rx="3" fill="none" stroke="currentColor" stroke-width="1.6"/><rect x="25.2" y="4.6" width="2.4" height="4.8" rx="1" fill="currentColor"/>'
    + (w ? '<rect x="3" y="3" width="' + w.toFixed(1) + '" height="8" rx="1.4" fill="' + col + '"/>' : "")
    + (chg ? '<path d="M14.2 1.6L9.6 7.6h3.4l-1.4 4.8 5-6.4h-3.5z" fill="#fff" stroke="#000" stroke-width=".6"/>' : "") + "</svg>";
}
function statIcons() {
  const box = el("div", "dst"), L = devLink(), lk = el("span", "lk " + L), b = devStat.battery;
  lk.dataset.link = L; lk.innerHTML = '<svg viewBox="0 0 24 18" width="21" height="16" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round">' + (ICON[L] || ICON.wifi) + "</svg>"; box.appendChild(lk);
  const bt = el("span", "bt" + (devStat.charging ? " chg" : b != null && b <= 10 ? " crit" : b != null && b <= 20 ? " low" : ""));
  bt.innerHTML = batIcon(b, devStat.charging); if (b != null) bt.appendChild(document.createTextNode(b + "%")); box.appendChild(bt);
  return box;
}
let pendingSend = null, lastOk = 0, lastRoll = 0;
const seen = new Set(), alerted = new Map();
const known = new Set(), ACTS = new Map(), acked = new Set();
function trackSess(d) {
  const now = Date.now();
  for (const s of d.sessions || []) {
    if (!known.has(s.id)) { known.add(s.id); if (s.state === "done") seen.add(qkey(s)); if (DEMO && s.acts) ACTS.set(s.id, { since: s.since, list: s.acts.map(t => ({ t, at: now })) }) }
    if (s.state !== "working") continue;
    let a = ACTS.get(s.id);
    if (!a || (s.since != null && a.since != null && s.since < a.since - 5)) { a = { since: s.since, list: [] }; ACTS.set(s.id, a) }
    a.since = s.since;
    const t = s.note, L = a.list;
    if (t && t !== "생각 중" && (!L.length || L[L.length - 1].t !== t)) { L.push({ t, at: now }); if (L.length > 6) L.shift() }
  }
}
function unseen(s) { return (s.state === "question" || s.state === "done") && !seen.has(qkey(s)) }
function stallItems(s) {
  if (s.state !== "stalled" || s.req) return [];
  const out = [];
  if (!/^오류/.test(s.note || "") && !s.stopping) out.push({ t: "멈추기", ds: "다음 단계로 넘어갈 때 멈춰요", act: "stop" });
  out.push({ t: acked.has(qkey(s)) ? "알림 꺼 둠" : "알림 끄기", ds: "반짝이는 멈춤 불빛을 꺼요", act: "ack", cls: "sub" });
  return out;
}
function fileItems(s) { return FEAT ? (s.files || []).map((f, i) => ({ t: f.name, file: f, fi: i, act: "file" })) : [] }
function notifyItems(s) { return FEAT && (s.state === "working" || s.state === "stalled" || s.state === "question") ? [{ t: "끝나면 알림 · " + (NOTIFY[s.id] ? NOTIFY_T[NOTIFY[s.id]] : "꺼짐"), act: "notify", cls: "sub" }] : [] }
function readItems(s, c) { return fileItems(s).concat(s.req ? pickItems(s, c) : stallItems(s), notifyItems(s)) }
const cur = () => stack[stack.length - 1];
const UNDO_MS = 3000;
function durText(s) { return s < 60 ? s + "초" : s < 3600 ? Math.floor(s / 60) + "분" : Math.floor(s / 3600) + "시간" }
function qkey(s) { return s.id + ":" + (s.req ? s.req.id : s.note) }
function queue() { return all().filter(s => s.req && (s.req.kind === "ask" || s.req.kind === "perm" || s.state === "question")) }
function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e }
function ageText(s) { return s < 60 ? "방금" : s < 3600 ? Math.floor(s / 60) + "분" : s < 86400 ? Math.floor(s / 3600) + "시간" : Math.floor(s / 86400) + "일" }
function all() { return data ? data.sessions.filter(s => !(S.hidePersonal && s.personal)) : [] }
function fresh(s) { return s.state === "done" && s.req && s.req.kind === "next" && s.age < 2 * 3600 }
function active() { return all().filter(s => s.state !== "done" || fresh(s)) }
function doneList() { return all().filter(s => s.state === "done" && !fresh(s)) }
function recs() { return data && data.recs ? data.recs.map(c => ({ rec: true, id: "rec:" + c.id, card: c })) : [] }
function recsHome() { return recs().filter(r => !r.card.inbox || r.card.new || r.card.status === "working" || r.card.status === "queued") }
function inboxAll() { return recs().filter(r => r.card.inbox) }
const PAST_MAX = 20;
function pastList(kind) { return inboxAll().filter(r => r.card.kind === kind && !r.card.new && r.card.status !== "working" && r.card.status !== "queued").slice(0, PAST_MAX) }
function findRec(cid) { const c = data && data.recs && data.recs.find(x => x.id === cid); return c || (recDetail[cid] && recDetail[cid].card) || null }
const SETC = { v: "settings", sel: 0 };
function curS() { const c = cur(); return c.v === "home" && tabNow().k === "set" ? SETC : c }
function iconSvg(inner, bg) { return '<svg viewBox="0 0 40 40"><rect width="40" height="40" rx="10" fill="' + bg + '"/>' + inner + "</svg>" }
function sparkSvg() {
  const L = [12.6, 9.4, 13.4, 10.4, 12.2, 9, 13, 10.6, 12.4, 9.6, 11.6, 10.2]; let g = '<g stroke="#fff" stroke-width="3.3" stroke-linecap="round">';
  L.forEach((l, i) => { const a = i * Math.PI / 6 + 0.13; g += '<line x1="20" y1="20" x2="' + (20 + l * Math.sin(a)).toFixed(2) + '" y2="' + (20 - l * Math.cos(a)).toFixed(2) + '"/>' });
  return g + "</g>";
}
function starPts(r1, r2) { const p = []; for (let i = 0; i < 10; i++) { const a = i * Math.PI / 5, r = i % 2 ? r2 : r1; p.push((20 + r * Math.sin(a)).toFixed(2) + "," + (20.8 - r * Math.cos(a)).toFixed(2)) } return p.join(" ") }
const APPICON = {
  muse: iconSvg('<rect x="11.5" y="7" width="17" height="26" rx="8.5" fill="#e6d9c2"/><rect x="13.6" y="12.6" width="12.8" height="9.4" rx="3.2" fill="#f6eedf"/><circle cx="17.4" cy="17.4" r="1.5" fill="#1b1b1b"/><circle cx="22.6" cy="17.4" r="1.5" fill="#1b1b1b"/><circle cx="15.3" cy="20.2" r="1.1" fill="#f0a3a3"/><circle cx="24.7" cy="20.2" r="1.1" fill="#f0a3a3"/>', "#24201b"),
  claude: iconSvg(sparkSvg(), "#d97757"),
  "톡": iconSvg('<ellipse cx="20" cy="18.6" rx="13.4" ry="10.8" fill="#3c1e1e"/><path d="M12.4 25.4 10.2 31.8 18.4 27.4z" fill="#3c1e1e"/>'
    + '<text x="20" y="21.5" text-anchor="middle" font-family="Arial, Helvetica, sans-serif" font-size="7.6" font-weight="900" fill="#fee500">TALK</text>', "#fee500"),
  "텔레": iconSvg('<defs><linearGradient id="tgG" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3cb4ec"/><stop offset="1" stop-color="#1d93d2"/></linearGradient></defs>'
    + '<path transform="translate(-1.9 -3.4) scale(.1667)" fill="#fff" d="M66.96 134.87s68.46-28.1 92.2-37.99c9.1-3.96 39.97-16.62 39.97-16.62s14.24-5.54 13.06 7.92c-.4 5.54-3.56 24.93-6.73 45.91-4.75 29.68-9.89 62.13-9.89 62.13s-.79 9.1-7.52 10.69c-6.73 1.58-17.81-5.54-19.79-7.12-1.58-1.19-29.68-19-39.97-27.7-2.77-2.38-5.94-7.13.4-12.67 14.24-13.06 31.26-29.28 41.55-39.57 4.75-4.75 9.5-15.83-10.29-2.38-28.1 19.39-55.8 37.6-55.8 37.6s-6.33 3.96-18.2.4c-11.88-3.56-25.73-8.31-25.73-8.31s-9.5-5.94 6.73-12.27z"/>', "url(#tgG)"),
  "메일": iconSvg('<rect x="8.5" y="12" width="23" height="16" rx="2.6" fill="none" stroke="#fff" stroke-width="2.4"/><path d="M9.8 13.6 20 21.4 30.2 13.6" fill="none" stroke="#fff" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"/>', "#9a76f0"),
  rec: iconSvg('<rect x="16.2" y="8.4" width="7.6" height="14" rx="3.8" fill="#fff"/><path d="M12.6 19.4a7.4 7.4 0 0 0 14.8 0" fill="none" stroke="#fff" stroke-width="2.4" stroke-linecap="round"/><path d="M20 27v4.4M15.6 31.6h8.8" stroke="#fff" stroke-width="2.4" stroke-linecap="round"/>', "#ff5a5f"),
  game: iconSvg('<polygon points="' + starPts(13, 5.6) + '" fill="#fff" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/>', "#5fb83a"),
  set: iconSvg('<circle cx="20" cy="20" r="10.6" fill="none" stroke="#fff" stroke-width="4.4" stroke-dasharray="4.16 4.17"/><circle cx="20" cy="20" r="8" fill="none" stroke="#fff" stroke-width="3.6"/>', "#8e8e93"),
};
function tabNow() { return TABS[stack[0].tab || 0] }
function tabItems(t) {
  if (t.k === "claude") {
    const P = pins(), pinned = P.map(id => all().find(s => s.id === id)).filter(Boolean), isP = s => P.includes(s.id);
    const a = active().filter(s => !isP(s)), d = doneList().filter(s => !isP(s));
    return (usageList().length ? [{ usageItem: true }] : []).concat(pinned, a.filter(s => s.state === "question"), a.filter(s => s.state === "working" || s.state === "stalled"), a.filter(s => s.state === "done"), [{ newSess: true }], d.length ? [{ group: true, n: d.length }] : []);
  }
  if (t.k === "muse") return [];
  if (t.k === "rec") return recs().filter(r => !r.card.inbox).concat([{ meetItem: true }]);
  if (t.k === "game") return [{ camItem: true }, { galItem: true }, { musItem: true }].concat(romList.map(r => ({ game: "rom:" + r.name, t: r.name.replace(/\.gba$/i, ""), d: (r.size / 1048576).toFixed(0) + " MB · " + ((r.slots || []).length ? "세이브 " + r.slots.length + "개" : "새 게임") }))
    .concat(GAMES.map(x => ({ game: x.id, t: x.t, d: x.d }))));
  const L = inboxAll().filter(r => r.card.kind === t.k && (r.card.new || r.card.status === "working" || r.card.status === "queued"));
  const P = pastList(t.k);
  const D = FEAT ? drafts(t.k).map(d => ({ draft: d.id })) : [];
  return (FEAT && t.k === "톡" ? [{ kaRead: true }] : []).concat(L.some(r => r.card.new) ? [{ allSeen: true, kind: t.k, n: L.filter(r => r.card.new).length }] : [], D, L, P.length ? [{ pastItem: true, kind: t.k, n: P.length }] : []);
}
function tabBadge(t) {
  if (t.k === "claude") return all().filter(s => s.state === "question").length;
  if (t.k === "rec") return recs().filter(r => !r.card.inbox && r.card.status === "ready").length;
  return inboxAll().filter(r => r.card.kind === t.k && r.card.new).length + (FEAT ? drafts(t.k).length : 0);
}
function homeItems() { const its = tabItems(tabNow()); return devLink() === "off" || CONN.rekey ? [{ connItem: true }].concat(its) : its }
function itemKey(it) { return it ? (it.connItem ? "#conn" : it.usageItem ? "#usage" : it.allSeen ? "#allseen" : it.inboxGroup ? "#inbox" : it.group ? "#group" : it.settings ? "#settings" : it.meetItem ? "#meet" : it.newSess ? "#new" : it.camItem ? "#cam" : it.galItem ? "#gal" : it.musItem ? "#music" : it.pastItem ? "#past" : it.draft ? "#draft:" + it.draft : it.kaRead ? "#karead" : it.game ? "#game:" + it.game : it.id) : null }
function anchor(c, items) {
  if (c.key != null) { const i = items.findIndex(x => itemKey(x) === c.key); if (i >= 0) c.sel = i }
  if (c.key == null && !c.sel && items.length > 1) { let k = 0; while (k < items.length - 1 && items[k] && (items[k].usageItem || items[k].allSeen || items[k].kaRead)) k++; c.sel = k }
  c.sel = Math.max(0, Math.min(c.sel || 0, items.length - 1)); c.key = data ? itemKey(items[c.sel]) : null;
}
function find(id) { return data && data.sessions.find(s => s.id === id) }
const feeds = {}, imgLoaded = {};
function miniHead(s, extra) {
  const h = el("div", "mh"); h.appendChild(el("i", "dot " + s.state)); h.appendChild(el("span", "mt", s.title));
  const when = s.state === "working" && s.since != null ? durText(s.since) + "째" : ageText(s.age) + (s.age < 60 ? "" : " 전");
  h.appendChild(el("span", "mw", (extra || "") + when)); return h;
}
function mdInline(parent, text) {
  const re = /(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\))/g; let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) parent.appendChild(document.createTextNode(text.slice(last, m.index)));
    const t = m[0];
    if (t.startsWith("**")) parent.appendChild(el("b", null, t.slice(2, -2)));
    else if (t.startsWith("`")) parent.appendChild(el("code", null, t.slice(1, -1)));
    else { const mm = t.match(/^\[([^\]]+)\]/); parent.appendChild(el("u", null, mm ? mm[1] : t)) }
    last = re.lastIndex;
  }
  if (last < text.length) parent.appendChild(document.createTextNode(text.slice(last).replace(/\*\*|__/g, "")));
}
function mdTable(rows) {
  const head = rows[0] || [], body = rows.slice(1);
  if (head.length <= 2) {
    const t = el("table", "mdt");
    rows.forEach((r, ri) => { const tr = document.createElement("tr"); r.forEach(c => { const td = el(ri ? "td" : "th"); mdInline(td, c); tr.appendChild(td) }); t.appendChild(tr) });
    return t;
  }
  const w = el("div", "mdcards");
  body.forEach(r => {
    const card = el("div", "mdcard"), t0 = el("div", "c0"); mdInline(t0, r[0] || ""); card.appendChild(t0);
    r.slice(1).forEach((c, ci) => { if (!c) return; const row = el("div", "cr"); row.appendChild(el("span", "ck", head[ci + 1] || "")); const v = el("span", "cv"); mdInline(v, c); row.appendChild(v); card.appendChild(row) });
    w.appendChild(card);
  });
  return w;
}
function mdBlock(text, cls) {
  const box = el("div", "md" + (cls ? " " + cls : "")), lines = text.split("\n"); let i = 0, para = null;
  const add = n => { para = null; box.appendChild(n) };
  while (i < lines.length) {
    const ln = lines[i]; let m;
    if (/^\s*```/.test(ln)) {
      const code = []; i++;
      while (i < lines.length && !/^\s*```/.test(lines[i])) code.push(lines[i++]);
      i++; add(el("pre", "mdc", code.slice(0, 8).join("\n") + (code.length > 8 ? "\n…" : ""))); continue;
    }
    if (/^\s*\|/.test(ln)) {
      const rows = [];
      while (i < lines.length && /^\s*\|/.test(lines[i])) { const r = lines[i++].trim().replace(/^\||\|$/g, "").split("|").map(c => c.trim()); if (!r.every(c => /^:?-{2,}:?$/.test(c) || !c)) rows.push(r) }
      add(mdTable(rows)); continue;
    }
    if (!ln.trim() || /^\s*(-{3,}|\*{3,})\s*$/.test(ln)) { para = null; i++; continue }
    if ((m = ln.match(/^\s*#{1,6}\s+(.*)/))) { const h = el("div", "mdh"); mdInline(h, m[1]); add(h); i++; continue }
    if ((m = ln.match(/^(\s*)([-*•·]|\d+[.)])\s+(.*)/))) {
      const li = el("div", "mdl" + (m[1].length >= 2 ? " sub" : "")); li.appendChild(el("span", "bu", /\d/.test(m[2]) ? m[2].replace(")", ".") : "•"));
      const sp = el("span"); mdInline(sp, m[3]); li.appendChild(sp); add(li); i++; continue;
    }
    if ((m = ln.match(/^\s*>\s?(.*)/))) { const q = el("div", "mdq"); mdInline(q, m[1]); add(q); i++; continue }
    if (!para) { para = el("p", "mdp"); box.appendChild(para) } else para.appendChild(document.createElement("br"));
    mdInline(para, ln.trim()); i++;
  }
  return box;
}
async function fetchFeed(id) {
  if (DEMO) { const s = find(id), t = s && (s.text || (s.state !== "stalled" && s.state !== "working" && !(s.req && s.req.kind === "perm") ? s.note : "")); if (s) feeds[id] = { more: false, feed: [{ me: s.ask || "", me_imgs: [], items: t ? [{ t, final: s.state !== "working" }] : [] }] }; return }
  const c = cur(), mine = c.v === "read" && c.id === id, n = mine ? (c.n || 1) : 1;
  try {
    const r = await fetch("/api/session?id=" + encodeURIComponent(id) + "&n=" + n, { cache: "no-store" });
    if (!r.ok) throw 0;
    const j = await r.json(), prev = feeds[id];
    if (!j.feed || j.feed.length < n) j.more = false;
    if (mine && c.loading && n === c.n) {
      c.loading = false;
      if (prev && prev.feed && j.feed && j.feed.length > prev.feed.length) c.reveal = 150; else j.more = false;
    }
    feeds[id] = j;
    if (cur().v === "read" && cur().id === id) draw();
  } catch (e) { if (mine && c.loading && n === c.n) { c.loading = false; c.n = Math.max(1, n - 1); if (cur() === c) draw() } }
}
function loadOlder(c) {
  const f = feeds[c.id];
  if (c.loading) return;
  if (!f || !f.more) { edge(); draw(); return }
  c.loading = true; c.mode = "free"; c.n = (f.feed || []).length + 1; tick(); draw();
  fetchFeed(c.id);
}
function actBlock(s) {
  const b = el("div", "acts");
  if (s.stopping) { b.appendChild(el("div", "ac now", "멈추는 중…")); return b }
  const L = (ACTS.get(s.id) || { list: [] }).list, nowT = s.note && s.note !== "생각 중" ? s.note : "";
  const past = (L.length && L[L.length - 1].t === nowT ? L.slice(0, -1) : L).slice(-3);
  past.forEach(a => b.appendChild(el("div", "ac", "✓ " + a.t)));
  const t = s.since != null ? durText(s.since) + "째" : "";
  b.appendChild(el("div", "ac now", (nowT || "생각 중") + (t ? " · " + t : "") + "  • • •"));
  return b;
}
function stallAct(s, it) {
  if (it.act === "stop") return stopSession(s);
  if (it.act === "ack") { const k = qkey(s); if (acked.has(k)) acked.delete(k); else acked.add(k); tick(); toast(acked.has(k) ? "알림 껐어요" : "알림 다시 켬"); return }
}
function line2(s) {
  if (s.stopping) return "멈추는 중…";
  if (s.state === "working") { const t = s.since != null ? durText(s.since) + "째" : ""; return s.note && s.note !== "생각 중" ? s.note + (t ? " · " + t : "") : (t || "…") }
  if (s.state === "question") return s.note || "질문 있음"; if (s.state === "stalled") return s.note || "멈춤"; return s.note || "다 됨" }
function draw() {
  const scr = $("scr"), c = cur();
  scr.classList.toggle("light", S.theme !== "dark" && !(game && c.v === "game") && c.v !== "cam" && c.v !== "photo"); scr.dataset.v = c.v; delete scr.dataset.app;
  if (game && c.v === "game") { gameDraw(scr); leds(); return }
  scr.textContent = "";
  if (camStream && !stack.some(x => x.v === "cam")) camStop();
  const camOn = c.v === "cam" && !c.err; $("camLayer").style.display = camOn ? "block" : "none"; scr.style.background = camOn ? "transparent" : "";
  const top = el("div", "top"), d = new Date();
  top.appendChild(el("span", null, d.toLocaleTimeString("ko-KR", { hour: "2-digit", minute: "2-digit", hour12: false })));
  const sum = el("div", "sum"), A = all();
  const nq = A.filter(s => s.state === "question").length, ns = A.filter(s => s.state === "stalled").length, nw = A.filter(s => s.state === "working").length;
  if (meet) { const m = el("b", "mt", "● " + meetClock()); m.id = "meetT"; sum.appendChild(m) }
  const nr = recs().filter(r => !r.card.inbox && r.card.status === "ready").length;
  const nb = inboxAll().filter(r => r.card.new).length;
  if (nq) sum.appendChild(el("b", "q", "질문 " + nq)); if (ns) sum.appendChild(el("b", "st", "멈춤 " + ns)); if (nw) sum.appendChild(el("b", "wk", "작업 " + nw));
  if (!nq && !ns && !nw && !nr && !nb && !meet) sum.appendChild(el("span", null, data ? "조용함" : "연결 중…"));
  if (!DEMO && data && Date.now() - lastOk > 10000) { sum.textContent = ""; sum.appendChild(el("b", "off", "연결 끊김")) }
  const tr = el("div", "tr"); tr.appendChild(sum); const ugp = usagePill(); if (ugp) tr.appendChild(ugp); tr.appendChild(statIcons()); top.appendChild(tr); scr.appendChild(top); fitTop(top);
  const view = el("div", "view"); scr.appendChild(view);
  const foot = el("div", "foot"); scr.appendChild(foot);
  const hint = (...pairs) => pairs.filter(([k]) => !LITE || (k !== "위아래" && k !== "좌우")).forEach(([k, t]) => { const s = el("span"); s.appendChild(el("b", null, k === "음성" ? "L1" : k)); s.appendChild(document.createTextNode(" " + t)); foot.appendChild(s) });
  if (c.v === "home" && tabNow().k === "muse") {
    tabsBar(scr, view); MUSE.view(view, hint);
  } else if (c.v === "home" && tabNow().k === "set") {
    tabsBar(scr, view); settingsView(SETC, view, hint, true);
  } else if (c.v === "home" || c.v === "done" || c.v === "found" || c.v === "inbox") {
    const items = listItems(c);
    anchor(c, items);
    if (c.v === "inbox") view.appendChild(el("div", "fh", c.kind ? "지난 " + (TABS.find(t => t.k === c.kind) || {}).n + " · 최근 " + items.length + "개" : "받은 일 · " + items.length + "개 · 새 것 먼저"));
    if (c.v === "inbox" && c.kind && !items.length) { const calm = el("div", "calm"); calm.appendChild(el("b", null, "지난 것 없음")); view.appendChild(calm) }
    if (c.v === "found") { const fh = el("div", "fh", "「" + c.q + "」 찾기 · " + items.length + "개"); view.appendChild(fh) }
    const T = c.v === "home" ? tabNow() : null;
    if (T) tabsBar(scr, view);
    const empty = T && (T.k === "claude" ? !active().length : T.k === "rec" ? false : !items.some(x => !x.pastItem));
    let calm = null;
    if (empty) {
      calm = el("div", "calm"); calm.appendChild(el("b", null, !data ? "연결 중…" : T.k === "claude" ? "할 일 없음" : "새 " + T.n + " 없음"));
      calm.appendChild(el("span", null, !data ? "뇌에 붙는 중" : T.k === "claude" ? "일하는 세션이 없어요" : "다 확인했어요"));
    }
    if (!appRows(view, items, c, T, calm)) h1Rows(view, items, c, T, calm);
    const selEl = view.querySelector(".it.sel");
    keepSel(view, selEl, 8);
    if (c.v === "home") hint(["위아래", "고르기"], ["좌우", "앱"], ["가운데", "열기"]);
    else hint(["위아래", "고르기"], ["가운데", "열기"], ["Esc", "뒤로"]);
  } else if (c.v === "read") {
    const s = find(c.id);
    if (!s) { const calm = el("div", "calm"); calm.appendChild(el("b", null, "세션이 목록에서 빠짐")); view.appendChild(calm); hint(["Esc", "뒤로"]) }
    else {
      const Q = queue(), qi = Q.findIndex(x => x.id === s.id), qpos = qi >= 0 && Q.length > 1 ? (qi + 1) + "/" + Q.length + " · " : "";
      view.appendChild(miniHead(s, qpos));
      if (s.req && c.rid !== s.req.id) { c.rid = s.req.id; c.qi = 0; c.answers = {}; c.multi = null; c.opt = -1; c.zone = "top" }
      seen.add(qkey(s));
      if (!readItems(s, c).length) { c.zone = "top"; c.opt = -1 }
      const rd = el("div", "rd"), inn = el("div", "in feed"), f = feeds[s.id];
      const turns = f && f.feed && f.feed.length ? f.feed : [{ me: s.ask || "", me_imgs: [], items: s.text ? [{ t: s.text, final: true }] : [] }];
      inn.appendChild(el("div", "more", c.loading ? "이전 대화 불러오는 중…" : f && f.more ? "▲ 위로 더 돌리면 이전 대화" : f ? "여기가 처음" : ""));
      let ancEl = null;
      const renderTurn = (t, ti) => {
        const latest = ti === 0, tb = el("div", "tn"), put = n => (tb.appendChild(n), n);
        tb.dataset.ti = ti; inn.appendChild(tb);
        if (t.me) put(el("div", "me", t.me));
        (t.me_imgs || []).forEach(id => put(imgEl(id)));
        const one = it => it.img ? imgEl(it.img) : it.me ? el("div", "me mid", it.me) : mdBlock(it.t, it.final ? "" : "interim");
        const fin = t.items.filter(it => it.final);
        if (fin.length) {
          const rest = t.items.filter(it => !it.final && !it.img);
          if (rest.length) { put(el("div", "skip", "하던 중 남긴 말 · " + rest.length)); rest.forEach(it => put(one(it))) }
          fin.forEach((it, k) => { const n = put(one(it)); if (latest && !k) ancEl = n });
          t.items.filter(it => it.img).forEach(it => put(one(it)));
        } else t.items.forEach(it => put(one(it)));
        if (latest && s.state === "working") put(actBlock(s));
        if (latest && s.state === "stalled") put(el("div", "warn", s.note || "멈춤"));
        return tb;
      };
      for (let ti = turns.length - 1; ti >= 1; ti--) { renderTurn(turns[ti], ti); inn.appendChild(el("div", "sep")) }
      const latestEl = renderTurn(turns[0], 0);
      const items = readItems(s, c), opEls = [], fIts = items.filter(it => it.file), mIts = items.filter(it => !it.file);
      if (fIts.length) {
        const fb = el("div", "choices files"); fb.appendChild(el("div", "hd", "만든 파일 " + fIts.length));
        fIts.forEach((it, i) => { const o = el("div", "op att" + (c.zone === "opts" && i === c.opt ? " sel" : "")), bx = fileBox(it.t), fs = bx.querySelector(".fs");
          if (fs) fs.textContent = [fs.textContent, it.file.pages ? it.file.pages + "쪽" : "", it.file.size].filter(Boolean).join(" · "); o.appendChild(bx); fb.appendChild(o); opEls.push(o) });
        opEls[0].classList.add("g1"); opEls[opEls.length - 1].classList.add("gl"); inn.appendChild(fb);
      }
      if (mIts.length || (s.req && s.req.kind !== "next")) {
        const box = el("div", "choices");
        if (s.req && s.req.kind === "ask") {
          const q = s.req.questions[c.qi || 0], n = s.req.questions.length;
          box.appendChild(el("div", "hd", (q.header || "질문") + (n > 1 ? " · " + ((c.qi || 0) + 1) + "/" + n : "") + (q.multi ? " · 여러 개" : "")));
          box.appendChild(el("div", "qq", q.q));
        } else if (!s.req && s.state !== "stalled") {
          box.appendChild(el("div", "hd", "알림"));
        } else if (!s.req) {
          box.appendChild(el("div", "hd", "멈춤"));
          if (/^오류/.test(s.note || "")) box.appendChild(el("div", "qq", "오류로 차례가 끝났어요. PC에서 다시 말을 걸어야 이어져요"));
        } else if (s.req.kind === "perm") {
          box.appendChild(el("div", "hd", (s.req.tool || "") + " 허락 요청"));
          box.appendChild(el("div", "qq code", s.req.desc || s.req.tool || ""));
          if (s.req.why) box.appendChild(el("div", "why", s.req.why));
        }
        const m0 = opEls.length;
        mIts.forEach((it, j) => {
          const i = j + m0;
          if (it.act === "notify" && j && box.lastChild && box.lastChild.classList.contains("op")) box.appendChild(el("div", "hd", "알림"));
          const o = el("div", "op" + (it.cls ? " " + it.cls : "") + (c.zone === "opts" && i === c.opt ? " sel" : ""));
          if (it.no) o.appendChild(el("span", "no", it.no));
          o.appendChild(document.createTextNode(it.t)); if (it.ds) o.appendChild(el("div", "ds", it.ds));
          box.appendChild(o); opEls.push(o);
        });
        const mg = it => it.act === "notify" ? "n" : "m";
        mIts.forEach((it, j) => { const o = opEls[j + m0]; if (!j || mg(mIts[j - 1]) !== mg(it)) o.classList.add("g1"); if (j === mIts.length - 1 || mg(mIts[j + 1]) !== mg(it)) o.classList.add("gl") });
        inn.appendChild(box);
        if (!ancEl) ancEl = box;
      }
      if (!ancEl) ancEl = latestEl;
      const two = twoCol(c) && !!inn.querySelector(":scope > .choices"), side = two ? el("div", "side") : null; c.two = two;
      if (two) { inn.querySelectorAll(":scope > .choices").forEach(b => side.appendChild(b)); rd.classList.add("two") }
      rd.appendChild(inn); view.appendChild(rd); if (two) view.appendChild(side);
      const top0 = view.firstChild.offsetHeight; rd.style.top = top0 + "px"; if (two) side.style.top = top0 + "px";
      const H = rd.clientHeight; c.viewH = H; c.max = Math.max(0, inn.offsetHeight - H);
      c.optPos = opEls.map(o => [o.offsetTop, o.offsetHeight]);
      const L = latestEl.offsetTop, sig = s.state + "|" + (turns[0].me || "").slice(0, 60) + "|" + turns[0].items.filter(it => it.final).length + "|" + (s.req ? s.req.id : "");
      if (c.sig !== sig) { c.sig = sig; c.mode = s.state === "working" ? "follow" : "anchor" }
      if (c.mode === "follow") c.scroll = c.max;
      else if (c.mode === "anchor") c.scroll = ancEl.offsetTop - 8;
      else if (c.lastL != null) c.scroll = (c.scroll || 0) + (L - c.lastL);
      if (c.reveal) { c.scroll -= c.reveal; c.reveal = 0 }
      c.lastL = L;
      if (two) { const o = opEls[c.opt], Hs = side.clientHeight; side.scrollTop = c.zone === "opts" && o ? Math.max(0, o.offsetTop + o.offsetHeight - Hs + 10) : 0 }
      if (!two && c.zone === "opts" && c.optPos[c.opt]) { const [y, h] = c.optPos[c.opt]; if (y < (c.scroll || 0) + 8) c.scroll = y - 8; if (y + h > (c.scroll || 0) + H - 8) c.scroll = y + h - H + 8 }
      c.scroll = Math.max(0, Math.min(c.scroll || 0, c.max)); rd.scrollTop = c.scroll;
      if (c.max > 0) { const bar = el("div", "sbar"), bh = Math.max(30, H * H / inn.offsetHeight); bar.style.height = bh + "px"; bar.style.top = (top0 + (H - bh) * (c.scroll / c.max)) + "px"; if (two) bar.style.right = (SIDE_W + 2) + "px"; view.appendChild(bar) }
      if (s.state === "working") hint(["위아래", "내리기"], ["길게", "멈추기"], ["Esc", "뒤로"]);
      else if (c.zone === "opts") hint(["위아래", "고르기"], ["가운데", (readItems(s, c)[c.opt] || {}).act === "file" ? "열기" : (readItems(s, c)[c.opt] || {}).act === "notify" ? "정하기" : !s.req ? "고르기" : s.req.kind === "ask" && s.req.questions[c.qi || 0].multi ? "체크" : "보내기"], ["음성", !s.req && /^오류/.test(s.note || "") ? "못 넣음" : "말하기"]);
      else if (s.req || items.length) hint(["위아래", "내리기"], ["길게", "선택지로"], ["음성", !s.req && /^오류/.test(s.note || "") ? "못 넣음" : "말하기"]);
      else hint(["위아래", "내리기"], ["가운데", "한 쪽"], ["Esc", "뒤로"]);
    }
  } else if (c.v === "meet") {
    const mv = el("div", "mv");
    if (meet) { const t = el("div", "t", meetClock()); t.id = "meetBig"; mv.appendChild(t); const lv = el("div", "lv"), i = el("i"); i.id = "meetLv"; lv.appendChild(i); mv.appendChild(lv);
      mv.appendChild(el("div", "s", "회의 녹음 중" + (meet.q.length > 1 ? " · 못 올린 조각 " + meet.q.length : ""))); mv.appendChild(el("div", "s", "누르면 끝내고 정리 · Esc 는 계속 녹음")) }
    else mv.appendChild(el("div", "s", "녹음 끝"));
    view.appendChild(mv); hint(["가운데", "끝내기"], ["Esc", "계속"]);
  } else if (c.v === "rec") {
    const det = recDetail[c.id], card = findRec(c.id);
    if (!card) { const calm = el("div", "calm"); calm.appendChild(el("b", null, "녹음 카드가 치워짐")); view.appendChild(calm); hint(["Esc", "뒤로"]) }
    else {
      const sk = card.inbox ? SKIN[card.kind] : "vm"; if (sk) scr.dataset.app = sk;
      const mh = el("div", "mh"); mh.appendChild(el("span", "dot rec" + appCls(card)));
      if (sk === "tg") {
        let lt = kTime(card.at, "텔레"); if ([...lt].length === 1) lt += "요일";
        const w = el("div", "mtw"); w.appendChild(el("span", "mt", card.who || card.kind)); if (lt) w.appendChild(el("span", "ms", "마지막 메시지 " + lt));
        mh.appendChild(el("span", "bk", "대화")); mh.appendChild(w); mh.appendChild(avatar(card.who, "텔레"));
      } else {
        mh.appendChild(el("span", "mt", sk === "ka" ? card.who || card.kind : sk === "ml" ? "받은 편지함" : sk === "vm" ? "모든 녹음" : card.kind + (card.who ? " · " + card.who : card.kind === "통화" ? " · 상대 모름" : "")));
        if (!sk) mh.appendChild(el("span", "mw", recWhen(card) + (card.dur ? " · " + durText(card.dur) : "")));
      }
      view.appendChild(mh);
      const rd = el("div", "rd"), inn = el("div", "in feed");
      if (sk === "ml") inn.appendChild(mailHead(card));
      else if (sk === "vm") inn.appendChild(memoHead(card));
      else if (card.title && sk !== "ka" && sk !== "tg") inn.appendChild(el("div", "rec-t", card.title));
      if (card.status === "working") inn.appendChild(el("div", "dots", (card.step || "받아 적는 중") + " • • •"));
      if (card.status === "failed") inn.appendChild(el("div", "warn", "실패 · " + (card.err || "")));
      if (card.status === "queued") inn.appendChild(el("div", "rec-s", recLine(card)));
      const list = (h, xs) => { if (!xs || !xs.length) return; inn.appendChild(el("div", "rec-h", h)); xs.forEach(x => inn.appendChild(el("div", "rec-l", x))) };
      if (card.inbox && det && det.err) inn.appendChild(el("div", "warn", det.err));
      if (!card.inbox) { list("요점", card.gist); list("정해진 것", card.decisions); list("할 일", card.todos) }
      else if (!card.new && card.sent_to) inn.appendChild(el("div", "rec-s", recLine(card)));
      if (c.rstat !== card.status) { c.rstat = card.status; c.zone = "top"; c.opt = -1 }
      const feed = () => { if (det && det.lines && det.lines.length) {
        if (sk === "ka" || sk === "tg") { chatFeed(inn, det.lines, card, sk); return }
        if (sk === "ml") { inn.appendChild(el("p", "mb", det.lines.slice(1).join("\n"))); return }
        inn.appendChild(el("div", "sep")); inn.appendChild(el("div", "rec-h", card.inbox ? (card.new ? "원문 · 새 것" : "원문 · 최근") : "받아 적은 글"));
        det.lines.forEach(l => { const m = l.match(/^\[([\d:]+)\]\s*(.*)$/), r = el("div", "tr"); if (m) { r.appendChild(el("span", "ts", m[1])); r.appendChild(document.createTextNode(m[2])) } else r.textContent = l; inn.appendChild(r) });
      } };
      if (LITE) feed();
      const items = recItems(card), opEls = [];
      if (items.length) {
        const box = el("div", "choices"), H0 = card.status === "ready" ? (card.inbox ? "어느 세션에 넣을까" : "어느 세션에 보낼까") : "다시 해 볼까";
        box.appendChild(items[0].att ? el("div", "hd", "첨부 " + items.filter(x => x.att).length + "개 · 누르면 미리보기") : el("div", "hd", H0));
        items.forEach((it, i) => { if (i && items[i - 1].att && !it.att) box.appendChild(el("div", "hd", H0)); if (i && /\bdo\b/.test(it.cls || "") && !/\bdo\b/.test(items[i - 1].cls || "")) box.appendChild(el("div", "hd", "다른 일")); const o = el("div", "op" + (it.cls ? " " + it.cls : "") + (it.att ? " att" : "") + (c.zone === "opts" && i === c.opt ? " sel" : ""));
          if (it.att) o.appendChild(fileBox(it.t, sk)); else { if (it.no) o.appendChild(el("span", "no", it.no)); o.appendChild(document.createTextNode(it.t)); if (it.ds) o.appendChild(el("div", "ds", it.ds)) }
          box.appendChild(o); opEls.push(o) });
        const grp = it => it.att ? "a" : /\bdo\b/.test(it.cls || "") ? "d" : /\bsub\b/.test(it.cls || "") ? "s" : "m";
        opEls.forEach((o, i) => { const g = grp(items[i]); if (!i || grp(items[i - 1]) !== g) o.classList.add("g1"); if (i === opEls.length - 1 || grp(items[i + 1]) !== g) o.classList.add("gl") });
        inn.appendChild(box);
      }
      if (!LITE) feed();
      rd.appendChild(inn); view.appendChild(rd);
      const top0 = mh.offsetHeight; rd.style.top = top0 + "px";
      const H = rd.clientHeight; c.viewH = H; c.max = Math.max(0, inn.offsetHeight - H);
      c.optPos = opEls.map(o => [o.offsetTop, o.offsetHeight]);
      if (c.zone === "opts" && c.optPos[c.opt]) { const [y, h] = c.optPos[c.opt]; if (y < (c.scroll || 0) + 8) c.scroll = y - 8; if (y + h > (c.scroll || 0) + H - 8) c.scroll = y + h - H + 8 }
      c.scroll = Math.max(0, Math.min(c.scroll || 0, c.max)); rd.scrollTop = c.scroll;
      if (c.max > 0) { const bar = el("div", "sbar"), bh = Math.max(30, H * H / inn.offsetHeight); bar.style.height = bh + "px"; bar.style.top = (top0 + (H - bh) * (c.scroll / c.max)) + "px"; view.appendChild(bar) }
      if (c.zone === "opts") hint(["위아래", "고르기"], ["가운데", "보내기"], ["음성", "세션 이름"]);
      else if (items.length) hint(["위아래", "내리기"], ["길게", "선택지로"], ["음성", "세션 이름"]);
      else hint(["위아래", "내리기"], ["가운데", "한 쪽"], ["Esc", "뒤로"]);
    }
  } else if (c.v === "pdf") {
    hint(...pdfDraw(c, view));
  } else if (PANEL.includes(c.v)) {
    hint(...panelDraw(c, view, scr));
  } else if (c.v === "help") {
    const hp = el("div", "help");
    [["위 · 아래", "고르기 · 글 내리기 (누르고 있으면 계속)"], ["가운데", "열기 · 보내기"], ["가운데 길게", "세션 고정 · 작업 멈추기"], ["왼 · 오", "클로드 ↔ 설정"], ["Esc", "뒤로 · 보내기 취소 · 길게 = 어디서든 홈"], ["L1 · 키보드 L", "글 입력칸: 연 세션에 말하기 · 아니면 새 세션"], ["바로 (위 키)", "기다리는 것으로 차례대로 · 길게 = 가로 ↔ 세로"], ["키보드", "↑ ↓ ← → · Enter · Esc · H = 길게 · Home"], ["불빛", "1 · 2 · 3 = 고정 세션"]]
      .forEach(([k, v]) => { const r = el("div", "hr"); r.appendChild(el("b", null, k)); r.appendChild(el("span", null, v)); hp.appendChild(r) });
    view.appendChild(hp); hint(["아무 키", "닫기"]);
  } else if (c.v === "lst") {
    const sp = lstSpec(c), sh = el("div", "sh");
    if (sp.sub) sh.appendChild(el("div", "st done", sp.sub)); sh.appendChild(el("div", "tt", sp.title));
    if (sp.qr) sh.appendChild(qrMock(sp.qr));
    if (sp.big) sh.appendChild(el("div", "cbig", sp.big));
    if (sp.info && sp.info.length) {
      const inf = el("div", "cinfo");
      sp.info.forEach(([k, v]) => { const r = el("div"); if (k) r.appendChild(el("b", null, k + "  ")); r.appendChild(document.createTextNode(v)); inf.appendChild(r) });
      if (sp.mock) inf.appendChild(el("div", "mock", sp.mock));
      sh.appendChild(inf);
    }
    view.appendChild(sh);
    const ops = el("div", "ops"), rows = sp.rows || []; c.sel = Math.max(0, Math.min(c.sel || 0, rows.length - 1));
    rows.forEach((r, i) => { const o = el("div", "op set" + (i === c.sel ? " sel" : "")); o.appendChild(el("span", "sl", r.l)); if (r.v) o.appendChild(el("span", "sv", r.v)); ops.appendChild(o) });
    view.appendChild(ops); ops.style.top = sh.offsetHeight + "px";
    const so = ops.querySelector(".op.sel"); if (so) { const vh = ops.clientHeight, y = so.offsetTop, h = so.offsetHeight; ops.scrollTop = y + h > vh - 6 ? y + h - vh + 6 : 0 }
    hint(["위아래", "고르기"], ["가운데", "정함"], ["Esc", "뒤로"]);
  } else if (c.v === "music") {
    musView(c, view, foot);
  } else if (c.v === "settings") {
    settingsView(c, view, hint, false);
  } else if (c.v === "saves") {
    const sh = el("div", "sh"); sh.appendChild(el("div", "st done", "세이브 고르기")); sh.appendChild(el("div", "tt", c.rom.replace(/\.gba$/i, ""))); view.appendChild(sh);
    const ops = el("div", "ops"), its = saveItems(c); c.sel = Math.max(0, Math.min(c.sel || 0, its.length - 1));
    its.forEach((it, i) => {
      const o = el("div", "op set" + (i === c.sel ? " sel" : ""));
      o.appendChild(el("span", "sl", it.fresh ? "＋ 새 세이브" : "세이브 " + it.slot));
      o.appendChild(el("span", "sv", it.fresh ? "처음부터" : whenText(it.x.at)));
      if (!it.fresh) { const ds = el("div", "ds", it.x.state ? "마지막 저장 자리부터 이어하기" : "게임 안 저장부터"); o.style.flexWrap = "wrap"; ds.style.flexBasis = "100%"; o.appendChild(ds) }
      ops.appendChild(o);
    });
    view.appendChild(ops); ops.style.top = sh.offsetHeight + "px";
    const so = ops.querySelector(".op.sel"); if (so) { const vh = ops.clientHeight, y = so.offsetTop, h = so.offsetHeight; ops.scrollTop = y + h > vh - 6 ? y + h - vh + 6 : 0 }
    hint(["위아래", "고르기"], ["가운데", "시작"], ["Esc", "뒤로"]);
  } else if (c.v === "new") {
    const vc = el("div", "vc"); view.appendChild(vc);
    if (!c.text) {
      vc.appendChild(el("div", "big", "새 세션")); vc.appendChild(el("div", "sub", "L1 을 누른 채 할 일을 말해 줘"));
      vc.appendChild(el("div", "sub", "PC에 리모트 켜진 새 세션이 열려요"));
      hint(["음성", "말하기"], ["Esc", "뒤로"]);
    } else {
      vc.appendChild(el("div", "sub", "새 세션 할 일")); vc.appendChild(el("div", "said", c.text));
      const ops = el("div", "ops"); c.sel = Math.max(0, Math.min(1, c.sel || 0));
      [["시작", ""], ["취소", " sub"]].forEach(([t, k], i) => ops.appendChild(el("div", "op" + k + (i === c.sel ? " sel" : ""), t)));
      view.appendChild(ops); vc.style.bottom = ops.offsetHeight + "px";
      hint(["가운데", c.sel ? "취소" : "시작"], ["음성", "다시"], ["Esc", "뒤로"]);
    }
  } else if (c.v === "cam") {
    const box = el("div", "camv"), mode = camMode(c); view.appendChild(box);
    if (c.err) { const calm = el("div", "calm"); calm.appendChild(el("b", null, "카메라를 못 열었어요")); calm.appendChild(el("span", null, camErrText(c.err))); if (c.pc && !c.qr) calm.appendChild(el("span", null, "보기용: 가운데 = 짝 QR 읽었다고 치기")); box.appendChild(calm) }
    else { if (camVid.paused && camStream) camVid.play().catch(() => {}); if (!camStream && !camBusy) camStart(c) }
    if (!c.err) {
      if (mode === "scan") { box.appendChild(el("div", "camframe")); box.appendChild(el("div", "camtip", c.busy ? "스캔 정리 중… (PC)" : "문서를 점선 안에 · 가운데 = 스캔")) }
      if (mode === "qr" && !c.qr) { box.appendChild(el("div", "camframe qr")); box.appendChild(el("div", "camtip", c.pc ? "PC 화면의 짝 QR 을 노란 칸에 · 보기용: 가운데 = 읽었다고 치기" : DEMO ? "보기용 예시 · QR 은 PC가 읽어요" : c.qrErr ? "PC에 못 붙어요 · 다시 시도 중" : "QR 을 노란 칸에 · 알아서 읽어요")) }
      if (ZOOMS[c.zoom || 0] > 1) box.appendChild(el("div", "camzoom", ZOOMS[c.zoom] + "×"));
      if (!c.qr) { const ms = el("div", "cammodes"); CAM_MODES.forEach(([k, t], i) => ms.appendChild(el("span", i === (c.mode || 0) ? "on" : "", t))); box.appendChild(ms) }
    }
    if (c.shots && GAL.list[0] && mode !== "qr") { const t = document.createElement("img"); t.className = "camlast"; t.src = galUrl(GAL.list[0]); t.alt = ""; box.appendChild(t) }
    if (c.flash && Date.now() < c.flash) box.appendChild(el("div", "camflash"));
    if (c.qr) {
      const q = c.qr, its = qrItems(q), sh = el("div", "qrsheet"); c.sel = Math.max(0, Math.min(c.sel || 0, its.length - 1));
      sh.appendChild(el("div", "qk", q.kind === "pair" ? "PC 짝" : q.kind === "wifi" ? "와이파이 QR" : q.kind === "url" ? "링크 QR" : "글 QR"));
      sh.appendChild(el("div", "qt" + (q.kind === "pair" ? " pre" : ""), q.kind === "wifi" ? (q.ssid || "(이름 없음)") + (q.sec ? " · " + q.sec : "") : q.text));
      its.forEach((it, i) => sh.appendChild(el("div", "op" + (it.cls ? " " + it.cls : "") + (i === c.sel ? " sel" : ""), it.t))); box.appendChild(sh);
    }
    if (c.qr) hint(["위아래", "고르기"], ["가운데", "정함"], ["Esc", "닫기"]);
    else if (c.err) hint(["Esc", "뒤로"]);
    else hint(mode === "qr" ? ["", "알아서 읽음"] : ["가운데", mode === "scan" ? "스캔" : "찍기"], ["좌우", "모드"], ["위아래", "줌"]);
  } else if (c.v === "gal") {
    const sh = el("div", "sh"), ns = GAL.list.filter(p => p.scan).length;
    sh.appendChild(el("div", "tt", c.multi ? c.multi.size + "장 고름 · 가운데 = 넣고 빼기" : "갤러리 · " + GAL.list.length + "장" + (ns ? " (스캔 " + ns + ")" : "") + (GAL.ok ? "" : " (이 브라우저는 저장 안 됨)"))); view.appendChild(sh);
    if (!GAL.list.length) {
      const calm = el("div", "calm"); calm.appendChild(el("b", null, "사진 없음")); calm.appendChild(el("span", null, "카메라로 찍으면 여기 쌓여요")); view.appendChild(calm);
      hint(["Esc", "뒤로"]);
    } else {
      const grid = el("div", "galgrid"); c.sel = Math.max(0, Math.min(c.sel || 0, GAL.list.length - 1));
      GAL.list.forEach((ph, i) => {
        const pk = c.multi && c.multi.has(ph.id), d = el("div", "gc" + (i === c.sel ? " sel" : "") + ((ph.sent || []).length ? " sent" : "") + (pk ? " pick" : "")), im = document.createElement("img");
        im.src = galUrl(ph); im.alt = ""; d.appendChild(im);
        if (c.multi) d.appendChild(el("span", "ck", pk ? "✓" : "")); if (ph.scan) d.appendChild(el("span", "sc", "스캔"));
        grid.appendChild(d);
      });
      view.appendChild(grid); grid.style.top = sh.offsetHeight + "px";
      const so = grid.querySelector(".gc.sel"); if (so) { const vh = grid.clientHeight, y = so.offsetTop, h = so.offsetHeight; grid.scrollTop = y + h > vh - 6 ? y + h - vh + 6 : 0 }
      if (c.multi) hint(["가운데", "체크"], ["길게", "보내기"], ["Esc", "풀기"]); else hint(["가운데", "크게"], ["길게", "여러 장"], ["Esc", "뒤로"]);
    }
  } else if (c.v === "photo") {
    const ph = galFind(c.id);
    if (!ph) { const calm = el("div", "calm"); calm.appendChild(el("b", null, "사진이 없어요")); view.appendChild(calm); hint(["Esc", "뒤로"]) }
    else {
      const sh = el("div", "phfull"), im = document.createElement("img"); im.src = galUrl(ph, true); im.alt = ""; sh.appendChild(im);
      const pi = GAL.list.indexOf(ph), cap = el("div", "phcap"); cap.appendChild(document.createTextNode((GAL.list.length > 1 ? (pi + 1) + "/" + GAL.list.length + " · " : "") + (ph.scan ? "스캔 · " : "") + whenText(ph.at / 1000) + ((ph.sent || []).length ? " · 보냄 " + ph.sent.join(" · ") : "")));
      if (ph.note) { cap.appendChild(document.createElement("br")); cap.appendChild(el("b", null, "메모 ")); cap.appendChild(document.createTextNode(ph.note)) }
      sh.appendChild(cap); view.appendChild(sh);
      if (c.menu) {
        const ops = el("div", "ops phsheet"), its = photoItems(c); c.sel = Math.max(0, Math.min(c.sel || 0, its.length - 1));
        its.forEach((it, i) => { const o = el("div", "op" + (it.cls ? " " + it.cls : "") + (i === c.sel ? " sel" : "")); o.appendChild(document.createTextNode(it.t)); ops.appendChild(o) });
        view.appendChild(ops);
        const so = ops.querySelector(".op.sel"); if (so) { const vh = ops.clientHeight, y = so.offsetTop, h = so.offsetHeight; ops.scrollTop = y + h > vh - 6 ? y + h - vh + 6 : 0 }
      }
      if (c.sending) hint(["", "보내는 중…"]);
      else if (c.menu) hint(["위아래", "고르기"], ["가운데", "정함"], ["Esc", "닫기"]);
      else hint(["좌우", "넘기기"], ["아래", "메뉴"], ["음성", ph.note ? "메모 다시" : "메모"], ["Esc", "뒤로"]);
    }
  } else if (c.v === "gsend") {
    const ph = c.qr ? null : galFind(c.id);
    if (!c.qr && !ph) { const calm = el("div", "calm"); calm.appendChild(el("b", null, "사진이 없어요")); view.appendChild(calm); hint(["Esc", "뒤로"]) }
    else {
      const sh = el("div", "camshot");
      if (ph) { const im = document.createElement("img"); im.src = galUrl(ph, true); im.alt = ""; sh.appendChild(im); sh.appendChild(el("div", "camnote", c.note ? "말 · " + c.note : "L1 = 말 붙이기")) }
      else sh.appendChild(el("div", "qrbox", c.qr));
      view.appendChild(sh);
      const ops = el("div", "ops camops"), its = sessItems(); c.sel = Math.max(0, Math.min(c.sel || 0, its.length - 1));
      ops.appendChild(el("div", "fh", "어느 세션에 보낼까"));
      its.forEach((it, i) => { const o = el("div", "op" + (it.cls ? " " + it.cls : "") + (i === c.sel ? " sel" : "")); if (it.no) o.appendChild(el("span", "no", it.no)); o.appendChild(document.createTextNode(it.t)); ops.appendChild(o) });
      view.appendChild(ops);
      const so = ops.querySelector(".op.sel"); if (so) { const vh = ops.clientHeight, y = so.offsetTop, h = so.offsetHeight; ops.scrollTop = y + h > vh - 6 ? y + h - vh + 6 : 0 }
      if (c.sending) hint(["", "보내는 중…"]); else if (ph) hint(["가운데", "보내기"], ["음성", "말"], ["Esc", "뒤로"]); else hint(["가운데", "보내기"], ["Esc", "뒤로"]);
    }
  } else if (c.v === "gmulti") {
    const phs = c.ids.map(galFind).filter(Boolean), ns = phs.filter(p => p.scan).length;
    const sh = el("div", "sh"); sh.appendChild(el("div", "st done", "여러 장 보내기")); sh.appendChild(el("div", "tt", phs.length + "장" + (ns ? " · 스캔 " + ns : ""))); view.appendChild(sh);
    const strip = el("div", "mstrip"); phs.slice(0, 12).forEach(p => { const im = document.createElement("img"); im.src = galUrl(p); im.alt = ""; strip.appendChild(im) }); view.appendChild(strip);
    const ops = el("div", "ops"), its = multiItems(c); c.sel = Math.max(0, Math.min(c.sel || 0, its.length - 1));
    its.forEach((it, i) => { const o = el("div", "op" + (it.cls ? " " + it.cls : "") + (i === c.sel ? " sel" : "")); o.appendChild(document.createTextNode(it.t)); if (it.ds) o.appendChild(el("div", "ds", it.ds)); ops.appendChild(o) });
    view.appendChild(ops); ops.style.top = (sh.offsetHeight + strip.offsetHeight) + "px";
    if (c.sending) hint(["", c.sending]); else hint(["위아래", "고르기"], ["가운데", "정함"], ["Esc", "뒤로"]);
  } else if (c.v === "usage") {
    const box = el("div", "uv2"), L = usageList(); view.appendChild(box); usageWant();
    if (!L.length) { const calm = el("div", "calm"); calm.appendChild(el("b", null, "사용량 받는 중")); calm.appendChild(el("span", null, "PC에서 몇 초 뒤 채워져요")); box.appendChild(calm) }
    L.forEach(u => {
      const a = el("div", "acct"), rs = el("div", "rings"); a.appendChild(el("h3", null, ACCT_T[u.acct] + " 계정"));
      [["five", "5시간", false], ["week", "주간", true]].forEach(([k, t, wk]) => {
        const x = ugNow(u[k]), r = el("div", "ring");
        r.innerHTML = ringSvg(x ? Math.max(2, x.pct) : 0, x ? ugColor(x.pct) : "#3a3a3e", 112, 12);
        const pc = el("div", "rp", x ? Math.round(x.pct) + "%" : "—"); if (x) pc.style.color = ugColor(x.pct); r.appendChild(pc);
        r.appendChild(el("div", "rl", t)); r.appendChild(el("div", "rr", x ? resetText(x.reset, wk).replace(" · ", "\n") : "기록 없음")); rs.appendChild(r);
      });
      const old = Date.now() / 1000 - u.at;
      a.appendChild(rs); a.appendChild(el("div", "stale", (old < 120 ? "방금" : old < 7200 ? Math.round(old / 60) + "분 전" : Math.round(old / 3600) + "시간 전") + " 기준" + (old > USAGE_OLD ? " · PC에서 못 받는 중" : ""))); box.appendChild(a);
    });
    hint(["Esc", "뒤로"]);
  } else if (c.v === "att") {
    const mh = el("div", "mh"); mh.appendChild(el("span", "mt", c.name)); view.appendChild(mh);
    const box = el("div", "attv"); view.appendChild(box); box.style.top = mh.offsetHeight + "px";
    const r = c.res;
    if (!r || r.error) {
      const calm = el("div", "calm"); calm.appendChild(el("b", null, !r ? "여는 중…" : "못 열었어요"));
      calm.appendChild(el("span", null, !r ? (c.kind === "photo" ? "PC에서 사진 받는 중" : "PC가 받아서 글로 바꾸는 중 (처음엔 조금 걸려요)") : r.error)); box.appendChild(calm);
      hint(["Esc", "뒤로"]);
    } else if (r.kind === "image") {
      const im = document.createElement("img"); im.alt = ""; box.appendChild(im); hint(["Esc", "뒤로"]);
    } else {
      const inn = el("div", "in", r.text || "(글이 없어요)"); box.appendChild(inn);
      const H = box.clientHeight; c.viewH = H; c.max = Math.max(0, inn.offsetHeight - H); c.scroll = Math.max(0, Math.min(c.scroll || 0, c.max)); box.scrollTop = c.scroll;
      if (c.max > 0) { const bar = el("div", "sbar"), bh = Math.max(30, H * H / inn.offsetHeight), t0 = mh.offsetHeight; bar.style.height = bh + "px"; bar.style.top = (t0 + (H - bh) * (c.scroll / c.max)) + "px"; view.appendChild(bar) }
      hint(["위아래", "내리기"], ["가운데", "한 쪽"], ["Esc", "뒤로"]);
    }
  } else if (c.v === "voice") {
    const vc = el("div", "vc"); view.appendChild(vc);
    if (c.phase === "rec") { const m = el("div", "mic"); m.id = "micdot"; m.innerHTML = '<svg viewBox="0 0 24 24" fill="#fff"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M6 11a6 6 0 0 0 12 0" stroke="#fff" stroke-width="2" fill="none"/><path d="M12 17v4" stroke="#fff" stroke-width="2"/></svg>'; vc.appendChild(m); const ts = c.target && find(c.target); vc.appendChild(el("div", "big", "듣는 중")); vc.appendChild(el("div", "sub", c.dfix ? "떼면 고칠 말로 그 세션에" : c.camN ? "떼면 사진에 붙일 말로" : c.photoN ? "떼면 사진 메모로" : c.newS ? "떼면 새 세션 할 일로" : c.recT ? "보낼 세션 이름을 말해 줘" : ts ? "떼면 「" + ts.title + "」에 보냄" : "떼면 이 말로 세션 찾기")); hint(["떼기", c.camN || c.photoN ? "붙이기" : c.recT || ts || c.dfix ? "보내기" : "찾기"], ["Esc", "취소"]) }
    else if (c.phase === "stt") { vc.appendChild(el("div", "big", "받아 적는 중…")); hint(["Esc", "취소"]) }
    else {
      const s = c.target ? voiceTarget({ id: c.target }) : null, can = s && c.text && !c.failed;
      vc.appendChild(el("div", "sub", "받아 적은 말")); vc.appendChild(el("div", "said", c.text || "(못 알아들었어요)"));
      const findMode = !c.target && c.text && !c.failed;
      vc.appendChild(el("div", "sub", can ? "누르면 「" + s.title + "」에 보냄" : findMode ? "누르면 이 말로 세션 찾기" : c.target ? "이 세션엔 기기에서 못 보내요 (PC 에서)" : ""));
      if (can) hint(["가운데", "보내기"], ["음성", "다시"], ["Esc", "취소"]); else if (findMode) hint(["가운데", "찾기"], ["음성", "다시"], ["Esc", "취소"]); else hint(["가운데", "닫기"], ["음성", "다시"]);
    }
  }
  if (pendingSend) {
    const left = Math.max(0, Math.ceil((pendingSend.at - Date.now()) / 1000)), u = el("div", "undo");
    u.appendChild(el("div", "ut", left + " · " + pendingSend.label));
    u.appendChild(el("div", "uh", "Esc 누르면 취소"));
    const bar = el("div", "ub"); bar.style.width = Math.max(0, (pendingSend.at - Date.now()) / UNDO_MS * 100) + "%"; u.appendChild(bar);
    scr.appendChild(u);
  }
  if (banner) { const b = el("div", "ban " + banner.state); b.appendChild(el("div", "k", ST[banner.state])); b.appendChild(el("div", "t", banner.title)); b.appendChild(el("div", "h", "가운데 = 열기 · Esc = 닫기")); scr.appendChild(b) }
  if (toastT && !pendingSend) scr.appendChild(el("div", "toast", toastT));
  if (sleeping) {
    const lk = el("div", "lock" + (Date.now() - sleepAt >= LOCK_DIM_MS ? " dim" : ""));
    lk.appendChild(el("div", "ldate", (d.getMonth() + 1) + "월 " + d.getDate() + "일 " + "일월화수목금토"[d.getDay()] + "요일"));
    lk.appendChild(el("div", "lclock", String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0")));
    lk.appendChild(el("div", "lhint", "아무 키나 눌러 열기")); lk.appendChild(el("div", "lbar")); scr.appendChild(lk);
  }
  leds();
}
function tabsBar(scr, view) {
  const T = tabNow(), bar = el("div", "tabs");
  TABS.forEach(t => { const b = el("div", "tb " + t.cls + (t === T ? " on" : "")), n = tabBadge(t); b.innerHTML = APPICON[t.k] || ""; b.dataset.t = t.t; b.title = t.n; if (n) b.appendChild(el("i", null, n > 99 ? "99" : String(n))); bar.appendChild(b) });
  scr.insertBefore(bar, view); view.style.top = "98px";
}
const FADE = 28;
function keepSel(box, so, base) {
  const last = box.lastElementChild, total = last ? last.offsetTop + last.offsetHeight : 0, vh = box.clientHeight || 566;
  if (so) { const y = so.offsetTop, h = so.offsetHeight, m = y + h < total - 4 ? FADE : base; box.scrollTop = y + h > vh - m ? y + h - vh + m : 0 }
  else box.scrollTop = 0;
  box.classList.toggle("ft", box.scrollTop > 2); box.classList.toggle("fb", box.scrollTop + vh < total - 2);
}
function settingsView(c, view, hint, inTab) {
  const sh = el("div", "sh"); sh.appendChild(el("div", "tt", "설정")); view.appendChild(sh);
  const ops = el("div", "ops");
  c.sel = Math.max(0, Math.min(c.sel || 0, SETTINGS.length - 1));
  SETTINGS.forEach((d, i) => {
    const editing = c.edit === d.key, o = el("div", "op set" + (i === c.sel ? " sel" : "") + (editing ? " edit" : ""));
    o.appendChild(el("span", "sl", d.label)); o.appendChild(el("span", "sv", d.action ? "›" : editing ? "‹ " + valText(d) + " ›" : valText(d))); ops.appendChild(o);
  });
  view.appendChild(ops); ops.style.top = sh.offsetHeight + "px";
  keepSel(ops, ops.querySelector(".op.sel"), 6);
  if (c.edit) hint(["위아래", "값 바꾸기"], ["가운데", "확정"], ["Esc", "취소"]);
  else if (inTab) hint(["위아래", "고르기"], ["좌우", "앱"], ["가운데", "바꾸기"]);
  else hint(["위아래", "고르기"], ["가운데", "바꾸기"], ["Esc", "뒤로"]);
}
function item(s, sel) {
  if (s.rec) return recItem(s.card, sel);
  if (s.usageItem) return usageItem(sel);
  if (s.pastItem) { const g = el("div", "it group past" + (sel ? " sel" : "")), r1 = el("div", "r1"); r1.appendChild(el("div", "tt", "지난 것")); r1.appendChild(el("div", "ag", s.n + "개 ›")); g.appendChild(r1); return g }
  if (s.allSeen) { const g = el("div", "it group allseen" + (sel ? " sel" : "")), r1 = el("div", "r1"); r1.appendChild(el("div", "tt", "모두 확인")); r1.appendChild(el("div", "ag", s.n + "개")); g.appendChild(r1);
    g.appendChild(el("div", "r2", "다 빠짐 · 3초 안 Esc = 취소")); return g }
  if (s.connItem && CONN.rekey) { const g = el("div", "it group conn" + (sel ? " sel" : "")), r1 = el("div", "r1");
    r1.appendChild(el("div", "tt", "다시 짝 맞추기")); r1.appendChild(el("div", "ag", "›")); g.appendChild(r1);
    g.appendChild(el("div", "r2", "PC 에서 짝 QR 띄우고 누르기 · 카메라")); return g }
  if (s.connItem) { const g = el("div", "it group conn" + (sel ? " sel" : "")), r1 = el("div", "r1"), sec = DEMO ? 12 : Math.max(10, Math.floor((Date.now() - lastOk) / 1000));
    r1.appendChild(el("div", "tt", "연결 끊김 · " + sec + "초째")); r1.appendChild(el("div", "ag", "›")); g.appendChild(r1);
    g.appendChild(el("div", "r2", (DEMO ? "폰 중계 찾는 중" : "다시 붙는 중") + "")); return g }
  if (s.meetItem) { const g = el("div", "it meet app a-mt" + (meet ? " on" : "") + (sel ? " sel" : "")), r1 = el("div", "r1");
    r1.appendChild(el("div", "tt", meet ? "● 회의 녹음 중" : "회의 녹음")); r1.appendChild(el("div", "ag", meet ? meetClock() : "›")); g.appendChild(r1);
    g.appendChild(el("div", "r2", meet ? "누르면 끝내기" : "누르면 이 기기로 녹음 시작 → 카드")); return g }
  if (s.inboxGroup) { const g = el("div", "it group app a-in" + (sel ? " sel" : "")), r1 = el("div", "r1"); r1.appendChild(el("div", "tt", "받은 일" + (s.n ? " · 새 " + s.n : ""))); r1.appendChild(el("div", "ag", "›")); g.appendChild(r1);
    g.appendChild(el("div", "r2", "톡 · 텔레 · 메일 → 세션에 원문")); return g }
  if (s.camItem) { const g = el("div", "it group app a-cam" + (sel ? " sel" : "")), r1 = el("div", "r1"); r1.appendChild(el("div", "tt", "카메라")); r1.appendChild(el("div", "ag", "›")); g.appendChild(r1);
    g.appendChild(el("div", "r2", "찍으면 갤러리에 쌓여요")); return g }
  if (s.galItem) { const g = el("div", "it group app a-cam" + (sel ? " sel" : "")), r1 = el("div", "r1"); r1.appendChild(el("div", "tt", "갤러리")); r1.appendChild(el("div", "ag", GAL.list.length ? GAL.list.length + "장" : "›")); g.appendChild(r1);
    g.appendChild(el("div", "r2", GAL.list.length ? "고르면 세션 · 폰 · 컴퓨터로 보내기" : "사진 없음")); return g }
  if (s.musItem) { const g = el("div", "it group app a-mu" + (sel ? " sel" : "")), r1 = el("div", "r1"); r1.appendChild(el("div", "tt", "음악")); r1.appendChild(el("div", "ag", MUS.list.length ? MUS.list.length + "곡 ›" : "›")); g.appendChild(r1);
    g.appendChild(el("div", "r2", musRowText())); return g }
  if (s.game) { const g = el("div", "it group app a-gm" + (sel ? " sel" : "")), r1 = el("div", "r1"); r1.appendChild(el("div", "tt", s.t)); r1.appendChild(el("div", "ag", "›")); g.appendChild(r1);
    g.appendChild(el("div", "r2", s.d)); return g }
  if (s.newSess) { const g = el("div", "it group newsess" + (sel ? " sel" : "")), r1 = el("div", "r1"); r1.appendChild(el("div", "tt", "＋ 새 세션")); r1.appendChild(el("div", "ag", "›")); g.appendChild(r1);
    g.appendChild(el("div", "r2", "할 일을 적으면 PC 에 새 세션")); return g }
  if (s.group || s.settings) { const g = el("div", "it group" + (sel ? " sel" : "")); const r1 = el("div", "r1"); r1.appendChild(el("div", "tt", s.settings ? "설정" : "다 된 세션 " + s.n + "개")); r1.appendChild(el("div", "ag", "›")); g.appendChild(r1); return g }
  const twins = all().filter(x => x.title === s.title), dup = twins.length > 1;
  const it = el("div", "it " + s.state + (sel ? " sel" : "") + (dup ? " dup" : "")), r1 = el("div", "r1"), tt = el("div", "tt", s.title);
  if (s.personal) tt.appendChild(el("span", "tag", "개인"));
  if (pins().includes(s.id)) tt.appendChild(el("span", "tag pin", "고정"));
  if (s.req && s.req.kind === "next" && (s.req.options || []).length) tt.appendChild(el("span", "tag go", "고르기 " + s.req.options.length));
  const ag = el("div", "ag", ageText(s.age)); if (unseen(s)) ag.prepend(el("span", "nd"));
  r1.appendChild(tt); r1.appendChild(ag); it.appendChild(r1);
  it.appendChild(el("div", "r2", line2(s))); return it;
}
function secOf(T, it) {
  if (it.connItem) return "~conn";
  if (!T) return "~";
  if (T.k === "claude") { if (it.newSess || it.group) return "~more"; if (pins().includes(it.id)) return "고정"; return it.state === "question" ? "답 기다림" : it.state === "done" ? "방금 끝남" : "진행 중" }
  if (T.k === "rec") return it.meetItem ? "~meet" : "녹음 카드";
  if (T.k === "game") return it.game ? "게임" : "~tools";
  return it.allSeen ? "~all" : it.pastItem ? "~past" : "새 " + T.n;
}
const IC_SVG = {
  phone: '<svg viewBox="0 0 36 36"><path d="M12.6 8.6c.7-.7 1.9-.6 2.4.3l2 3.4c.4.7.3 1.6-.3 2.2l-1.5 1.5a14 14 0 0 0 4.8 4.8l1.5-1.5c.6-.6 1.5-.7 2.2-.3l3.4 2c.9.5 1 1.7.3 2.4l-1.6 1.6c-1.2 1.2-3 1.6-4.6.9A22 22 0 0 1 10.1 14.8c-.7-1.6-.3-3.4.9-4.6z" fill="#fff"/></svg>',
  cam: '<svg viewBox="0 0 36 36"><path d="M9 13.5c0-1 .8-1.8 1.8-1.8h2.8l1.6-2.4h5.6l1.6 2.4h2.8c1 0 1.8.8 1.8 1.8v10.2c0 1-.8 1.8-1.8 1.8H10.8c-1 0-1.8-.8-1.8-1.8z" fill="#fff"/><circle cx="18" cy="18.4" r="4.2" fill="#8e8e93"/><circle cx="18" cy="18.4" r="2.6" fill="#fff"/></svg>',
  gal: '<svg viewBox="0 0 36 36"><rect x="8.5" y="10" width="19" height="16" rx="2.4" fill="#fff"/><path d="M10.5 24l5-6 3.4 4 2.4-2.8 4.2 4.8z" fill="#ff9500"/><circle cx="22.6" cy="14.4" r="1.8" fill="#ff9500"/></svg>',
  note: '<svg viewBox="0 0 36 36"><path d="M15 23.4V11.6l11-2.4v11.8" fill="none" stroke="#fff" stroke-width="2.4" stroke-linejoin="round"/><circle cx="12.6" cy="23.6" r="3" fill="#fff"/><circle cx="23.6" cy="21.2" r="3" fill="#fff"/></svg>',
};
function rowIcon(s) {
  const app = k => ["app", APPICON[k] || APPICON.rec];
  if (s.rec) { const k = s.card.kind; return k === "통화" ? ["call", IC_SVG.phone] : k === "톡" || k === "텔레" || k === "메일" ? app(k) : app("rec") }
  if (s.connItem) return ["q", "!"];
  if (s.meetItem) return app("rec");
  if (s.allSeen || s.group) return ["d", "✓"];
  if (s.pastItem) return ["m", "⋯"];
  if (s.camItem) return ["m", IC_SVG.cam];
  if (s.galItem) return ["gal", IC_SVG.gal];
  if (s.musItem) return ["mus", IC_SVG.note];
  if (s.game) return app("game");
  if (s.newSess) return ["n", "+"];
  if (s.settings) return app("set");
  return [{ question: "q", working: "w", stalled: "s", done: "d" }[s.state] || "m", s.state === "question" ? "?" : s.state === "done" ? "✓" : ""];
}
function decorate(g, s) {
  const [k, html] = rowIcon(s), ic = el("span", "ic " + k), bd = el("div", "bd");
  ic.innerHTML = html; while (g.firstChild) bd.appendChild(g.firstChild);
  const ag = bd.querySelector(".r1 > .ag"), nd = ag && ag.querySelector(".nd");
  if (nd) nd.remove();
  if (ag) ag.textContent = ag.textContent.replace(/\s*›\s*$/, "");
  g.appendChild(ic); g.appendChild(bd); if (ag) g.appendChild(ag); if (nd) g.prepend(nd);
  if (s.allSeen || s.meetItem) g.classList.add("nochev");
  if (s.newSess) bd.querySelector(".tt").textContent = "새 세션";
  if (FEAT && s.id && NOTIFY[s.id]) { const tt = bd.querySelector(".tt"); if (tt) { const b = el("span", "bell"); b.innerHTML = BELL_SVG; tt.appendChild(b) } }
}
function h1Rows(view, items, c, T, calm) {
  let sec = null, last = null;
  const title = () => { if (calm) { view.appendChild(calm); calm = null } };
  if (T && !(items[0] && items[0].usageItem)) { view.appendChild(el("div", "ltitle", T.n)); title() }
  items.forEach((s, i) => {
    const g = item(s, i === c.sel);
    if (s.usageItem) {
      g.classList.add("ltitle"); g.querySelector(".r1 > .tt").textContent = T ? T.n : "사용량";
      const ag = g.querySelector(".r1 > .ag"); if (ag && i !== c.sel) ag.textContent = "사용량 " + ag.textContent.replace(/\s*›\s*$/, "");
      view.appendChild(g); title(); sec = null; last = null; return;
    }
    const k = secOf(T, s);
    if (k !== sec) { if (last) last.classList.add("gl"); g.classList.add("g1"); view.appendChild(el("div", k[0] === "~" ? "sec gap" : "sec", k[0] === "~" ? null : k)); sec = k }
    decorate(g, s); view.appendChild(g); last = g;
  });
  if (last) last.classList.add("gl");
  title();
}
function pickItems(s, c) {
  const r = s.req, out = [];
  if (r.kind === "ask") {
    const q = r.questions[c.qi || 0];
    q.options.forEach((o, i) => out.push({ t: (q.multi ? (c.multi && c.multi.has(i) ? "☑ " : "☐ ") : "") + o.label, no: q.multi ? "" : String(i + 1), ds: o.desc, act: "opt", i }));
    if (q.multi) out.push({ t: "다 골랐어" + (c.multi && c.multi.size ? " (" + c.multi.size + ")" : ""), act: "multiDone", cls: "sub" });
  } else if (r.kind === "perm") {
    out.push({ t: "허용", act: "allow", cls: "allow" });
    if (r.always) out.push({ t: "항상 허용", ds: r.always + " · 다시 안 물어요", act: "always", cls: "allow" });
    out.push({ t: "거부", act: "deny", cls: "deny" });
  } else {
    const opts = (r.options || []).slice();
    if (s.state === "stalled" && !opts.includes("다시 해")) opts.unshift("다시 해");
    opts.forEach((o, i) => out.push({ t: o, no: String(i + 1), act: "text", text: o }));
  }
  return out;
}
function pickAct(s, c, it) {
  const r = s.req;
  if (it.act === "pc") return send(r, { pc: true }, "PC에서 답하면 돼");
  if (it.act === "allow" || it.act === "deny") return send(r, { behavior: it.act, always: false }, it.act === "allow" ? "허용함" : "거부함");
  if (it.act === "always") return send(r, { behavior: "allow", always: true }, "항상 허용함");
  if (it.act === "text" && it.text.trim() === "끝") return send(r, { pc: true }, "닫음");
  if (it.act === "text") return send(r, { text: it.text }, "보냄 · " + it.text);
  if (r.kind !== "ask") return;
  const q = r.questions[c.qi || 0];
  if (it.act === "opt" && q.multi) { c.multi = c.multi || new Set(); c.multi.has(it.i) ? c.multi.delete(it.i) : c.multi.add(it.i); tick(); draw(); return }
  if (it.act === "opt") return askNext(s, c, q.options[it.i].label);
  if (it.act === "multiDone") { if (!c.multi || !c.multi.size) { edge(); return } askNext(s, c, [...c.multi].sort((a, b) => a - b).map(i => q.options[i].label).join(", ")) }
}
function askNext(s, c, val) {
  const r = s.req, q = r.questions[c.qi || 0];
  c.answers = c.answers || {}; c.answers[q.q] = val;
  if ((c.qi || 0) + 1 < r.questions.length) { c.qi = (c.qi || 0) + 1; c.opt = 0; c.multi = null; tick(); draw(); return }
  send(r, { answers: c.answers }, "보냄 · " + Object.values(c.answers).join(" / "));
}
function send(r, body, msg) {
  const s = data && data.sessions.find(x => x.req && x.req.id === r.id);
  queueSend({ r, body: Object.assign({ id: r.id }, body), msg, sid: s ? s.id : null, now: !!body.pc });
}
async function newSession(text) {
  try {
    const r = await fetch("/api/new", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }) });
    const j = await r.json(); if (!j.ok) throw new Error(j.error || "안 열렸어요");
    const h = stack[0]; h.tab = TABS.findIndex(t => t.k === "claude"); h.key = null; h.sel = 0; stack = [h];
    beep([660, 990], 0.07, 0.14); hap("double"); toast("새 세션 여는 중"); setTimeout(poll, 5000);
  } catch (e) { edge(); toast(String((e && e.message) || "뇌에 못 보냈어요").slice(0, 28)) }
}
function stopSession(s) { queueSend({ stop: true, sid: s.id, msg: "멈추기 · " + s.title }) }
function queueSend(p) {
  if (pendingSend) flushSend();
  const m = p.msg.length > 30 ? p.msg.slice(0, 29) + "…" : p.msg;
  if (p.home) stack = [stack[0]];
  else if (!p.stop && !p.allSeen && !p.stay) {
    const Q = queue(), i = Q.findIndex(x => x.id === p.sid), next = Q.slice(i + 1).concat(Q.slice(0, Math.max(0, i))).find(x => x.id !== p.sid);
    stack = [stack[0]]; if (next) openSession(next.id);
  }
  if (p.now) { doSend(p); toast(m); draw(); return }
  pendingSend = Object.assign(p, { label: m.replace(/^보냄 · /, ""), at: Date.now() + UNDO_MS });
  clearTimeout(send.t); clearInterval(send.i);
  send.t = setTimeout(flushSend, UNDO_MS); send.i = setInterval(draw, 250);
  tick(); draw();
}
function flushSend() { const p = pendingSend; if (!p) return; pendingSend = null; clearTimeout(send.t); clearInterval(send.i); doSend(p) }
function cancelSend() {
  const p = pendingSend; pendingSend = null; clearTimeout(send.t); clearInterval(send.i); beep([392], 0.08, 0.12);
  if (p && (p.draft || p.dfix)) { stack = [stack[0]]; stack.push({ v: "draft", id: p.draft || p.dfix, sel: 0 }) }
  else if (p && p.rec) { stack = [stack[0]]; openRec(p.rec) }
  else if (p && p.sid && find(p.sid)) { stack = [stack[0]]; openSession(p.sid) }
  toast("취소함");
}
async function doSend(p) {
  let ok = false, err = "", how = "";
  try {
    const post = (u, b) => fetch(u, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b) });
    const res = p.stop ? await post("/api/stop", { id: p.sid })
              : p.tell ? await post("/api/tell", { sid: p.sid, text: p.text })
              : await post("/api/answer", p.body);
    const j = await res.json(); ok = !!j.ok; err = j.error || ""; how = j.how || "";
  } catch (e) { err = "뇌에 못 보냈어요" }
  if (!ok) { edge(); toast(err || "못 보냈어요"); return }
  beep([880, 1175], 0.06, 0.14); hap("tick");
  if (how === "queued") toast("차례 끝나면 들어가요");
  if (DEMO && p.draft && p.act === "send") toast("보냄 · 보기용이라 진짜로는 안 감");
  if (!DEMO) setTimeout(poll, 300); else draw();
}
function openSession(id) {
  const s = find(id); if (s) seen.add(qkey(s));
  const f = feeds[id]; if (f && f.feed && f.feed.length > 1) feeds[id] = Object.assign({}, f, { feed: f.feed.slice(0, 1), more: true });
  stack.push({ v: "read", id, scroll: 0, zone: "top", opt: -1, n: 1 });
  fetchFeed(id);
}
function matchNo(text) {
  const m = (text || "").trim().replace(/[.!?。]/g, "").match(/^(\d|일|이|삼|사)\s*번?$/);
  return m ? ({ "일": 1, "이": 2, "삼": 3, "사": 4 }[m[1]] || parseInt(m[1], 10)) : null;
}
function voiceTarget(c) {
  const s = c && c.id ? find(c.id) : null;
  return s && s.req && (s.req.kind === "next" || s.req.kind === "ask") ? s : null;
}
function fitTop(top) {
  const sum = top.querySelector(".sum"); if (!sum) return;
  const over = () => sum.scrollWidth > sum.clientWidth + 1;
  if (over()) { const w = sum.querySelector(".wk"); if (w) w.remove() }
  if (over()) { const u = top.querySelector(".ug"); if (u && u.lastChild && u.lastChild.nodeType === 3) u.lastChild.remove() }
}
function pins() { return Array.isArray(S.pins) ? S.pins : [] }
function togglePin(s) {
  const raw = (data && data.sessions) || [], live = new Set(raw.map(x => x.id));
  const on = !pins().includes(s.id), p = pins().filter(x => x !== s.id && live.has(x)); if (on) p.unshift(s.id);
  const drop = p.slice(5).map(id => (raw.find(x => x.id === id) || {}).title).filter(Boolean);
  setSetting("pins", p.slice(0, 5)); beep([on ? 880 : 523], 0.05, 0.12); hap("tick");
  toast(!on ? "고정 풀었어요" : drop.length ? "5개까지 · 「" + drop[0].slice(0, 8) + "」 고정 풀림" : "고정 · 맨 위에 둠");
}
function padSide(d) { const c = cur(); if (c.v === "pdf" && !game) { if (input()) return; pdfMove(c, d, 0); return } if (c.v === "cam" && !game) { if (input()) return; camSide(c, d); return } if (c.v === "photo" && !game) { if (input()) return; photoStep(c, d); return } if (c.v === "gal" && !game) { if (input()) return; roll(d); return } if (c.v === "music" && !game) { if (input()) return; musPad(d); return } if (stack.length > 1 && !game) { if (input()) return; edge(); return } side(d) }
function toast(t) { toastT = t; draw(); clearTimeout(toast.t); toast.t = setTimeout(() => { toastT = null; draw() }, 1500) }
function leds() {
  const A = data ? data.sessions : [], has = st => A.some(s => s.state === st);
  const set = (i, cls) => { const h = $("h" + i); if (h) h.className = "abs hole led" + (cls ? " " + cls : "") };
  const P = pins().map(id => A.find(s => s.id === id)).filter(Boolean).slice(0, 3);
  [1, 2, 3].forEach(i => { const p = P[i - 1]; set(i, !p ? "" : p.state === "question" ? "c-q" : p.state === "stalled" ? "c-st" : p.state === "working" ? "c-wk" : unseen(p) ? "c-dn" : "") });
  const l = l1Led(), k = $("kL1");
  if (k) { k.className = "abs" + (l.mode !== "off" ? " " + l.mode : "") + (k.dataset.down ? " down" : ""); k.style.setProperty("--l1c", l.color || "#fff"); k.dataset.led = l.mode + (l.color ? " " + l.color : "") }
}
function tabNews(t) {
  if (t.k === "claude") return all().filter(s => s.state === "question" && !seen.has(qkey(s))).length;
  if (t.k === "rec") return recs().filter(r => !r.card.inbox && r.card.status === "ready" && !seen.has(r.id)).length;
  return inboxAll().filter(r => r.card.kind === t.k && r.card.new && !seen.has(r.id)).length;
}
function l1Led() {
  const mu = MUSE.led(); if (mu) return mu;
  if (meet) return { mode: "breathe", color: TABS.find(t => t.k === "rec").led };
  const C = TABS.filter(t => t.k !== "claude" && t.led && (tabNews(t) || (FEAT && drafts(t.k).length))).map(t => t.led);
  return C.length ? { mode: "blink", color: C[Math.floor(Date.now() / 2000) % C.length] } : { mode: "off" };
}
let audio = null;
function beep(tones, len = 0.16, vol = 0.22) {
  if (!audio || !S.sound) return;
  tones.forEach((hz, i) => { const o = audio.createOscillator(), g = audio.createGain(), t0 = audio.currentTime + i * (len + 0.02);
    o.frequency.value = hz; g.gain.setValueAtTime(0.0001, t0); g.gain.exponentialRampToValueAtTime(vol, t0 + 0.008); g.gain.exponentialRampToValueAtTime(0.0001, t0 + len);
    o.connect(g).connect(audio.destination); o.start(t0); o.stop(t0 + len + 0.01) });
}
const HAP = {
  dir:      { drv: 26, vib: [5] },
  click:    { drv: 1,  vib: [14] },
  tick:     { drv: 24, vib: [9] },
  double:   { drv: 10, vib: [12, 70, 12] },
  triple:   { drv: 12, vib: [12, 70, 12, 70, 12] },
  soft:     { drv: 7,  vib: [7] },
  rampUp:   { drv: 82, vib: [6, 50, 12, 40, 22, 30, 40] },
  rampDown: { drv: 70, vib: [40, 30, 22, 40, 12, 50, 6] },
  long:     { drv: 15, vib: [600] },
};
const HAP_GAIN = [0, 0.6, 1, 1.5];
let inRoll = false, lastHap = null;
function hap(name) {
  const h = HAP[name], g = HAP_GAIN[S.haptic == null ? 2 : S.haptic] || 0;
  if (!h || !g || (name === "dir" && S.hapWheel === false)) return;
  lastHap = { name, drv: h.drv, level: S.haptic, t: Date.now() };
  if (navigator.vibrate) { try { navigator.vibrate(h.vib.map((ms, i) => i % 2 ? ms : Math.max(4, Math.round(ms * g)))) } catch (e) {} return }
  if (IOS_HAP) iosHap(h.vib);
}
const IOS_HAP = !navigator.vibrate && (/iP(hone|ad|od)/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1));
let iosSw = null, iosQ = null, iosNow = false, iosDown = false;
function iosTap() {
  try {
    if (!iosSw) {
      iosSw = document.createElement("label"); iosSw.setAttribute("aria-hidden", "true");
      iosSw.style.cssText = "position:fixed;left:0;top:0;width:1px;height:1px;opacity:.01;overflow:hidden;pointer-events:none;z-index:-1";
      const i = document.createElement("input"); i.type = "checkbox"; i.setAttribute("switch", ""); i.tabIndex = -1; iosSw.appendChild(i); document.body.appendChild(iosSw);
      [iosSw, i].forEach(n => n.addEventListener("click", e => e.stopPropagation()));
    }
    iosSw.click(); iosTap.n = (iosTap.n || 0) + 1;
    const a = document.activeElement; if (a && a.tagName === "INPUT" && iosSw.contains(a)) a.blur();
  } catch (e) {}
}
function iosHap(vib) {
  const on = vib.filter((_, i) => i % 2 === 0).length, gap = vib[1] || 70;
  const play = () => { iosTap(); for (let k = 1; k < Math.min(on, 4); k++) setTimeout(iosTap, k * (gap + 20)) };
  if (iosNow) play(); else if (iosDown) iosQ = play; else play();
}
if (IOS_HAP) {
  const down = () => { iosDown = true };
  document.addEventListener("pointerdown", down, { capture: true, passive: true }); document.addEventListener("touchstart", down, { capture: true, passive: true });
  const up = () => { iosDown = false; iosNow = true; if (iosQ) { const f = iosQ; iosQ = null; f() } setTimeout(() => { iosNow = false }, 0) };
  document.addEventListener("touchend", up, { capture: true, passive: true });
  document.addEventListener("pointerup", up, { capture: true, passive: true });
}
function tick() { beep([2600], 0.010, 0.05); hap(inRoll ? "dir" : "click") }
function edge() { beep([700], 0.03, 0.06); hap("soft") }
function alertFor(s) {
  const last = alerted.get(s.id);
  if (last && last.state === s.state && Date.now() - last.t < 10 * 60 * 1000) return;
  const busy = Date.now() - lastRoll;
  if (busy < 1500) { clearTimeout(alertFor.t); alertFor.t = setTimeout(() => alertFor(s), 1600 - busy); return }
  alerted.set(s.id, { state: s.state, t: Date.now() });
  if (s.state === "done") { beep([523], 0.09, 0.16); hap("double") }
  else { beep(s.state === "stalled" ? [330, 262, 330] : [660, 880, 660], 0.2, 0.22); hap("triple") }
  wakeScreen(); draw();
}
function input() { lastInput = Date.now(); document.body.classList.remove("dim"); if (sleeping) { sleeping = false; draw(); return true } return false }
function roll(d) { inRoll = true; try { roll0(d) } finally { inRoll = false } }
function roll0(d) {
  if (input()) return;
  lastRoll = Date.now();
  if (MUSE.here() && MUSE.roll(d)) return;
  const c = curS();
  if (c.v === "help") { stack.pop(); draw(); return }
  if (PANEL.includes(c.v)) { const n = panelOps(c).length, s2 = Math.max(0, Math.min(n - 1, (c.sel || 0) + d)); if (!n || s2 === (c.sel || 0)) { edge(); return } c.sel = s2; c.armed = false; tick(); draw(); return }
  if (c.v === "pdf") { pdfMove(c, 0, d); return }
  if (c.v === "new") { if (!c.text) { edge(); return } const s2 = Math.max(0, Math.min(1, (c.sel || 0) + d)); if (s2 === c.sel) { edge(); return } c.sel = s2; tick(); draw(); return }
  if (c.v === "cam") {
    if (c.qr) { const n = qrItems(c.qr).length, s2 = Math.max(0, Math.min(n - 1, (c.sel || 0) + d)); if (s2 === (c.sel || 0)) { edge(); return } c.sel = s2; tick(); draw(); return }
    camZoom(c, -d); return;
  }
  if (c.v === "photo") {
    if (!c.menu) { if (d > 0) { c.menu = true; c.sel = 0; c.armed = false; tick(); draw() } else edge(); return }
    const n = photoItems(c).length, s2 = (c.sel || 0) + d;
    if (s2 < 0) { c.menu = false; c.armed = false; tick(); draw(); return }
    if (s2 >= n) { edge(); return } c.sel = s2; c.armed = false; tick(); draw(); return;
  }
  if (c.v === "gal" || c.v === "gsend" || c.v === "gmulti") {
    const n = c.v === "gal" ? GAL.list.length : c.v === "gsend" ? sessItems().length : multiItems(c).length, s2 = Math.max(0, Math.min(n - 1, (c.sel || 0) + d));
    if (!n || s2 === c.sel) { edge(); return } c.sel = s2; c.armed = false; tick(); draw(); return;
  }
  if (c.v === "usage") { edge(); return }
  if (c.v === "music") { musRoll(c, d); return }
  if (c.v === "att") {
    if (!c.res || c.res.kind !== "text") { edge(); return }
    const s2 = Math.max(0, Math.min(c.max || 0, (c.scroll || 0) + d * 100)); if (s2 === (c.scroll || 0)) { edge(); return } c.scroll = s2; tick(); draw(); return;
  }
  if (c.v === "settings" && c.edit) {
    const dd = SETTINGS.find(x => x.key === c.edit), i = dd.opts.findIndex(o => o[0] === S[dd.key]), j = Math.max(0, Math.min(dd.opts.length - 1, i + d));
    if (j === i) { edge(); return }
    S[dd.key] = dd.opts[j][0]; layout(); tick(); draw(); return;
  }
  if (c.v === "home" || c.v === "done" || c.v === "found" || c.v === "inbox") {
    const items = listItems(c), n = items.length; if (!n) return;
    anchor(c, items);
    const s2 = Math.max(0, Math.min(n - 1, c.sel + d)); if (s2 === c.sel) { edge(); return } c.sel = s2; c.key = itemKey(items[s2]); tick(); draw();
  } else if (c.v === "read" || c.v === "rec") {
    c.armed = false;
    const n = (c.optPos || []).length, H = c.viewH || 500, isRead = c.v === "read";
    const seen1 = i => { const p = c.optPos[i]; return p && p[0] >= (c.scroll || 0) - 2 && p[0] + p[1] <= (c.scroll || 0) + H + 2 };
    c.zone = c.zone || "top";
    if (d > 0) {
      if (c.zone === "top" && n && (c.two && isRead ? (c.scroll || 0) >= (c.max || 0) - 2 : seen1(0))) { c.zone = "opts"; c.opt = 0; c.mode = "free"; tick(); draw(); return }
      if (c.zone === "opts") { if (c.opt < n - 1) { c.opt++; tick(); draw(); return } if (isRead) { edge(); return } c.zone = "old"; c.opt = -1 }
    } else {
      if (c.zone === "opts") { if (c.opt > 0) { c.opt--; tick(); draw(); return } c.zone = "top"; c.opt = -1 }
      else if (c.zone === "old" && n && seen1(n - 1)) { c.zone = "opts"; c.opt = n - 1; tick(); draw(); return }
    }
    const s2 = Math.max(0, Math.min(c.max || 0, (c.scroll || 0) + d * 100));
    if (s2 === (c.scroll || 0)) { if (isRead && d < 0) { loadOlder(c); return } edge(); draw(); return }
    c.scroll = s2;
    if (isRead) { const s = find(c.id); c.mode = s && s.state === "working" && s2 >= (c.max || 0) - 2 ? "follow" : "free" }
    tick(); draw();
  } else if (c.v === "saves") {
    const s2 = Math.max(0, Math.min(saveItems(c).length - 1, (c.sel || 0) + d)); if (s2 === c.sel) { edge(); return } c.sel = s2; tick(); draw();
  } else if (c.v === "settings") {
    const s2 = Math.max(0, Math.min(SETTINGS.length - 1, (c.sel || 0) + d)); if (s2 === c.sel) { edge(); return } c.sel = s2; tick(); draw();
  } else if (c.v === "lst") {
    const n = (lstSpec(c).rows || []).length, s2 = Math.max(0, Math.min(n - 1, (c.sel || 0) + d)); if (s2 === c.sel) { edge(); return } c.sel = s2; c.armed = false; tick(); draw();
  }
}
function settingAct(c) {
  const d = SETTINGS[c.sel || 0]; if (!d) return;
  if (d.action) { tick(); d.action(); return }
  if (c.edit) { setSetting(c.edit, S[c.edit]); c.edit = null; beep([880], 0.05, 0.12); draw(); return }
  if (d.opts.length >= 3) { c.edit = d.key; c.orig = S[d.key]; tick(); draw(); return }
  const i = d.opts.findIndex(o => o[0] === S[d.key]), v = d.opts[(i + 1) % d.opts.length][0];
  setSetting(d.key, v); tick();
}
function listItems(c) { return c.v === "home" ? homeItems() : c.v === "done" ? doneList() : c.v === "inbox" ? (c.kind ? pastList(c.kind) : inboxAll()) : (c.ids || []).map(find).filter(Boolean) }
function goHome() { if (pendingSend) flushSend(); recLeave(); stack = [stack[0]]; beep([523, 392], 0.06, 0.12); draw() }
function side(d) {
  if (input()) return;
  const c = cur();
  if (c.v === "voice" || c.v === "meet" || (curS().v === "settings" && curS().edit)) { edge(); return }
  recLeave();
  const h = stack[0], n = TABS.length, from = h.tab || 0, to = (from + d + n) % n;
  h.keys = h.keys || {}; h.keys[from] = h.key;
  h.tab = to; h.key = h.keys[to] != null ? h.keys[to] : null; h.sel = 0;
  if (TABS[to].k === "game") loadGames();
  beep([2600], 0.010, 0.05); hap((d > 0 && to === 0) || (d < 0 && to === n - 1) ? "double" : "tick");
  stack = [h]; draw();
}
const l1 = { down: false };
function click() {
  if (input()) return;
  if (MUSE.here() && MUSE.click()) return;
  const c = curS();
  if (c.v === "help") { stack.pop(); draw(); return }
  if (c.v === "pdf") { pdfZoom(c); return }
  if (PANEL.includes(c.v)) { panelAct(c); return }
  if (c.v === "home" || c.v === "done" || c.v === "found" || c.v === "inbox") {
    const items = listItems(c); anchor(c, items);
    const it = items[c.sel]; if (!it) return;
    if (it.draft) { stack.push({ v: "draft", id: it.draft, sel: 0 }); tick(); draw(); return }
    if (it.kaRead) { stack.push({ v: "rooms", sel: 0 }); tick(); draw(); return }
    if (it.connItem) { edge(); toast("뇌에 다시 붙는 중"); return }
    if (it.usageItem) { stack.push({ v: "usage" }); tick(); draw(); return }
    if (it.allSeen) { queueSend({ allSeen: it.kind, msg: "모두 확인 · " + it.n + "개" }); return }
    if (it.pastItem) { stack.push({ v: "inbox", kind: it.kind, sel: 0 }); tick(); draw(); return }
    if (it.camItem) { camOpen(); return }
    if (it.galItem) { galView(); return }
    if (it.musItem) { musOpen(); return }
    if (it.game) { if (it.game.startsWith("rom:")) { stack.push({ v: "saves", rom: it.game.slice(4), sel: 0 }); loadGames(); tick(); draw() } else gameStart(it.game); return }
    if (it.settings) stack.push({ v: "settings", sel: 0 }); else if (it.newSess) { txtOpen(null); return } else if (it.inboxGroup) stack.push({ v: "inbox", sel: 0 }); else if (it.group) stack.push({ v: "done", sel: 0 }); else if (it.rec) openRec(it.card.id); else if (it.meetItem) { if (meet) stack.push({ v: "meet" }); else { meetStart(); return } } else openSession(it.id); tick(); draw();
  } else if (c.v === "saves") {
    const it = saveItems(c)[c.sel || 0]; if (it) gameStart("rom:" + c.rom, it.slot, it.x);
  } else if (c.v === "music") {
    musClick(c);
  } else if (c.v === "cam") {
    camShoot(c);
  } else if (c.v === "gal") {
    const ph = GAL.list[c.sel || 0]; if (!ph) { edge(); return }
    if (c.multi) { c.multi.has(ph.id) ? c.multi.delete(ph.id) : c.multi.add(ph.id); tick(); draw(); return }
    stack.push({ v: "photo", id: ph.id, sel: 0 }); tick(); draw();
  } else if (c.v === "photo") {
    if (!c.menu) { c.menu = true; c.sel = 0; tick(); draw(); return }
    const it = photoItems(c)[c.sel || 0]; if (it) photoAct(c, it);
  } else if (c.v === "gsend") {
    const it = sessItems()[c.sel || 0]; if (it) (c.qr ? qrSendSess : photoSendSess)(c, it);
  } else if (c.v === "gmulti") {
    const it = multiItems(c)[c.sel || 0]; if (!it || c.sending) return;
    if (it.act === "clear") { stack.pop(); const g = cur(); if (g.v === "gal") g.multi = null; tick(); draw(); return }
    multiSend(c, it.act);
  } else if (c.v === "usage") {
    edge();
  } else if (c.v === "att") {
    if (!c.res || c.res.kind !== "text" || (c.scroll || 0) >= (c.max || 0)) { edge(); return }
    c.scroll = Math.min(c.max, (c.scroll || 0) + Math.round((c.viewH || 500) * 0.8)); tick(); draw();
  } else if (c.v === "new") {
    if (!c.text) { edge(); return }
    if ((c.sel || 0) === 0) newSession(c.text); else { stack.pop(); tick(); draw() }
  } else if (c.v === "lst") {
    const r = (lstSpec(c).rows || [])[c.sel || 0]; if (r && r.act) r.act();
  } else if (c.v === "settings") {
    settingAct(c);
  } else if (c.v === "read") {
    const s = find(c.id);
    if (c.zone === "opts" && s) { const it = readItems(s, c)[c.opt]; if (!it) return;
      if (it.act === "file") { stack.push({ v: "file", sid: s.id, fi: it.fi, sel: 0 }); tick(); draw(); return }
      if (it.act === "notify") { stack.push({ v: "notify", sid: s.id, sel: Math.max(0, NOTIFY_OPTS.indexOf(NOTIFY[s.id] || "")) }); tick(); draw(); return }
      if (s.req) pickAct(s, c, it); else stallAct(s, it); return }
    if ((c.scroll || 0) >= (c.max || 0)) { edge(); return }
    c.scroll = Math.min(c.max, (c.scroll || 0) + Math.round((c.viewH || 500) * 0.8)); c.mode = s && s.state === "working" && c.scroll >= c.max - 2 ? "follow" : "free"; tick(); draw();
  } else if (c.v === "meet") {
    stack.pop(); meetStop(); return;
  } else if (c.v === "rec") {
    const card = findRec(c.id), its = card ? recItems(card) : [];
    if (c.zone === "opts" && its[c.opt]) { recAct(card, its[c.opt]); return }
    if ((c.scroll || 0) >= (c.max || 0)) { edge(); return }
    c.scroll = Math.min(c.max, (c.scroll || 0) + Math.round((c.viewH || 500) * 0.8)); tick(); draw();
  } else if (c.v === "voice" && c.phase === "said") {
    stack.pop(); draw();
  }
}
function hold() {
  if (input()) return;
  const c = cur();
  if (c.v === "home") {
    const its = homeItems(); anchor(c, its); const it = its[c.sel];
    if (tabNow().k === "claude" && it && it.state && it.title != null) { togglePin(it); return }
    const to = TABS.findIndex(t => t.k === "set"), from = stack[0].tab || 0; if (to !== from) side(to - from); beep([523, 659], 0.06, 0.12)
  }
  else if (c.v === "gal") {
    const ph = GAL.list[c.sel || 0]; if (!ph) { edge(); return }
    if (!c.multi) { c.multi = new Set([ph.id]); tick(); draw(); return }
    if (!c.multi.size) { edge(); toast("먼저 사진을 골라 줘"); return }
    stack.push({ v: "gmulti", ids: [...c.multi], sel: 0 }); tick(); draw();
  }
  else if (c.v === "read") {
    const s = find(c.id);
    if (s && s.state === "working" && !s.stopping) stopSession(s);
    else if (s && (c.optPos || []).length) { c.zone = "opts"; c.opt = Math.max(0, readItems(s, c).findIndex(it => !it.file)); tick(); draw() }
    else { c.mode = "anchor"; c.zone = "top"; c.opt = -1; tick(); draw() }
  }
  else if (c.v === "rec") { if ((c.optPos || []).length) { c.zone = "opts"; c.opt = 0 } else { c.scroll = 0; c.zone = "top" } tick(); draw() }
  else if (c.v === "music") musLong(c);
  else edge();
}
function sendSpoken(s, text) {
  const r = s.req, no = matchNo(text);
  if (r.kind === "next") {
    const o = no && (r.options || [])[no - 1];
    if (o && o.trim() === "끝") return send(r, { pc: true }, "닫음");
    return send(r, { text: o || text }, "보냄 · " + (o || text));
  }
  const pk = cur().v === "read" && cur().id === s.id ? cur() : { qi: 0, answers: {} };
  const q = r.questions[pk.qi || 0], lab = no && !q.multi && q.options[no - 1] ? q.options[no - 1].label : null;
  askNext(s, pk, lab || text);
}
function findSessions(text) {
  const words = text.replace(/[.,!?]/g, " ").split(/\s+/).filter(w => w.length >= 2);
  const hits = all().filter(s => words.some(w => s.title.replace(/\s/g, "").includes(w.replace(/\s/g, ""))));
  if (!hits.length) { edge(); toast("「" + text.slice(0, 12) + "」 세션 없음"); return }
  if (hits.length === 1) { openSession(hits[0].id); tick(); draw(); return }
  stack.push({ v: "found", ids: hits.map(s => s.id), q: text.slice(0, 14), sel: 0 }); tick(); draw();
}
function esc() {
  if (input()) return;
  if (pendingSend) { cancelSend(); return }
  const c = curS();
  if (c.v === "help") { stack.pop(); draw(); return }
  if (c.v === "pdf" && c.z > 1) { c.z = 1; c.x = 0; c.y = 0; beep([392], 0.06, 0.1); draw(); return }
  if (c.v === "settings" && c.edit) { S[c.edit] = c.orig; c.edit = null; layout(); beep([392], 0.06, 0.1); draw(); return }
  if (c.v === "voice") { voiceCancel = true; stack.pop(); draw(); return }
  if (c.v === "gal" && c.multi) { c.multi = null; beep([392], 0.06, 0.1); draw(); return }
  if (c.v === "photo" && c.menu) { c.menu = false; c.armed = false; draw(); return }
  if (c.v === "music" && c.armed) { c.armed = false; beep([392], 0.06, 0.1); draw(); return }
  if (c.v === "cam" && c.qr && c.qr.kind === "pair") { c.qr = null; draw(); qrLoop(c); return }
  if (c.v === "cam" && c.qr) { c.qrLast = c.qr.text; c.qr = null; draw(); qrLoop(c); return }
  if (c.v === "rec") recLeave();
  if (stack.length > 1) { stack.pop(); draw(); return }
  sleeping = true; sleepAt = Date.now(); draw(); clearTimeout(esc.dimT); esc.dimT = setTimeout(draw, LOCK_DIM_MS + 50);
}
(function padInput() {
  const p = $("pad"), LOCAL = { R: "U", D: "R", L: "D", U: "L" };
  let dir = null, t1 = null, t2 = null, rep = null, held = false;
  p.addEventListener("contextmenu", e => e.preventDefault());
  const clear = () => { clearTimeout(t1); clearTimeout(t2); clearTimeout(rep); t1 = t2 = rep = null };
  p.addEventListener("pointerdown", e => {
    e.preventDefault(); if (dir) return; try { p.setPointerCapture(e.pointerId) } catch (x) {}
    const r = p.getBoundingClientRect(), dx = e.clientX - (r.left + r.width / 2), dy = e.clientY - (r.top + r.height / 2);
    dir = Math.hypot(dx, dy) < r.width / 2 * 0.4 ? "C" : Math.abs(dx) > Math.abs(dy) ? (dx > 0 ? "R" : "L") : (dy > 0 ? "D" : "U");
    p.dataset.dir = dir === "C" || !(game || land) ? dir : LOCAL[dir]; held = false; const woke = sleeping;
    beep([1600], 0.008, 0.04);
    if (game) { if (dir === "C") { game.exitAt = Date.now() + GAME_MENU_MS; t2 = setTimeout(() => { held = true; if (game) gameMenu() }, GAME_MENU_MS) } else gpad(dir, true); return }
    if (dir === "C") { t1 = setTimeout(() => { held = true; hold() }, 600); return }
    if (dir === "L" || dir === "R") { padSide(dir === "R" ? 1 : -1); return }
    const d = dir === "D" ? 1 : -1; roll(d);
    if (!woke) rep = setTimeout(function again() { if (!dir) return; roll(d); rep = setTimeout(again, S.repeatMs || 130) }, 400);
  });
  const end = e => {
    if (!dir) return; const was = dir, cut = e && e.type === "pointercancel"; dir = null; delete p.dataset.dir; clear();
    if (game) { if (was === "C") { if (cut && game.exitAt && !held) game.flash = { t: "누름이 끊겼어요 (브라우저)", until: Date.now() + 2000 }; game.exitAt = 0; if (game.menu && !held && !cut) menuAct(game) } else gpad(was, false); return }
    if (was === "C" && !held && !cut) click();
  };
  p.addEventListener("pointerup", end); p.addEventListener("pointercancel", end);
  p.addEventListener("wheel", e => { e.preventDefault(); if (game || !e.deltaY || Math.abs(e.deltaX) > Math.abs(e.deltaY)) return; roll(e.deltaY > 0 ? 1 : -1) }, { passive: false });
})();
["l1a", "l1b"].forEach(id => {
  const h = $(id);
  h.addEventListener("pointerdown", e => { e.preventDefault(); try { h.setPointerCapture(e.pointerId) } catch (x) {} beep([1500], 0.012, 0.06); l1Down() });
  h.addEventListener("pointerup", l1Up); h.addEventListener("pointercancel", l1Up);
});
const GKEY = { ArrowUp: "U", ArrowDown: "D", ArrowLeft: "L", ArrowRight: "R", x: "A", X: "A", z: "B", Z: "B", Enter: "START", Shift: "SELECT" };
addEventListener("keydown", e => {
  if (game) { if ((e.key === "l" || e.key === "L") && !e.repeat) { gameSpeed(); return } const b = GKEY[e.key]; if (b) { e.preventDefault(); if (!e.repeat) gpad(b, true) } else if (e.key === "Escape" && !e.repeat) { if (!game.menu) gameMenu(); else if (!game.menu.busy) menuClose(game) } return }
  if (e.key === "l" || e.key === "L") { if (!e.repeat) l1Down(); return }
  if (e.repeat) return;
  if (e.key === "ArrowDown") roll(1); else if (e.key === "ArrowUp") roll(-1); else if (e.key === "ArrowRight") padSide(1); else if (e.key === "ArrowLeft") padSide(-1); else if (e.key === "Enter") click(); else if (e.key === "Escape") esc(); else if (e.key === "h") hold(); else if (e.key === "Home") { input(); goHome() }
});
addEventListener("keyup", e => { if (game) { const b = GKEY[e.key]; if (b) gpad(b, false); return } if (e.key === "l" || e.key === "L") l1Up() });
function keyInput(id, down, up, hd, hu) {
  const k = $(id), gb = id === "kEsc" ? "A" : "B", gl = id === "kEsc" ? "START" : "SELECT"; let woke = false, g = false, gt = null;
  k.addEventListener("contextmenu", e => e.preventDefault());
  k.addEventListener("pointerdown", e => { e.preventDefault(); try { k.setPointerCapture(e.pointerId) } catch (x) {} k.classList.add("down");
    if (game) { g = true; gpad(gb, true); clearTimeout(gt); gt = setTimeout(() => { const G = game; if (!G || ["U", "D", "L", "R"].some(d => G.keys[d])) return; gpad(gb, false); beep([1200, 1500], 0.03, 0.06); hap("tick"); gtap(gl) }, GAME_LONG_MS); return }
    g = false; beep([1800], 0.012, 0.06); woke = sleeping; if (!woke && hd) hap(hd); down && down() });
  const u = () => { if (!k.classList.contains("down")) return; k.classList.remove("down"); clearTimeout(gt); if (g) { g = false; gpad(gb, false); return } if (!woke && hu) hap(hu); up && up() };
  k.addEventListener("pointerup", u); k.addEventListener("pointercancel", u);
}
["pad", "kEsc", "kVoice", "l1a", "l1b"].forEach(id => { const n = $(id); if (n) n.addEventListener("touchstart", e => e.preventDefault(), { passive: false }) });
(function escKey() {
  let t = null, held = false;
  keyInput("kVoice", () => { held = false; clearTimeout(t); t = setTimeout(() => { held = true; input(); goHome() }, 600) },
                   () => { clearTimeout(t); if (!held) esc() }, "soft");
})();
let game = null, land = false, jit = [0, 0], devScale = 1;
function devXf() { $("dev").style.transform = `translate(${jit[0]}px, ${jit[1]}px)` + (game || land ? ` rotate(90deg) scale(${devScale})` : "") }
const LAND_MS = 1000, SIDE_W = 248;
function twoCol(c) { return land && !game && c.v === "read" }
function toggleLand() {
  land = !land; hap("double"); beep(land ? [660, 880] : [880, 660], 0.05, 0.08); layout(); draw(); toast(land ? "가로 · 바로 길게 = 세로" : "세로");
}
let romList = [], EMU = null, emuCv = null, emuBoot = null, emuRom = null;
let meet = null;
let rec = null, voiceHeld = false, voiceCancel = false;
(function goKey() {
  let t = null, held = false;
  keyInput("kEsc", () => { held = false; clearTimeout(t); t = setTimeout(() => { held = true; if (!input()) toggleLand() }, LAND_MS) },
                   () => { clearTimeout(t); if (!held) jumpNext() }, "click");
})();
function waitList() {
  const T = k => TABS.findIndex(t => t.k === k), out = [];
  queue().forEach(s => out.push({ key: s.id, tab: T("claude"), t: s.title, go: () => openSession(s.id) }));
  all().filter(s => s.state === "stalled" && !acked.has(qkey(s))).forEach(s => out.push({ key: s.id, tab: T("claude"), t: s.title, go: () => openSession(s.id) }));
  if (FEAT) drafts().forEach(d => out.push({ key: "#draft:" + d.id, tab: T(DRAFT_APP[d.src]), t: "보낼 준비 · " + d.room, go: () => stack.push({ v: "draft", id: d.id, sel: 0 }) }));
  inboxAll().filter(r => r.card.new).forEach(r => out.push({ key: "rec:" + r.card.id, tab: T(r.card.kind), t: r.card.kind + " · " + (r.card.room || r.card.who || ""), go: () => openRec(r.card.id) }));
  recs().filter(r => !r.card.inbox && r.card.status === "ready" && !seen.has(r.card.id)).forEach(r => out.push({ key: "rec:" + r.card.id, tab: T("rec"), t: r.card.title || r.card.who || "녹음", go: () => openRec(r.card.id) }));
  const u = new Set(); return out.filter(x => x.tab >= 0 && !u.has(x.key) && u.add(x.key));
}
function jumpNext() {
  if (input()) return;
  const L = waitList(); if (!L.length) { edge(); toast("기다리는 것 없음"); return }
  const i = L.findIndex(x => x.key === jumpNext.last), x = L[(i + 1) % L.length]; jumpNext.last = x.key;
  stack = [{ v: "home", sel: 0, tab: x.tab, key: x.key }]; x.go(); tick(); draw();
  toast((L.indexOf(x) + 1) + "/" + L.length + " · " + x.t);
}
async function poll() {
  try {
    let d;
    if (DEMO) d = data || demoData();
    else { const on = !sleeping && !document.body.classList.contains("dim") && document.visibilityState === "visible" ? 1 : 0;
           const r = await fetch("/api/state?dev=1&on=" + on + "&idle=" + Math.round((Date.now() - lastInput) / 1000), { cache: "no-store" }); if (!r.ok) throw 0; d = await r.json() }
    lastOk = Date.now(); trackSess(d);
    if (!DEMO && d.phone != null) { const a = $("phoneLink"); if (a) a.textContent = "받은 사진" + (d.phone ? " " + d.phone : "") }
    if (prev && prev.v !== d.v) {
      const before = new Map(prev.sessions.map(s => [s.id, s.state])), rank = { question: 3, stalled: 2, done: 1 };
      let pick = null; for (const s of d.sessions) { const w = before.get(s.id); if (w && w !== s.state && rank[s.state] && (!pick || rank[s.state] > rank[pick.state])) pick = s }
      const pr = new Set((prev.recs || []).filter(c => c.status === "ready").map(c => c.id)), newRec = (d.recs || []).some(c => c.status === "ready" && !pr.has(c.id));
      data = d; prev = d; lastChange = Date.now();
      if (FEAT) d.sessions.forEach(s => { const k = NOTIFY[s.id], w = before.get(s.id); if (k && w && w !== "done" && s.state === "done") { delete NOTIFY[s.id]; notifySave(); if (k === "dev") { beep([660, 880, 1175], 0.09, 0.2); hap("double"); wakeScreen(); toast("끝남 · " + s.title) } } });
      if (newRec && S.alerts !== "off") { beep([523, 784], 0.1, 0.18); hap("double"); wakeScreen() }
      if (pick && S.alerts !== "off" && !(S.alerts === "important" && pick.state === "done")) { alertFor(pick); return }
    }
    if (!prev) lastChange = Date.now();
    prev = d; data = d; usageAlert(); if (cur().v !== "voice") draw(); else leds();
    if (cur().v === "read" && (poll.n = (poll.n || 0) + 1) % 2 === 0) fetchFeed(cur().id);
  } catch (e) { if (data && cur().v !== "voice") draw() }
  document.body.classList.toggle("dim", S.dimMin > 0 && Date.now() - Math.max(lastInput, lastChange) > S.dimMin * 60 * 1000);
}
function wakeScreen() { sleeping = false; lastInput = Date.now(); document.body.classList.remove("dim") }
let wl = null;
async function keepAwake() { try { if ("wakeLock" in navigator && document.visibilityState === "visible") wl = await navigator.wakeLock.request("screen") } catch (e) {} }
setInterval(() => { jit = [Math.round(Math.random() * 4 - 2), Math.round(Math.random() * 4 - 2)]; devXf() }, 60000);
document.addEventListener("visibilitychange", () => {
  const g = game, emuOn = g && g.emu && EMU && !g.status;
  if (document.visibilityState === "visible") { keepAwake(); poll(); if (emuOn && !g.menu) try { EMU.resumeGame() } catch (e) {} }
  else if (emuOn) { emuAll(true); g.keys = {}; try { EMU.pauseGame() } catch (e) {} emuSave(g, true) }
});
$("start").addEventListener("click", () => {
  $("start").style.display = "none";
  try { audio = new (window.AudioContext || window.webkitAudioContext)(); audio.resume() } catch (e) {}
  keepAwake();
  pushSetup(false);
  try { if (!localStorage.getItem("helpSeen")) { localStorage.setItem("helpSeen", "1"); stack.push({ v: "help" }); draw() } } catch (e) {}
});
function openCal() { $("cal").style.display = "flex"; const k0 = kNow(); $("cr").value = k0; showCal(k0) }
function showCal(k) { document.documentElement.style.setProperty("--k", k); place($("card"), 0, 0, 53.98, 85.60); Object.assign($("card").style, { position: "relative", left: "auto", top: "auto" }); $("cv").textContent = (k * 25.4 * devicePixelRatio).toFixed(0) + " ppi 로 계산 중" }
$("cr").addEventListener("input", e => showCal(parseFloat(e.target.value)));
$("cm").onclick = () => { $("cr").value = (parseFloat($("cr").value) - 0.01).toFixed(2); showCal(parseFloat($("cr").value)) };
$("cp").onclick = () => { $("cr").value = (parseFloat($("cr").value) + 0.01).toFixed(2); showCal(parseFloat($("cr").value)) };
$("co").onclick = () => { K = parseFloat($("cr").value); try { localStorage.setItem("pxPerMm", K) } catch (e) {} $("cal").style.display = "none"; layout(); draw() };
$("cc").onclick = () => { $("cal").style.display = "none"; layout(); draw() };
$("calopen").onclick = e => { e.preventDefault(); openCal() };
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
