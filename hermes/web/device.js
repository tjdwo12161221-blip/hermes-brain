// tools/build_device.py 로 만든 파일, 손으로 고치지 말 것 · 시안 sha256 8248d4a56e56
"use strict";
const BRAIN_API = ["/api/state", "/api/session", "/api/settings", "/api/tell", "/api/new", "/api/stop", "/api/answer", "/api/voice", "/api/photo", "/api/meet/start", "/api/meet/chunk", "/api/meet/stop", "/api/meet/live", "/api/bell", "/api/phrases", "/api/pc/key", "/api/rec", "/api/games", "/api/games/rom", "/api/games/file", "/api/view", "/api/view/page", "/api/pc/sessions", "/api/pc/pick", "/api/push", "/api/push/sub", "/api/push/off", "/api/push/test", "/api/push/pin", "/api/push/login", "/api/outbox/cancel", "/api/cut", "/api/msgs", "/api/msgs/seen", "/api/msgs/hand", "/api/drafts/send", "/api/drafts/drop", "/api/recs/hand", "/api/gal/hand", "/api/callhide"];
const fetchRaw = window.fetch.bind(window);
function lockLine(on) { document.body.classList.toggle("locked", on); const p = document.getElementById("locked"); if (!p) return; p.hidden = !on; if (on && !p.querySelector(".pinf")) pinForm(p) }
// 1.4.12 홈 화면 앱 = 사파리 쿠키를 안 이어받음 → 로그인된 화면 「알림」 의 일회용 숫자 8 자리를 여기 넣고 들어감
function pinForm(p) {
  const f = document.createElement("form"), i = document.createElement("input"), b = document.createElement("button"), t = document.createElement("small");
  f.className = "pinf"; f.noValidate = true; i.inputMode = "numeric"; i.autocomplete = "one-time-code"; i.maxLength = 9; i.placeholder = "로그인 숫자 8 자리"; i.setAttribute("aria-label", i.placeholder);
  // 1.6.12: 어디서 열었나에 맞춘 안내 (이 PC = 명령 한 줄 · 폰 = 폰 QR)
  const how = document.createElement("div"), pc = /^(127\.0\.0\.1|localhost)$/.test(location.hostname), ios = /iP(hone|ad|od)/.test(navigator.userAgent); how.className = "pinh";
  how.append(pc ? "PowerShell 을 열고 아래 한 줄을 붙여 넣어 주세요" : "PC 웹앱에서 「폰에서 열기」 를 누르고 QR 을 찍어 주세요");
  if (pc) { const c = document.createElement("code"); c.textContent = "~\\hermes-brain\\bin\\hermes.exe open"; how.append(c) }
  b.type = "submit"; b.textContent = "들어가기";
  const bad = /[?&]pin=bad/.test(location.search); if (bad) t.className = "bad";
  t.textContent = bad ? "숫자가 틀렸거나 지났어요. 새로 받아 주세요" : ios ? "숫자는 로그인된 사파리 화면 → 알림 → 「앱 로그인 숫자 받기」" : "알림을 켜 둔 폰이면 「폰 알림으로 들어가기」 를 눌러 숫자를 받아요";
  const pb = document.createElement("button"); pb.type = "button"; pb.className = "pinp"; pb.textContent = "폰 알림으로 들어가기";
  pb.addEventListener("click", async () => {        // 1.4.27: 알림을 켠 폰에 로그인 알림 → 누르면 바로 들어감
    pb.disabled = true; setTimeout(() => { pb.disabled = false }, 20000);
    try {
      const r = await fetchRaw("/api/push/login", { method: "POST", headers: { "X-Hermes-Web": "1" } }), j = await r.json().catch(() => ({}));   // 날 fetch: 200 이 잠금 화면을 걷지 않게
      t.className = j.ok ? "" : "bad"; t.textContent = j.ok ? "폰 알림을 눌러 주세요 (숫자를 넣어도 돼요 · 3 분)" : (j.error || "못 보냈어요");
    } catch (e) { t.className = "bad"; t.textContent = "PC 에 못 붙었어요" }
  });
  f.append(i, b, pb, t);
  f.addEventListener("submit", e => { e.preventDefault(); const k = i.value.replace(/\D/g, ""); if (k.length === 8) location.href = "/open?k=" + k + "&to=device"; else { t.className = "bad"; t.textContent = "숫자 8 자리를 다 넣어 주세요"; i.focus() } });
  p.append(how, f);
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
const DEMO = false, FEAT = false;
const SETTINGS = [
  { key: "zoom", label: "글자 크기", opts: [[0.65, "아주 작게"], [0.75, "더 작게"], [0.85, "작게"], [1, "보통"], [1.15, "크게"], [1.3, "아주 크게"]], def: 1 },
  { key: "repeatMs", label: "길게 누름 반복", opts: [[80, "빠르게"], [130, "보통"], [200, "느리게"]], def: 130 },
  { key: "alerts", label: "알림 소리", opts: [["all", "전부"], ["important", "질문 · 멈춤만"], ["off", "끔"]], def: "all" },
  { key: "sound", label: "소리", opts: [[true, "켬"], [false, "끔"]], def: true },
  { key: "haptic", label: "진동", opts: [[0, "끔"], [1, "약하게"], [2, "보통"], [3, "세게"]], def: 2 },
  { key: "hapWheel", label: "방향 누름 톡", opts: [[true, "켬"], [false, "끔"]], def: true },
  { key: "hapCh", label: "채널 진동", opts: [[true, "켬"], [false, "끔"]], def: true },          // 1.5 세션마다 다른 진동 (ch 1~4)
  { key: "_calls", label: "숨긴 통화 상대", action: () => { stack.push({ v: "lst", k: "calls", sel: 0 }); draw() } },   // 1.6.26
  { key: "dimMin", label: "화면 어둡게", opts: [[10, "10분 뒤"], [30, "30분 뒤"], [0, "안 함"]], def: 10 },
  { key: "theme", label: "화면 모드", opts: [["light", "밝은"], ["dark", "어두운"]], def: "light" },            // 1.6.26 잠금 · 충전 중 화면도 이 값
  { key: "board", label: "충전 중 상태판", opts: [[true, "켬"], [false, "끔"]], def: true },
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
const demoData = none, demoKaRead = none, usageWant = none;
const PHR = { items: null, last: "", busy: false, loading: false };   // 자주 쓰는 말 (1.4.25)
const QUIET = { list: [], vib: 0 }, QUIET_VIB_MS = 30000;            // 회의 중 조용 (1.4.25)
const BOARD = { manual: false, shown: false }, BOARD_IDLE_MS = 30000; // 충전 중 상태판 (1.4.25)
// 1.6 텔레 · 메일 (받은 말) · 보낼 준비 (답장) · 넘기기 · 연결 표시
const SB_H = 22;                                                     // 상태줄 높이 (px)
const MSGT = { tg: { k: "tg", t: "TG", n: "텔레", cls: "a-tg" }, mail: { k: "mail", t: "ML", n: "메일", cls: "a-ml" } };
const MSG = { list: {}, v: {}, busy: {}, err: {}, at: {}, pick: new Map(), sum: null, mv: null };   // pick = 넘기려고 고른 받은 말 (id → 원래 id)
const DRS = { ids: null };                                            // 본 보낼 준비 id (처음 본 것 = 기준, 새 것만 진동)
const RPICK = new Set(), XH = { on: null };                           // 고른 녹음 · 길게 눌러 확정 (세션 칸 밖)
const LINK = { ok: false, lost: false, bat: false, chg: false };      // 뇌 연결 · 배터리 (가상 기기 = navigator.getBattery)
const musOpen = none, musView = none, musRoll = none, musClick = none, musLong = none, musPad = none;
const qrLoop = none, multiSend = none, qrSendSess = none, panelAct = none;
const qrItems = nothing, multiItems = nothing, panelOps = nothing;
const ugColor = () => "", ugNow = none, resetText = () => "", ringSvg = () => "";
const imgEl = blank, avatar = blank, chatFeed = blank, mailHead = blank, qrMock = blank;
const HV = { v2: true, last: {}, jump: null, aik: "", order: (() => { try { const o = JSON.parse(localStorage.getItem("hermesTabOrder") || "[]"); return Array.isArray(o) ? o.filter(x => typeof x === "string").slice(0, 200) : [] } catch (e) { return [] } })(), st: {} };
const HV_AIK = { claude: ["C", "#d97757"], gemini: ["G", "#ffffff"] };
const HV_LOGO = { claude: "data:image/png;base64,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", gemini: "data:image/png;base64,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" };
function hvKind(id) { const s = data ? find(id) : null; return String((s && s.agent) || String(id || "").split(":")[0]) }
function hvAi(id) { const k = hvKind(id); return Object.keys(HV_AIK).includes(k) ? k : "x" }
function hvMark(id) { return (hvKind(id).charAt(0) || "?").toUpperCase() }
function hvLogoEl(T, cls) {
  if (HV_LOGO[T.ai]) { const im = document.createElement("img"); im.alt = ""; im.src = HV_LOGO[T.ai]; if (cls) im.className = cls; return im }
  return el("b", cls || null, T.mark || "?");
}
const TABS = [
  { k: "rec", t: "RC", n: "녹음", cls: "a-mt" },
  { k: "game", t: "GM", n: "게임", cls: "a-gm" },
  { k: "cam", t: "CM", n: "카메라", cls: "a-cam" },
  { k: "gal", t: "GL", n: "갤러리", cls: "a-cam" },
  { k: "set", t: "ST", n: "설정", cls: "a-st" },
];
function hvPill(T) {
  try {
    if (MSGT[T.k]) { if (!msgOn().includes(T.k)) return "연결 전"; const n = msgNew(T.k), d = draftsOf(T.k).length; return d ? "보낼 준비 " + d : n ? "새 " + n : (MSG.list[T.k] || []).length + "건" }
    if (T.k === "rec") return meet ? "녹음 중" : recs().filter(r => !r.card.inbox).length + "건";
    if (T.k === "game") return tabItems(T).filter(x => x.game).length + "개";
    if (T.k === "cam") return camStream ? "켜짐" : "꺼짐";
    if (T.k === "gal") return GAL.ok || GAL.list.length ? GAL.list.length + "장" : "";   // 들어가기 전 = 아직 모름
    if (T.k === "set") return data && Date.now() - lastOk < 10000 ? "연결됨" : "끊김";
  } catch (e) {}
  return "";
}
function hvUnseen(sid) { const s = sid ? find(sid) : null; return s && unseen(s) ? 1 : 0 }
function hvSessDot(sid) {                            // 화면 아래 점: w = 일하는 중 · q = 물음 · u = 안 본 새 답
  const s = sid ? find(sid) : null; if (!s) return "";
  return s.state === "working" ? "w" : s.state === "question" ? "q" : unseen(s) ? "u" : "";
}
function hvAiSync() {
  if (!data) return;
  const L = all(), ids = L.map(s => s.id);
  L.forEach(s => {
    const was = HV.st[s.id]; HV.st[s.id] = s.state;
    if (was === "working" && (s.state === "done" || s.state === "question") && (sleeping || !MUSE.here() || tabNow().sid !== s.id)) HV.jump = s.id;
  });
  HV.order = HV.order.concat(ids.filter(id => !HV.order.includes(id))).slice(-200);   // 1.4.18 잠깐 빠진 세션도 자리 기억 (빼면 돌아올 때 맨 끝으로 가서 순서가 바뀜)
  const isQ = id => find(id).state === "question" ? 0 : 1;
  const vis = HV.order.filter(id => ids.includes(id)).sort((a, b) => isQ(a) - isQ(b));   // 1.6.2 물어보는 세션이 맨 앞 (답하면 제자리로)
  const mon = msgOn(), k = JSON.stringify([vis.map(id => [id, find(id).title]), mon]);
  if (k !== HV.aik) {
    const first = !HV.aik; HV.aik = k;
    try { localStorage.setItem("hermesTabOrder", JSON.stringify(HV.order)) } catch (e) {}   // 1.4.16 다시 열어도 같은 탭 순서 (새 세션 = 끝)
    const h = stack[0], cur0 = TABS[h.tab || 0], lm = HV.last.muse != null ? TABS[HV.last.muse] : null, la = HV.last.app != null ? TABS[HV.last.app] : null;
    const by = new Map(TABS.filter(t => t.sid).map(t => [t.sid, t])), apps = TABS.filter(t => t.k !== "muse").filter(t => !MSGT[t.k]);
    const mid = vis.map(id => {
      const t = by.get(id) || { k: "muse", sid: id, ai: hvAi(id), mark: hvMark(id), cls: "a-mu" };
      t.n = String(find(id).title || "세션").slice(0, 16); t.t = t.n; return t;
    });
    TABS.length = 0; TABS.push(...mid, ...mon.map(x => MSGT[x]), ...apps);
    TABS.splice(TABS.length - 1, 0, ...Object.keys(MSGT).filter(x => !mon.includes(x)).map(x => MSGT[x]));   // 1.6.1 연결 전 = 설정 바로 앞에 (누르면 연결 화면)
    const fix = T => { const i = T ? TABS.indexOf(T) : -1; return i < 0 ? null : i };
    let i = fix(cur0);
    if (first && stack.length === 1 && cur0 === apps[0]) i = 0;
    if (i == null) { h.tab = 0; h.key = null; h.sel = 0; stack = [h] } else h.tab = i;
    HV.last.muse = fix(lm); HV.last.app = fix(la); h.keys = {};
  }
}
function hvTell(sid, text, spoken) {
  const s = find(sid);
  if (!s) { edge(); toast("세션이 목록에서 빠짐"); return { ok: false, error: "gone" } }
  const O = spoken ? MUSE.opts(s) : null, no = O ? matchNo(text) : null, o = no ? O.list[no - 1] : null;
  if (o && (o.act === "text" || (o.act === "opt" && !/^[☐☑]/.test(o.t)))) { MUSE.pick(s, o, false, true); return { ok: true } }
  if (s.req && s.req.kind === "perm") { edge(); toast("허락 요청에 먼저 답해 줘"); return { ok: false, error: "perm" } }
  if (s.req && s.req.kind === "ask" && MUSE.opts(s)) { edge(); toast("질문에 먼저 답해 줘 (선택지)"); return { ok: false, error: "perm" } }
  MUSE.sent(); queueSend({ tell: true, sid: s.id, text, stay: true, typed: !spoken, said: !!spoken, msg: "보냄 · " + text });
  return { ok: true };
}
async function camShoot(c) {
  if (c.err || !camStream || !camVid.videoWidth) { edge(); return }
  if (c.busy) return;
  const cv = camFrame(c, 1600);
  beep([1800, 1200], 0.03, 0.12); hap("click"); c.flash = Date.now() + 250; draw(); setTimeout(() => { if (cur() === c) draw() }, 300);
  const ph = await galAdd(cv); if (!ph) { sendFail(); toast("못 찍었어요", 2); return }
  c.shots = (c.shots || 0) + 1; toast("갤러리에 저장 · " + GAL.list.length + "장", 1);
}
function photoItems(c) {
  return [{ t: "세션으로 보내기", act: "sess" }, { t: c.armed ? "한 번 더 누르면 지움" : "지우기", act: "del", cls: "sub" + (c.armed ? " warn" : "") }];
}
function sessItems(c) {                              // c = 세션 고르기 화면: 연 때의 줄을 그대로 씀 (고르는 사이 차례가 바뀌어도 고른 세션으로) · 다섯 + 「더 보기」 (1.6.15)
  if (c && c.its) return c.its;
  const A = all();                                   // 01/02 물음이 열린 세션도 보임 (회색 줄, sessAsks)
  const L = A.filter(x => x.state !== "done").concat(A.filter(x => x.state === "done")).map((x, i) => ({ t: x.title, no: String(i + 1), sid: x.id }));
  const R = L.length <= 6 || (c && c.all) ? L : L.slice(0, 5).concat([{ t: "더 보기 · " + (L.length - 5) + "개", act: "more", cls: "sub" }]);
  if (c && data) c.its = R; return R;
}
function sessAsks(sid) { const s = find(sid); return !!(s && s.req && (s.req.kind === "ask" || s.req.kind === "perm")) }   // 물음이 열림 = 말을 못 넣음
const ANSWER1 = "답을 먼저 해 주세요";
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
  } catch (e) { c.sending = false; sendFail(); toast(photoErr(e)) }
}
async function fetchRec(cid) {
  try { const r = await fetch("/api/rec?id=" + encodeURIComponent(cid), { cache: "no-store" }); if (r.ok) { recDetail[cid] = await r.json(); if (cur().v === "rec" && cur().id === cid) draw() } } catch (e) {}
}
// 1.6.26 통화 상대 숨기기 (펌웨어 A_HIDE · V_CALLS): 이름만 PC 로 보냄, 목록에서 빼는 것은 PC. 상태에 hidden_calls 가 없으면 (옛 PC 앱) 줄도 없음
function callsHid() { const L = data && data.hidden_calls; return Array.isArray(L) ? L : [] }
function callHid(c) { return !!c && c.kind === "통화" && !!c.who && callsHid().includes(c.who) }
function hideItems(c) {
  if (c.kind !== "통화" || !c.who || !data || !Array.isArray(data.hidden_calls)) return [];
  const f = cur(), on = f.v === "rec" && f.armed;
  return [{ t: on ? "한 번 더 누르면 「" + c.who + "」 통화 숨김" : "이 사람 통화 숨기기", act: "hide", cls: "sub" + (on ? " warn" : "") }];
}
async function callHide(name, on) {                  // 답을 안 기다리고 먼저 바꿈. 안 되면 다음 상태가 PC 값으로 되돌림 (data 를 새로 만듦 = prev 는 그대로)
  data = Object.assign({}, data, { hidden_calls: callsHid().filter(x => x !== name).concat(on ? [name] : []) });
  if (on) { data.recs = (data.recs || []).filter(c => !callHid(c)); [...RPICK].forEach(id => { if (!findRec(id)) RPICK.delete(id) }) }
  beep([523], 0.06); hap("tick"); toast(on ? "그 사람 통화는 안 보여요" : "「" + name + "」 통화 다시 보여요");
  try {
    const r = await fetch("/api/callhide", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name, on }), signal: AbortSignal.timeout(10000) });
    const j = await r.json().catch(() => ({})); if (!j.ok) throw j.error || "못 바꿨어요";
  } catch (e) { sendFail(); toast(typeof e === "string" ? e : "PC 에 못 붙었어요", 2) }
  poll();
}
function recItems(c) {
  if (c.inbox) return [];
  const H = hideItems(c);
  if (c.status === "ready") { const pk = RPICK.has(String(c.id)), n = recPicked().filter(id => id !== String(c.id)).length;
    return [{ t: "세션에 넘기기" + (n ? " · 고른 것 " + (n + 1) + " 개" : ""), act: "hand" }, { t: pk ? "☑ 같이 넘기기에 넣음" : "☐ 같이 넘기기에 넣기", act: "pick", cls: "sub" }, { t: "그냥 둬", act: "done", cls: "sub" }].concat(H) }
  if (c.status === "failed") return [{ t: "다시 해 보기", act: "retry" }, { t: "그냥 둬", act: "done", cls: "sub" }].concat(H);
  return [];
}
function recAct(c, it) {
  if (it.act === "hand") { const ids = recPicked().filter(id => id !== String(c.id)).concat([String(c.id)]); handOpen("recs", ids, "녹음 " + ids.length + " 개"); return }
  if (it.act === "pick") { recPick(c.id); return }
  const v = cur();
  if (it.act === "hide") { if (v.v === "rec" && !v.armed) { v.armed = true; tick(); draw(); return } stack = [stack[0]]; callHide(c.who, true); return }
  if (v.v === "rec") v.acted = true;
  if (it.act === "send") { const s = find(it.sid); return queueSend({ rec: c.id, act: "send", sid: it.sid, home: true, msg: "녹음 → " + (s ? s.title : "세션") }) }
  if (it.act === "retry") return queueSend({ rec: c.id, act: "retry", now: true, home: true, msg: "다시 받아 적는 중" });
  queueSend({ rec: c.id, act: "done", home: true, msg: "녹음 카드 치움" });
}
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
    const r = await fetch("/api/view?sid=" + encodeURIComponent(c.sid) + "&path=" + encodeURIComponent(c.path) + "&fit=phone", { cache: "no-store" });   // 기기 화면은 늘 좁음 → HTML 은 폰 폭 종이로
    code = r.status; j = await r.json().catch(() => null);
  } catch (e) {}
  if (code === 200 && j && j.id && Array.isArray(j.pages) && j.pages.length) Object.assign(c, { st: "ok", id: String(j.id), pages: j.pages, name: j.name || c.name, kind: j.kind || c.kind });
  else Object.assign(c, { st: "err", err: DOC_ERR[code] || (code < 0 ? "PC 에 못 붙음" : "못 열었어요"), why: String((j && j.error) || "") });
  if (cur() === c) draw(); hdNotify();
}
const DOC_WS = [360, 720, 1080, 1440, 2160], DOC_MAXPX = 3 * 2160 * 2160;   // 뇌 viewer.py WIDTHS · MAX_PX 와 같게
function docW(c) {                                                // 화면에 실제로 그려지는 화소 (축소 · 화소 배율) 에 맞춘 너비
  const s = $("scr"), k = (s && s.offsetWidth ? s.getBoundingClientRect().width / s.offsetWidth : 1) * Math.min(3, window.devicePixelRatio || 1);
  const pg = c.pages[c.p] || {}, n = (c.vw || 360) * c.z * k, ok = DOC_WS.filter(w => w * w * (+pg.h || 1) / (+pg.w || 1) <= DOC_MAXPX), L = ok.length ? ok : [360];
  return L.find(w => w >= n) || L[L.length - 1];
}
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
  [c.p + 1, c.p - 1].forEach(q => { if (q >= 0 && q < n) docImg(c, q, w) });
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
  if (nx === c.x && ny === c.y) { c.nb = (c.nb || 0) + 1; edge(); return }
  c.x = nx; c.y = ny; tick(); draw();
}
function pdfZoom(c, ax, ay) {
  if (c.st !== "ok") { edge(); return }
  const z2 = c.z === 1 ? 2 : 1, r = z2 / c.z, vw = c.vw || 360, vh = c.vh || 500, oy = c.PH < vh ? (vh - c.PH) / 2 : 0;
  const px = ax == null ? 0 : ax, py = ay == null ? 0 : ay;   // 1.4.18 키로 확대 = 보던 쪽의 왼쪽 위 기준 (가운데 기준이면 빈 곳만 보임)
  c.x = z2 === 1 ? 0 : (c.x + px) * r - px; c.y = (c.y - oy + py) * r - py; c.z = z2; tick(); draw();
}
const MUSE = (() => {
  const PURPLE = "#af52de", GREEN = "#34c759", ORANGE = "#ff9f0a", RED = "#ff3b30", BLUE = "#0a84ff", FEED_N = 3;
  const M = { off: 0, osid: undefined, osel: 0, fsel: -1, fkey: "", open: {}, sig: {}, at: {}, busy: {}, sent: {}, ask: null, n: {}, akey: "", ain: 0, aend: false, bsel: false };
  // 긴 답 = 앞부분만 (접힘). 휠로 답을 하나씩 고르고 (akey) 가운데 = 펼치기 · 접기, 펼친 답이 화면보다 길면 휠이 그 안을 내림 (ain)
  const akeyOf = (s, t) => s.id + ":" + t.a.length + ":" + t.a.slice(0, 24);
  const longs = (s, L) => s ? L.filter(t => t.a && isLong(t.a)).map(t => akeyOf(s, t)) : [];
  const here = () => !game && stack.length === 1 && stack[0].v === "home" && tabNow().k === "muse";
  const sess = () => { const T = tabNow(); return T && T.k === "muse" && T.sid ? find(T.sid) || null : null };
  const isLong = a => a.length > 90 || a.split("\n").length > 3;
  const plain = t => String(t || "").replace(/\*\*|__|`/g, "").replace(/^#{1,6}\s+/gm, "").trim();
  const SUM_RE = /^[ \t>*_-]*▸\s*요약\s*[:：][ \t]*(.+?)[ \t]*$/gm;
  // 요약 줄이 없는 긴 답 (다른 AI · 옛 답) = 뼈대: 첫 문장 + 굵은 글씨 (없으면 목록 첫머리) 최대 5 개. 2 개 안 되면 null (지금처럼 앞 4 줄)
  function skel(raw) {
    const L = String(raw || "").split("\n").map(x => x.trim()).filter(x => x && !/^```|^▸/.test(x));
    const cut = (x, n) => { x = plain(x).replace(/\s+/g, " ").replace(/[.:]$/, ""); return x.length > n ? x.slice(0, n - 1) + "…" : x };
    const p0 = L.find(x => !/^(#|[-*•]\s|\d+[.)]\s|>|\|)/.test(x)) || "";
    const s0 = (plain(p0).match(/^.+?[.!?](?=\s|$)/) || [plain(p0)])[0];
    const bold = [...String(raw || "").matchAll(/\*\*([^*\n]{2,60})\*\*/g)].map(m => m[1]).filter(x => !/^▸/.test(x));
    const items = L.filter(x => /^([-*•]|\d+[.)])\s+/.test(x)).map(x => x.replace(/^([-*•]|\d+[.)])\s+/, ""));
    const pts = (bold.length >= 2 ? bold : items).map(x => cut(x, 24)).filter((x, i, A) => x && A.indexOf(x) === i).slice(0, 5);
    return pts.length >= 2 ? { k: "줄임", t: cut(s0, 70), pts } : null;
  }
  function stateText(s) {
    if (!data) return ["PC 에 붙는 중", ORANGE];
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
      const r = await fetch("/api/session?id=" + encodeURIComponent(id) + "&n=" + (M.n[id] || FEED_N), { cache: "no-store" });
      if (r.ok) feeds[id] = await r.json();
    } catch (e) {}
    M.at[id] = Date.now(); M.busy[id] = false;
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
    const r = s.req, nx = !!r && r.kind !== "perm" && r.kind !== "ask" && (r.options || []).length > 0 && !isSent(r);
    return F.slice().reverse().map((t, i, all) => {
      const its = (t.items || []).filter(x => x && x.t), fin = its.filter(x => x.final), mid = its.filter(x => !x.final);
      const raw = fin.map(x => x.t).join("\n\n");
      let a = plain(raw);
      if (nx || i < all.length - 1) a = a.replace(/^[ \t]*▸\s*다음\s*[:：][^\n]*\n?/gm, "").replace(/\s+$/, "");   // 아래 선택지와 같은 줄 · 지난 답의 다음 줄 → 숨김 (작은 화면)
      a = a.replace(DOC_RX, p => p.split(/[\\/]/).pop());       // 1.4.20 본문 속 파일 경로 = 이름만 (작은 화면에 경로가 열 줄 가까이 됨 · 열기는 아래 파일 줄이 전체 경로로)
      const sm = [...a.matchAll(SUM_RE)].pop(), sum = sm ? sm[1].trim() : "";   // 「▸ 요약:」 줄 = 접힌 자리에 (답 글에선 뺌)
      if (sm) a = a.replace(SUM_RE, "").replace(/\n{3,}/g, "\n\n").trim();
      return { me: plain(t.me), a, raw, sum, mid: mid.length ? plain(mid[mid.length - 1].t) : "", fl: Array.isArray(t.files) ? t.files : [] };   // fl = 1.4.20 앱이 보낸 파일
    });
  }
  function line(raw) {                                            // 답 한 줄 (잠금 화면 카드): 「▸ 요약:」 줄 (맨 끝 것) → 없으면 첫 글줄
    const a = plain(raw).replace(/^[ \t]*▸\s*다음\s*[:：][^\n]*\n?/gm, "").replace(DOC_RX, p => p.split(/[\\/]/).pop()), sm = [...a.matchAll(SUM_RE)].pop();
    return sm ? sm[1].trim() : (a.split("\n").find(x => x.trim()) || "").trim();
  }
  function files(s) {
    const L = turns(s), e = L[L.length - 1], F = e && (e.raw || e.fl.length) ? docFiles([e.raw].concat(e.fl).join("\n")) : [], k = (s ? s.id : "") + "|" + F.map(f => f.path).join("|");
    if (M.fkey !== k) { M.fkey = k; M.fsel = -1 }
    if (M.fsel >= F.length) M.fsel = F.length - 1;
    return F;
  }
  function opts(s) {
    const r = s && s.req; if (!r || isSent(r)) return null;
    if (r.kind === "perm") return { head: r.danger ? "위험 · 해도 돼?" : "해도 돼?", danger: !!r.danger, list: [{ t: "허용", act: "allow" }].concat(r.always ? [{ t: "항상 허용 · " + r.always, act: "always" }] : [], [{ t: "거부", act: "deny" }]) };
    if (r.kind === "ask") {
      const A = askOf(r); if (!A) return null;
      const n = r.questions.length;
      if (A.review) {                                              // 1.5 연달아 온 질문: 다 고른 뒤 「고른 답」 한 화면 → 줄 = 고치기 · 보내기 = 길게
        const list = r.questions.map((q, j) => ({ t: String(q.header || q.q || "질문 " + (j + 1)) + " · " + (A.ans[q.q] || ""), act: "edit", qi: j }));
        list.push({ t: "보내기", act: "sendAll" });
        return { head: "고른 답", review: true, q: "고른 답 " + n + " 개", tag: "", qn: "", list, go: "고치기" };
      }
      const q = r.questions[A.qi]; if (!q || !(q.options || []).length) return null;
      const last = A.qi + 1 >= n;
      const list = q.options.map((o, i) => ({ t: (q.multi ? (A.multi.has(i) ? "☑ " : "☐ ") : "") + String(o.label), ds: String(o.desc || ""), act: "opt", i }));
      if (q.multi) list.push({ t: "다 골랐어" + (A.multi.size ? " (" + A.multi.size + ")" : ""), act: "multiDone" });
      list.push({ t: "다시 쉽게 물어봐", act: "again" });          // 1.5 되묻기 (기기 화면만 · 옆 칸 칩엔 없음)
      return { head: (q.header || q.q || "질문") + (n > 1 ? " · " + (A.qi + 1) + "/" + n : ""), desc: q.header && q.q !== q.header ? String(q.q || "") : "",
               q: String(q.q || q.header || ""), qn: n > 1 ? (A.qi + 1) + "/" + n : "", tag: String(q.header || ""), multi: !!q.multi,
               list, go: q.multi ? "고르기" : last ? "보내기" : "다음" };
    }
    const L = r.options || [];
    return L.length ? { head: "다음 할 일 · 길게 = 보냄", list: L.map(t => ({ t: String(t), act: "text" })) } : null;
  }
  function askOf(r) {
    if (!Array.isArray(r.questions) || !r.questions.length) return null;
    if (!M.ask || M.ask.rid !== r.id) M.ask = { rid: r.id, qi: 0, ans: {}, multi: new Set(), pk: {}, review: false };
    return M.ask;
  }
  // 1.5 누르면 바로 보내는 줄 (= 길게 눌러 확정 대상). 질문이 여럿이면 보기 고르기는 다음 질문 · 「고른 답」 으로 넘어갈 뿐
  function sends(s, it) {
    const r = s && s.req; if (!r || !it) return false;
    if (["allow", "always", "deny", "text", "again", "sendAll"].includes(it.act)) return true;
    if (r.kind !== "ask" || !Array.isArray(r.questions) || r.questions.length !== 1) return false;
    const q = r.questions[0]; return it.act === "multiDone" || (it.act === "opt" && !q.multi);
  }
  // now = 길게 눌러 확정 (막대 없이 바로) · bar = 옆 칸 · 말로 고르기 (3 초 되돌리기 막대). 여러 질문은 어느 길로 답해도 「고른 답」 확인 화면을 거침 (1.6.15)
  function pick(s, it, now, bar) {
    const r = s.req;
    if (it.act === "edit") { const A = askOf(r); if (!A) return; A.review = false; A.qi = it.qi; const q = r.questions[it.qi]; A.multi = new Set(q && q.multi ? A.pk[it.qi] || [] : []); M.osel = q && !q.multi && A.pk[it.qi] != null ? A.pk[it.qi] : 0; tick(); draw(); hdNotify(); return }
    if (it.act === "sendAll") { const A = askOf(r); if (!A) return; if (bar && Date.now() - (A.rvAt || 0) < 600) { edge(); return } M.sent[r.id] = 1; M.osel = 0; M.off = 0; queueSend({ r, body: { id: r.id, answers: Object.assign({}, A.ans) }, sid: s.id, stay: true, now, msg: "보냄 · " + Object.values(A.ans).join(" / ") }); return }
    if (it.act === "again") { M.sent[r.id] = 1; M.osel = 0; M.off = 0; queueSend({ r, body: { id: r.id, again: true }, sid: s.id, stay: true, now, msg: "다시 물어봐 달라고 함" }); return }
    if (it.act === "opt" || it.act === "multiDone") {
      const A = askOf(r), q = A && r.questions[A.qi]; if (!q) return;
      if (it.act === "opt" && q.multi) { A.multi.has(it.i) ? A.multi.delete(it.i) : A.multi.add(it.i); tick(); draw(); hdNotify(); return }
      if (it.act === "multiDone" && !A.multi.size) { edge(); return }
      A.ans[q.q] = it.act === "opt" ? String(q.options[it.i].label) : [...A.multi].sort((a, b) => a - b).map(i => String(q.options[i].label)).join(", ");
      A.pk[A.qi] = it.act === "opt" ? it.i : [...A.multi];
      const nx = r.questions.findIndex(x => A.ans[x.q] == null);
      if (nx >= 0) { A.qi = nx; const q2 = r.questions[nx]; A.multi = new Set(q2.multi ? A.pk[nx] || [] : []); M.osel = 0; tick(); draw(); hdNotify(); return }
      if (r.questions.length > 1) { A.review = true; A.rvAt = Date.now(); M.osel = r.questions.length; tick(); draw(); hdNotify(); return }
      M.sent[r.id] = 1; M.osel = 0; M.off = 0;
      queueSend({ r, body: { id: r.id, answers: Object.assign({}, A.ans) }, sid: s.id, stay: true, now, msg: "보냄 · " + Object.values(A.ans).join(" / ") });
      return;
    }
    M.sent[r.id] = 1; M.osel = 0; M.off = 0;
    if (it.act === "text") { queueSend({ tell: true, sid: s.id, text: it.t, rid: r.id, stay: true, now, msg: "보냄 · " + it.t }); return }
    queueSend({ r, body: { id: r.id, behavior: it.act === "deny" ? "deny" : "allow", always: it.act === "always" }, sid: s.id, stay: true, now,
                msg: it.act === "deny" ? "거부함" : it.act === "always" ? "항상 허용함" : "허용함" });
  }
  // 1.6.12 보낸 답 = 선택지 숨김 (M.sent[id] = 1 → 뇌가 받으면 받은 때). 안 들어갔으면 다시 보임: 뇌가 거절 · 못 보낸 말에서 지움 (unsent),
  //  물음이 사라졌다 같은 번호로 다시 옴 (PC 앱에 못 넣음 → sentTrack), 받았다는데 SENT_MS 뒤에도 열려 있음 (허락 · 질문만: 다음 후보는 말이 들어가야 닫힘)
  const SENT_MS = 6000;
  function isSent(r) {
    if (OUTQ.list.some(x => x.rid === r.id || (x.body && x.body.id === r.id))) return true;   // 못 보낸 말에 쌓여 있음
    const t = M.sent[r.id]; if (!t) return false;
    if (t > 1 && (r.kind === "ask" || r.kind === "perm") && lastOk - t > SENT_MS) { unsent({ rid: r.id }); return false }
    return true;
  }
  function sentOk(p) { const id = p && (p.rid || (p.body && p.body.id)); if (id && M.sent[id]) M.sent[id] = Date.now() }
  function sentTrack(d) { const open = new Set((d.sessions || []).map(x => x.req && x.req.id)); Object.keys(M.sent).forEach(id => { if (M.sent[id] > 1 && !open.has(id)) unsent({ rid: id }) }) }
  function unsent(p) { const id = p && (p.rid || (p.body && p.body.id)); if (!id) return; delete M.sent[id]; const A = M.ask; if (A && A.rid === id && A.review) M.osel = Object.keys(A.ans).length }   // 1.6.12 고른 답은 그대로 (전엔 첫 질문부터 다시)
  function view(v, hint) {
    const T = tabNow(), s = sess(), [txt, col] = stateText(s);
    if (M.osid !== T.sid) { M.osid = T.sid; M.off = 0; M.osel = 0; M.fsel = -1; M.akey = ""; M.ain = 0; M.bsel = false }
    const box = el("div", "mu v2"), hd = el("div", "muhd"), av = el("div", "muav hvai ai-" + T.ai);
    av.appendChild(hvLogoEl(T)); hd.appendChild(av); if (s) av.appendChild(sesDot(s)); hd.appendChild(el("div", "mun", (s && s.title) || T.n));   // 01/02 안 자른 이름, 두 줄까지
    const st = el("div", "must"); st.appendChild(el("i")); st.appendChild(document.createTextNode(txt)); hd.appendChild(st);
    box.style.setProperty("--muc", col); box.appendChild(hd); v.appendChild(box);
    const b2 = el("div", "mu2"); box.appendChild(b2);
    const fd = el("div", "mufeed feed"); b2.appendChild(fd);
    if (s) want(s);
    const L = turns(s), O = opts(s), F = files(s), working = !!s && s.state === "working";
    if (!L.length && !O && !working) box.classList.add("hvempty");
    if (M.akey && !longs(s, L).includes(M.akey)) { M.akey = ""; M.ain = 0 }
    const f0 = s && feeds[s.id];
    if (f0 && f0.more && L.length) fd.appendChild(el("div", "hvmore top", M.busy[s.id] ? "이전 대화 불러오는 중…" : "▲ 위로 돌리면 이전 대화"));
    let selEl = null;
    const okAt = obGotTurns(s, L);                                  // 1.5 수신 확인: 세션 기록에 들어간 내 말 옆 ✓
    L.forEach((t, i) => {
      const last = i === L.length - 1;
      if (t.me) { const pk = /^↳ 고른 답 · /.test(t.me), me = el("div", pk ? "me pk" : /^↳/.test(t.me) ? "me sys" : "me", pk ? t.me.slice(9) : t.me); if (okAt.has(i)) me.appendChild(el("span", "hvok", "✓")); fd.appendChild(me) }   // ↳ = 사람이 안 쓴 말 (알림 · 넘겨받은 지시) → 회색 한 줄 · 객관식으로 고른 답은 내 말풍선 (1.6.15)
      if (t.a) {
        const long = isLong(t.a), k = akeyOf(s, t), open = long && M.open[k], sel = long && k === M.akey;
        const sk = long && !open ? (t.sum ? { k: "요약", t: t.sum, pts: [] } : skel(t.raw)) : null;   // 접힌 답 = 요약 칸 (없으면 앞 4 줄)
        let b;
        if (sk) {
          b = el("div", "md sumc" + (last ? "" : " old") + (sel ? " sel" : ""));
          b.appendChild(el("span", "sk", sk.k));
          if (sk.t) b.appendChild(el("div", "st", sk.t));
          if (sk.pts.length) { const u = el("ul"); sk.pts.forEach(p => u.appendChild(el("li", null, p))); b.appendChild(u) }
        } else b = el("div", "md" + (long && !open ? (last ? " fold" : " fold old") : "") + (sel ? " sel" : ""), t.a);
        if (last) b.id = "muLast";
        if (long) b.onclick = () => { M.akey = k; M.fsel = -1; toggle(k); M.ain = 0; M.aend = false; tick(); draw() };   // 폰 화면에선 눌러도 펼침
        fd.appendChild(b);
        if (sel) { selEl = b; fd.appendChild(el("div", "hvmore", open ? "가운데 = 접기" + (O ? " · 끝까지 내리면 선택지" : "") : "가운데 = 펼쳐 보기")) }
      }
      else if (t.mid) fd.appendChild(el("div", "md", t.mid));
    });
    F.forEach((f, i) => {
      const r = el("div", "hvfile" + (i === M.fsel ? " sel" : "")); r.appendChild(el("b", "fk " + f.kind, f.kind === "img" ? "IMG" : f.kind.toUpperCase()));
      r.appendChild(el("span", null, f.name)); fd.appendChild(r);
      r.onclick = () => { if (input() || !s) return; M.fsel = i; tick(); docOpen(s.id, f) };   // 1.4.16+ 손가락으로 눌러도 열림
    });
    if (working) { const b = el("div", "md hvtyping"), ph = -(Date.now() % 1200); for (let k = 0; k < 3; k++) { const d = el("i"); d.style.animationDelay = (ph + k * 160) + "ms"; b.appendChild(d) } fd.appendChild(b) }
    if (s && s.state === "stalled") fd.appendChild(el("div", "md err", s.note || "멈춤"));
    const max = Math.max(0, fd.scrollHeight - fd.clientHeight); M.off = Math.min(M.off, max); fd.scrollTop = max - M.off;
    if (O && !(selEl && M.open[M.akey])) {                       // 펼친 답을 읽는 동안엔 선택지 · 허락 칸 숨김 (화면 작음)
      const r = s.req;
      if (r.kind === "perm") {                                      // 1.5 위험 명령 = 빨간 테두리 · 「위험」 · 왜 위험한지 한 줄 · 1.5 초 길게
        const c = el("div", "hvcard" + (r.danger ? " danger" : "")); c.appendChild(el("div", "ct", (r.danger ? "위험 · " : "") + (r.tool || "도구") + " 허락 요청")); c.appendChild(el("div", "cx", r.desc || r.tool || ""));
        if (r.why) c.appendChild(el("div", "ca", r.why)); if (r.danger && r.about) c.appendChild(el("div", "ca ab", r.about)); whatBox(c, r.what); b2.appendChild(c);
      }
      if (r.kind === "ask" && O.q) {                                // AI 가 묻는 중 = 질문 글을 카드로 (다음 후보와 다른 모양)
        const c = el("div", "hvcard ask" + (O.review ? " rv" : "")); c.appendChild(el("div", "ct", O.review ? "고른 답 · 줄 = 고치기" : ["질문", O.qn, O.tag, O.multi ? "여럿 고르기" : ""].filter(Boolean).join(" · ")));
        c.appendChild(el("div", "cx", O.review ? "보내기를 길게 누르면 한 번에 보냄" : O.q)); if (r.why) c.appendChild(el("div", "ca why", r.why)); b2.appendChild(c);
      }
      M.osel = Math.max(0, Math.min(O.list.length - 1, M.osel));
      const ob = el("div", "hvopts" + (r.kind === "ask" ? " ask" : r.kind === "perm" ? "" : " nx") + (r.danger ? " danger" : "")); if (r.kind !== "ask") ob.appendChild(el("div", "hvoh", O.head));
      O.list.forEach((o, i) => {
        const on = i === M.osel && M.fsel < 0 && !selEl && !M.bsel, x = el("div", "hvopt" + (on ? " sel" : "") + (o.act === "again" ? " again" : "") + (o.act === "sendAll" ? " go" : ""));
        const sp = el("span", null, o.t);
        if (on && o.ds) sp.appendChild(el("i", "ds", o.ds));        // 고른 보기만 설명 한 줄
        x.appendChild(el("b", null, o.act === "again" ? "?" : o.act === "sendAll" ? "↑" : String(i + 1))); x.appendChild(sp); ob.appendChild(x);
        const h = HC.on; if (h && h.sid === s.id && h.rid === r.id && h.i === i) {   // 길게 눌러 확정 막대 (다시 그려도 이어서 참)
          x.classList.add("hc"); if (h.red) x.classList.add("red");
          const hb = el("div", "hvhb"); hb.style.animationDuration = h.ms + "ms"; hb.style.animationDelay = -(Date.now() - h.t0) + "ms"; x.appendChild(hb);
        }
        // 손가락: 보내는 줄 = 누르고 있기 (가운데 길게와 같음) · 그 밖 (여럿 고르기 · 다음 질문 · 고치기) = 누르면 바로
        x.onpointerdown = e => { if (sleeping || !sends(s, o)) return; e.preventDefault(); if (input()) return; M.fsel = -1; M.akey = ""; M.bsel = false; M.osel = i; hcStart(true) };
        x.onclick = () => { if (sends(s, o)) return; if (input()) return; M.fsel = -1; M.bsel = false; M.osel = i; tick(); pick(s, o) };
      });
      b2.appendChild(ob); if (!selEl) fd.scrollTop = fd.scrollHeight;
    }
    const nq = obQueued(s).length, nf = obFailed(s).length, nl = OUTQ.list.length, nd = s ? draftsOf("", s.id).length : 0;   // 1.5 아직 안 들어간 말 · 못 보낸 말 (끊김) · 1.6 보낼 준비
    if (s && (nq || nf || nl || nd)) {
      const bx = el("div", "hvobx" + (M.bsel ? " sel" : ""));
      if (nd) { const d = draftsOf("", s.id)[0]; bx.appendChild(el("span", "dr", "보낼 준비 · " + srcName(d.src) + " · " + String(d.to_label || "") + (nd > 1 ? " 외 " + (nd - 1) : "") + " ›")) }
      if (nq) bx.appendChild(el("span", "q", "보낼 말 " + nq + " ›"));
      if (nf) bx.appendChild(el("span", "l", "못 넣은 말 " + nf + " ›"));
      if (nl) bx.appendChild(el("span", "l", "못 보낸 말 " + nl + " · 다시 붙으면 보냄"));
      bx.onclick = () => { if (input()) return; M.bsel = true; tick(); if (nd) dOpen(draftsOf("", s.id)[0].id); else obOpen(s) };
      b2.appendChild(bx);
    } else M.bsel = false;
    if (selEl) {                                                    // 고른 답을 화면 위쪽에 · 펼친 긴 답은 ain 만큼 내려서
      const k = (fd.getBoundingClientRect().height / fd.offsetHeight) || 1, top = (selEl.getBoundingClientRect().top - fd.getBoundingClientRect().top) / k + fd.scrollTop;
      const vh = fd.clientHeight, inMax = Math.max(0, selEl.offsetHeight + 34 - vh);
      if (M.aend) { M.ain = inMax; M.aend = false }
      M.ain = Math.max(0, Math.min(M.ain, inMax)); M.inMax = inMax;
      const max = Math.max(0, fd.scrollHeight - vh), st = Math.max(0, Math.min(max, top - 10 + M.ain));
      fd.scrollTop = st; M.off = max - st;
      hint(["위아래", inMax ? "내리기 · 고르기" : "고르기"], ["가운데", M.open[M.akey] ? "접기" : "펼치기"]);
    } else if (M.bsel) hint(["위아래", "고르기"], ["가운데", s && draftsOf("", s.id).length ? "보낼 준비" : "목록"]);
    else if (O) { const it = O.list[M.osel]; hint(["위아래", "고르기"], ["가운데", M.fsel >= 0 ? "열기" : sends(s, it) ? (O.danger && it.act !== "deny" ? "1.5초 길게 = " : "길게 = ") + (it.act === "again" ? "되묻기" : it.act === "deny" ? "거부" : it.act === "allow" || it.act === "always" ? "허용" : "보내기") : O.go || "보내기"]) }
    else if (M.fsel >= 0) hint(["위아래", "고르기"], ["가운데", "열기"]);
    else hint(["L1", "누른 채 말하기"], ["좌우", "칸"]);
  }
  function older(s) {                                               // 맨 위 답에서 더 올리면 이전 대화 5 차례씩 더
    const f = s && feeds[s.id];
    if (!f || !f.more || M.busy[s.id]) { edge(); return true }
    M.n[s.id] = Math.min(200, (M.n[s.id] || FEED_N) + 5); tick(); load(s.id); draw(); return true;
  }
  // 펼친 답은 하나만: 다른 답 · 파일 · 선택지로 옮기면 저절로 접힘 (작은 화면)
  function toggle(k) { M.open = M.open[k] ? {} : { [k]: true } }
  function pickAns(k, fromBelow) { if (k !== M.akey) M.open = {}; M.akey = k; M.fsel = -1; M.ain = 0; M.aend = !!fromBelow; tick(); draw(); return true }
  // 휠 순서 (위 → 아래): 긴 답들 (옛 → 새) · 파일 · 선택지 (없으면 맨 아래 = 아무것도 안 고름)
  function roll(d) {
    const s = sess(), O = opts(s), F = files(s), nf = F.length, A = longs(s, turns(s)), ai = M.akey ? A.indexOf(M.akey) : -1;
    const bx = !!s && (obQueued(s).length > 0 || obFailed(s).length > 0 || OUTQ.list.length > 0 || draftsOf("", s.id).length > 0);   // 1.5 맨 아래 「보낼 말」 줄 (1.6 보낼 준비도)
    if (M.bsel) {
      if (d > 0 || !bx) { if (!bx) M.bsel = false; edge(); return true }
      M.bsel = false; if (O) M.osel = O.list.length - 1; else if (nf) M.fsel = nf - 1; tick(); draw(); return true;
    }
    if (ai >= 0) {
      if (M.open[M.akey] && M.inMax) {                              // 펼친 긴 답 안을 90 씩 내리고 올림
        const n = Math.max(0, Math.min(M.inMax, M.ain + d * 90));
        if (n !== M.ain) { M.ain = n; tick(); draw(); return true }
      }
      if (d < 0) return ai > 0 ? pickAns(A[ai - 1], true) : older(s);
      if (ai < A.length - 1) return pickAns(A[ai + 1], false);
      M.open = {}; M.akey = ""; M.ain = 0; M.off = 0; if (nf) M.fsel = 0; else if (O) M.osel = 0; tick(); draw(); return true;
    }
    const up = () => A.length ? pickAns(A[A.length - 1], true) : older(s);
    if (M.fsel >= 0) {
      const n = M.fsel + d; if (n < 0) { M.fsel = -1; return up() }
      if (n >= nf) { M.fsel = -1; if (O) M.osel = 0; else if (bx) M.bsel = true; tick(); draw(); return true }
      M.fsel = n; tick(); draw(); return true;
    }
    if (O) {
      const n = M.osel + d; if (n < 0) { if (nf) { M.fsel = nf - 1; tick(); draw(); return true } return up() }
      if (n >= O.list.length) { if (bx) { M.bsel = true; tick(); draw(); return true } edge(); return true } M.osel = n; tick(); draw(); return true;
    }
    if (d < 0 && (nf || A.length)) { if (nf) { M.fsel = nf - 1; tick(); draw(); return true } return up() }
    const fd = document.querySelector("#scr .mufeed"); if (!fd) { edge(); return true }
    const max = Math.max(0, fd.scrollHeight - fd.clientHeight), off = Math.max(0, Math.min(max, M.off - d * 90));
    if (off === M.off) { if (d < 0) return older(s); if (bx) { M.bsel = true; tick(); draw(); return true } edge(); return true }
    M.off = off; fd.scrollTop = max - off; tick(); return true;
  }
  function click() {
    const s = sess(), O = opts(s), F = files(s);
    if (s && M.bsel) { tick(); const d = draftsOf("", s.id)[0]; if (d) dOpen(d.id); else obOpen(s); return true }
    if (s && M.akey) { toggle(M.akey); M.ain = 0; M.aend = false; tick(); draw(); return true }
    if (s && M.fsel >= 0 && F[M.fsel]) { tick(); docOpen(s.id, F[M.fsel]); return true }
    if (O) { const it = O.list[Math.max(0, Math.min(O.list.length - 1, M.osel))]; if (sends(s, it)) { edge(); toast("길게 누르면 보냄"); return true } tick(); pick(s, it); return true }
    const L = turns(s), e = L[L.length - 1];
    if (e && e.a && isLong(e.a)) { const k = akeyOf(s, e); M.akey = k; toggle(k); M.ain = 0; M.aend = false; tick(); draw(); return true }
    tick(); hdTalk(); return true;
  }
  function hold() {
    const s = sess();
    if (s && M.bsel) return click();                                    // 1.6.20 「보낼 말」 줄 길게 = 짧게와 같음 (멈추기 아님)
    if (s && s.state === "working" && !s.stopping) { stopSession(s); return true }
    edge(); return true;
  }
  function sent() { M.off = 0; M.akey = ""; M.ain = 0 }
  // 1.5 길게 눌러 확정: 지금 고른 줄이 누르면 보내는 줄이면 {s, it, i}
  function target() {
    const s = sess(), O = opts(s); if (!O || M.fsel >= 0 || M.akey || M.bsel) return null;
    const i = Math.max(0, Math.min(O.list.length - 1, M.osel)), it = O.list[i];
    return sends(s, it) ? { s, it, i, red: !!O.danger && it.act !== "deny" } : null;
  }
  return { here, view, roll, click, hold, talk: () => false, turns, opts, files, pick, isSent, line, unsent, sentOk, sentTrack, sent, stateText, sends, target };
})();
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
// 1.6.20 끊긴 채 바꾼 설정 · 고정 (펌웨어 sq_* 와 같음): 들고 있다가 (wait) 다시 붙으면 마지막 값만 한 번에 보냄. PC 가 거절 = PC 값 (PCS) 으로. 이 화면에만 있음 (새로 열면 PC 값)
const SQ = {}, PCS = Object.assign({}, S);
function sqSend(ks) {
  const o = {}; ks.forEach(k => { SQ[k].n++; SQ[k].wait = false; o[k] = S[k] });
  fetch("/api/settings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(o), signal: AbortSignal.timeout(90000) })
    .then(async r => { const j = await r.json().catch(() => null); sqSent(o, r.status, r.ok && !(j && j.ok === false)) }, () => sqSent(o, 0, false));
}
function sqSent(o, code, ok) {
  const off = code === 0 || code === 401 || code === 408 || code === 429 || NET_DOWN.includes(code); let no = false;
  for (const k of Object.keys(o)) {
    const q = SQ[k]; if (ok) PCS[k] = o[k];
    if (--q.n || q.wait || ok) continue;                                 // 뒤에 보낸 · 들고 있는 더 새 값이 있으면 그 답으로
    if (off) { q.wait = true; continue }
    no = true; if (SETC.edit === k) SETC.orig = PCS[k]; else S[k] = PCS[k];
  }
  if (no) { saveLocal(); layout(); sendFail(); toast("설정을 못 바꿨어요 · PC 값으로 되돌려요", 2) }
}
function sqFlush() { const ks = Object.keys(SQ).filter(k => SQ[k].wait && !SQ[k].n); if (ks.length) sqSend(ks) }
async function loadSettings() {
  if (DEMO) return;
  try { const r = await fetch("/api/settings", { cache: "no-store" }); if (r.ok) { const d = await r.json(); if (d && Object.keys(d).length) { Object.assign(PCS, d); for (const k of Object.keys(d)) if (!(SQ[k] && (SQ[k].n || SQ[k].wait)) && SETC.edit !== k) S[k] = d[k]; saveLocal(); layout(); draw() } } } catch (e) {}
}
function setSetting(k, v) {
  S[k] = v; saveLocal(); layout(); draw();
  if (DEMO) return;
  SQ[k] = SQ[k] || { n: 0, wait: false }; if (data && !LINK.ok) SQ[k].wait = true; else sqSend([k]);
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
function kNow() { const b = $("p2-devbox"), w = b ? b.clientWidth : innerWidth; return Math.max(2, Math.min((w - 30) / BODY.w, 9)) }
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
    [["kEsc", "화면"], ["kVoice", "뒤로"]].forEach(([id, label]) => {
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
  $("below").firstChild.textContent = game ? "게임 모드 · 가운데 3 초 = 메뉴 (나가기 · 저장 · 불러오기)" : land ? "가로 · 바로 길게 = 세로로" : "";
  skin(k);
}
const ST = { question: "질문 대기", stalled: "멈춤", working: "작업 중", done: "다 됨" };
let data = null, prev = null, lastInput = Date.now();
let stack = [{ v: "home", sel: 0 }];
let banner = null, bannerT = null, toastT = null, toastK = 0, sleeping = false, sleepAt = 0, autoOff = 0, offN = 0;   // offN = 화면이 꺼진 횟수 (누른 채 꺼진 키를 가려냄)
const LOCK_DIM_MS = 60000;                                           // 잠금 화면 60 초 뒤 = 화면 꺼짐 (.lock.dim, 01/02)
const QS = new URLSearchParams(location.search);
const devStat = { battery: DEMO ? +(QS.get("bat") || 76) : null, charging: DEMO && QS.get("chg") === "1", demoLink: QS.get("link") || "wifi" };
let batWarn = 100;
function devLink() { if (DEMO) return devStat.demoLink; return data && Date.now() - lastOk > 10000 ? "off" : "wifi" }
function batSet(level, charging, chg = charging) {                    // chg = 충전 중이면 다시 셈. 20 · 10 · 5 % 에 한 번씩 (1.6.20, 펌웨어 hm_battery 와 같음)
  devStat.battery = level == null ? null : Math.round(level); devStat.charging = !!charging;
  const b = devStat.battery;
  if (b != null && (chg || b > 25)) batWarn = 100;
  else if (b != null) for (const th of [5, 10, 20]) if (b <= th) {
    if (batWarn <= th) break;
    batWarn = th; hap("long"); const t = "배터리 " + b + "%" + (th === 5 && meet ? " · 녹음이 곧 끊겨요" : th <= 10 ? " · 충전해 주세요" : "");
    if (game) game.flash = { t, until: Date.now() + 3000 }; else toast(t, 0, 3000);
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
  const box = el("div", "dst"), L = devLink(), b = devStat.battery, chg = devStat.charging || LINK.chg;
  if (!DEMO) {                                                        // 1.6 상태줄: 기기 상자 안은 SVG 속성이 안 먹어서 (all: revert) CSS 도형으로
    const st = brainLink(), nb = el("span", "nb " + st, "PC"); nb.dataset.brain = st; nb.title = brainT(st); nb.prepend(el("i")); box.appendChild(nb);
    const wf = navigator.onLine === false ? "off" : "wifi", lk = el("span", "lk wf " + wf); lk.dataset.link = wf; lk.title = wf === "off" ? "와이파이 끊김" : "와이파이";
    for (let k = 0; k < 3; k++) lk.appendChild(el("i")); box.appendChild(lk);
    if (b != null) { const bt = el("span", "bt" + (chg ? " chg" : b <= 10 ? " crit" : b <= 20 ? " low" : "")), bx = el("b"), u = el("u"); u.style.width = Math.max(6, Math.min(100, b)) + "%"; bx.appendChild(u); bt.appendChild(bx); bt.appendChild(document.createTextNode((chg ? "⚡" : "") + b + "%")); box.appendChild(bt) }
    return box;
  }
  const lk = el("span", "lk " + L), bt = el("span", "bt" + (devStat.charging ? " chg" : b != null && b <= 10 ? " crit" : b != null && b <= 20 ? " low" : ""));
  lk.dataset.link = L; lk.innerHTML = '<svg viewBox="0 0 24 18" width="21" height="16" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round">' + (ICON[L] || ICON.wifi) + "</svg>"; box.appendChild(lk);
  bt.innerHTML = batIcon(b, devStat.charging); if (b != null) bt.appendChild(document.createTextNode(b + "%")); box.appendChild(bt);
  return box;
}
let pendingSend = null, lastOk = 0, lastRoll = 0;
const seen = new Set(), alerted = new Map();
const known = new Set(), ACTS = new Map(), acked = new Set();
function trackSess(d) {
  const now = Date.now();
  for (const s of d.sessions || []) {
    stopTrack(s);
    if (!known.has(s.id)) { known.add(s.id); if (s.state === "done") seen.add(qkey(s)); if (DEMO && s.acts) ACTS.set(s.id, { since: s.since, list: s.acts.map(t => ({ t, at: now })) }) }
    if (s.state !== "working") continue;
    let a = ACTS.get(s.id);
    if (!a || (s.since != null && a.since != null && s.since < a.since - 5)) { a = { since: s.since, list: [] }; ACTS.set(s.id, a) }
    a.since = s.since;
    const t = s.note, L = a.list;
    if (t && t !== "생각 중" && (!L.length || L[L.length - 1].t !== t)) { L.push({ t, at: now }); if (L.length > 6) L.shift() }
  }
}
// 1.6.26 오류 · 한도 · 로그인으로 멈춘 세션 (note "멈춤" = 내가 멈추기를 누름 → 아님 · 「알림 끄기」 한 것도 아님). 다시 일하면 본 것 · 끈 것을 잊음 (같은 까닭으로 또 멈춰도 알게)
function errStop(s) { return !!s && s.state === "stalled" && s.note !== "멈춤" && !acked.has(qkey(s)) }
function stopNew(s) { return errStop(s) && !seen.has(qkey(s)) }
// 1.6.27 멈춤 불빛은 기기가 그 멈춤을 처음 안 때부터 10 분 뒤 저절로 꺼짐 (잠금 · 충전 중 화면의 카드는 그대로). 다시 일하다 또 멈추거나 까닭이 바뀌면 새로 10 분
const STOPK = new Map(), STOP_LED_MS = 10 * 60 * 1000;   // 세션 → {k: qkey, at: 처음 안 때}
function stopTrack(s) {
  const x = STOPK.get(s.id), k = qkey(s);
  if (s.state === "stalled") { if (!x || x.k !== k) STOPK.set(s.id, { k, at: Date.now() }); return }
  if (x) { STOPK.delete(s.id); seen.delete(x.k); acked.delete(x.k) }
}
function stopLed(s) { const x = errStop(s) && STOPK.get(s.id); return !!x && Date.now() - x.at < STOP_LED_MS }
function unseen(s) { return (s.state === "question" || s.state === "done") && !seen.has(qkey(s)) }
function stallItems(s) {
  if (s.state !== "stalled" || s.req) return [];
  const out = [];
  if (!/^오류/.test(s.note || "") && !s.stopping) out.push({ t: "멈추기", ds: "다음 단계로 넘어갈 때 멈춰요", act: "stop" });
  out.push({ t: acked.has(qkey(s)) ? "알림 꺼 둠" : "알림 끄기", ds: "멈춤 불빛을 꺼요", act: "ack", cls: "sub" });
  return out;
}
function fileItems(s) { return FEAT ? (s.files || []).map((f, i) => ({ t: f.name, file: f, fi: i, act: "file" })) : [] }
function notifyItems(s) { return s.state === "working" || s.state === "stalled" || s.state === "question" ? [{ t: "끝나면 알림 · " + (s.bell ? "켜짐" : "꺼짐"), act: "notify", cls: "sub" }] : [] }
function whatBox(box, what) {                       // 허락 물음의 바뀔 내용 (1.4.23): 첫 줄 요약 · − 지운 줄 빨강 · + 더한 줄 초록
  if (!Array.isArray(what) || !what.length) return;
  const w = el("div", "what"); w.appendChild(el("div", "wh", String(what[0])));
  what.slice(1).forEach(x => { x = String(x); w.appendChild(el("div", "wl" + (x[0] === "−" ? " rm" : x[0] === "+" ? " add" : ""), x)) });
  box.appendChild(w);
}
async function bellSet(s) {                          // 끝나면 알림 켜고 끄기 → 뇌가 끝날 때 기기 진동
  const on = !s.bell; s.bell = on; tick(); toast(on ? "끝나면 알려 줄게요" : "끝나면 알림 끔"); draw();
  if (DEMO) return;
  try { const r = await fetch("/api/bell", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: s.id, on }) }); const j = await r.json(); if (!j.ok) throw j.error }
  catch (e) { s.bell = !on; sendFail(); toast(typeof e === "string" && e ? e : "PC 에 못 붙었어요"); draw() }
}
function readItems(s, c) { return fileItems(s).concat(s.req ? pickItems(s, c) : stallItems(s), phrItems(s), notifyItems(s)) }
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
function findRec(cid) { const c = data && data.recs && data.recs.find(x => x.id === cid) || (recDetail[cid] && recDetail[cid].card) || null; return callHid(c) ? null : c }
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
APPICON.tg = APPICON["텔레"]; APPICON.mail = APPICON["메일"];
function tabNow() { return TABS[stack[0].tab || 0] }
function tabItems(t) {
  if (t.k === "claude") {
    const P = pins(), pinned = P.map(id => all().find(s => s.id === id)).filter(Boolean), isP = s => P.includes(s.id);
    const a = active().filter(s => !isP(s)), d = doneList().filter(s => !isP(s));
    return (usageList().length ? [{ usageItem: true }] : []).concat(pinned, a.filter(s => s.state === "question"), a.filter(s => s.state === "working" || s.state === "stalled"), a.filter(s => s.state === "done"), [{ newSess: true }], d.length ? [{ group: true, n: d.length }] : []);
  }
  if (t.k === "muse" || MSGT[t.k]) return [];
  if (t.k === "rec") { const L = recs().filter(r => !r.card.inbox), n = recPicked().length; return (n ? [{ handItem: true, n }] : []).concat(L, data ? [{ inItem: true }] : [], [{ meetItem: true }]) }
  if (t.k === "cam") return [{ camItem: true }]; if (t.k === "gal") return [{ galItem: true }];
  if (t.k === "game") return [{ ptItem: true }, { boardItem: true }].concat(romList.map(r => ({ game: "rom:" + r.name, t: r.name.replace(/\.gba$/i, ""), d: (r.size / 1048576).toFixed(0) + " MB · " + ((r.slots || []).length ? "세이브 " + r.slots.length + "개" : "새 게임") }))
    .concat(GAMES.map(x => ({ game: x.id, t: x.t, d: x.d }))));
  const L = inboxAll().filter(r => r.card.kind === t.k && (r.card.new || r.card.status === "working" || r.card.status === "queued"));
  const P = pastList(t.k);
  const D = FEAT ? drafts(t.k).map(d => ({ draft: d.id })) : [];
  return (FEAT && t.k === "톡" ? [{ kaRead: true }] : []).concat(L.some(r => r.card.new) ? [{ allSeen: true, kind: t.k, n: L.filter(r => r.card.new).length }] : [], D, L, P.length ? [{ pastItem: true, kind: t.k, n: P.length }] : []);
}
function tabBadge(t) {
  if (MSGT[t.k]) return msgNew(t.k) + draftsOf(t.k).length;
  if (t.k === "claude") return all().filter(s => s.state === "question").length;
  if (t.k === "rec") return recs().filter(r => !r.card.inbox && r.card.status === "ready").length;
  return inboxAll().filter(r => r.card.kind === t.k && r.card.new).length + (FEAT ? drafts(t.k).length : 0);
}
function homeItems() { const its = tabItems(tabNow()); return devLink() === "off" || CONN.rekey ? [{ connItem: true }].concat(its) : its }
function itemKey(it) { return it ? (it.connItem ? "#conn" : it.usageItem ? "#usage" : it.allSeen ? "#allseen" : it.inboxGroup ? "#inbox" : it.group ? "#group" : it.settings ? "#settings" : it.meetItem ? "#meet" : it.inItem ? "#in" : it.newSess ? "#new" : it.handItem ? "#hand" : it.camItem ? "#cam" : it.ptItem ? "#pt" : it.boardItem ? "#board" : it.galItem ? "#gal" : it.musItem ? "#music" : it.pastItem ? "#past" : it.draft ? "#draft:" + it.draft : it.kaRead ? "#karead" : it.game ? "#game:" + it.game : it.id) : null }
function anchor(c, items) {
  if (c.key != null) { const i = items.findIndex(x => itemKey(x) === c.key); if (i >= 0) c.sel = i }
  const mi = c.key == null && !c.sel ? items.findIndex(x => x.meetItem) : -1;   // 01/02 녹음 칸에 들어오면 「새 녹음」 이 먼저
  if (mi >= 0) c.sel = mi;
  else if (c.key == null && !c.sel && items.length > 1) { let k = 0; while (k < items.length - 1 && items[k] && (items[k].usageItem || items[k].allSeen || items[k].inItem || items[k].kaRead)) k++; c.sel = k }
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
  scr.classList.toggle("light", S.theme !== "dark" && (boardOn() || (sleeping && !game) || (!(game && c.v === "game") && c.v !== "cam" && c.v !== "photo"))); scr.dataset.v = c.v; delete scr.dataset.app;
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
  const tr = el("div", "tr"); tr.appendChild(sum); const ugp = usagePill(); if (ugp) tr.appendChild(ugp); if (DEMO) tr.appendChild(statIcons()); top.appendChild(tr); scr.appendChild(top); fitTop(top);
  if (!DEMO) { const sb = el("div", "hvsb"); sb.appendChild(statIcons()); scr.appendChild(sb) }   // 1.6 상태줄 (뇌 연결 · 와이파이 · 배터리) 늘 보임
  const view = el("div", "view"); scr.appendChild(view);
  const foot = el("div", "foot"); scr.appendChild(foot);
  const hint = (...pairs) => pairs.filter(([k]) => !LITE || (k !== "위아래" && k !== "좌우")).forEach(([k, t]) => { const s = el("span"); s.appendChild(el("b", null, k === "음성" ? "L1" : k)); s.appendChild(document.createTextNode(" " + t)); foot.appendChild(s) });
  if (c.v === "home" && tabNow().k === "muse") {
    tabsBar(scr, view); MUSE.view(view, hint);
  } else if (c.v === "home" && tabNow().k === "set") {
    tabsBar(scr, view); settingsView(SETC, view, hint, true);
  } else if (c.v === "home" && MSGT[tabNow().k]) {
    tabsBar(scr, view); msgsView(tabNow().k, c, view, hint);
  } else if (c.v === "msg") {
    msgDraw(c, view, hint);
  } else if (c.v === "hand") {
    handDraw(c, view, hint);
  } else if (c.v === "dsend") {
    dsDraw(c, view, hint);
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
      calm.appendChild(el("span", null, !data ? "PC 에 붙는 중" : T.k === "claude" ? "일하는 세션이 없어요" : "다 확인했어요"));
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
      if (!sleeping && !autoOff) seen.add(qkey(s));                       // 1.6.20 알림이 켠 화면 = 아직 안 본 것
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
          whatBox(box, s.req.what);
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
        const mg = it => it.act === "notify" ? "n" : it.act === "phr" ? "p" : "m";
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
      else if (c.zone === "opts") hint(["위아래", "고르기"], ["가운데", (readItems(s, c)[c.opt] || {}).act === "file" ? "열기" : (readItems(s, c)[c.opt] || {}).act === "notify" ? "정하기" : (readItems(s, c)[c.opt] || {}).act === "phr" ? "열기" : !s.req ? "고르기" : s.req.kind === "ask" && s.req.questions[c.qi || 0].multi ? "체크" : "보내기"], ["음성", !s.req && /^오류/.test(s.note || "") ? "못 넣음" : "말하기"]);
      else if (s.req || items.length) hint(["위아래", "내리기"], ["길게", "선택지로"], ["음성", !s.req && /^오류/.test(s.note || "") ? "못 넣음" : "말하기"]);
      else hint(["위아래", "내리기"], ["가운데", "한 쪽"], ["Esc", "뒤로"]);
    }
  } else if (c.v === "meet") {
    const mv = el("div", "mv");
    if (meet) { mv.classList.add("cap");               // 1.4.23: 위 작은 시계 · 아래 한국어 자막 크게 (새 줄 아래, 앞 줄 흐리게)
      const top = el("div", "mtop"); top.appendChild(el("span", "dot", "●")); const t = el("span", "t", meetClock()); t.id = "meetBig"; top.appendChild(t);
      const lv = el("div", "lv"), i = el("i"); i.id = "meetLv"; lv.appendChild(i); top.appendChild(lv); mv.appendChild(top);
      const cap = el("div", "caps"), L = meet.live.lines.slice(-4);
      if (!L.length) cap.appendChild(el("div", "cl wait", "듣는 중…"));
      L.forEach((x, k) => cap.appendChild(el("div", "cl" + (k === L.length - 1 ? " new" : ""), x.x)));
      mv.appendChild(cap);
      const nt = el("div", "s" + (meet.bad ? " bad" : ""), meetSay(meet)); nt.id = "meetNote"; mv.appendChild(nt);
      const en = el("div", "s end", MEET_END); en.id = "meetEnd"; en.hidden = !meetWarn(meet); mv.appendChild(en); xhBar(mv, c, 0) }   // 까닭 줄 아래에도 끝내는 법을 늘 둠
    else mv.appendChild(el("div", "s", "녹음 끝"));
    view.appendChild(mv); hint(["1.5초 길게", "끝내기"], ["Esc", "계속"]);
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
      if (!card.inbox && card.status === "ready") inn.appendChild(el("div", "rec-s", "소리 파일 · 넘기면 받아쓰기는 그 세션이"));
      if ((card.miss || []).length) inn.appendChild(el("div", "warn", "빠진 곳 " + card.miss.length + " · " + card.miss.slice(0, 5).map(x => mmss(x.at) + " 뒤 " + mmDur(x.s)).join(", ")));
      else if (!card.new && card.sent_to) inn.appendChild(el("div", "rec-s", recLine(card)));
      if (c.rstat !== card.status) { c.rstat = card.status; c.zone = "top"; c.opt = -1 }
      const feed = () => { if (!card.inbox) return; if (det && det.lines && det.lines.length) {
        if (sk === "ka" || sk === "tg") { chatFeed(inn, det.lines, card, sk); return }
        if (sk === "ml") { inn.appendChild(el("p", "mb", det.lines.slice(1).join("\n"))); return }
        inn.appendChild(el("div", "sep")); inn.appendChild(el("div", "rec-h", card.inbox ? (card.new ? "원문 · 새 것" : "원문 · 최근") : "받아 적은 글"));
        det.lines.forEach(l => { const m = l.match(/^\[([\d:]+)\]\s*(.*)$/), r = el("div", "tr"); if (m) { r.appendChild(el("span", "ts", m[1])); r.appendChild(document.createTextNode(m[2])) } else r.textContent = l; inn.appendChild(r) });
      } };
      if (LITE) feed();
      const items = recItems(card), opEls = [];
      if (items.length) {
        const box = el("div", "choices"), H0 = card.status === "ready" ? (card.inbox ? "어느 세션에 넣을까" : "넘기기") : "다시 해 볼까";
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
      if (c.auto !== card.status) { c.auto = card.status; if (!card.inbox && opEls.length && !c.max) { c.zone = "opts"; c.opt = 0; opEls[0].classList.add("sel") } }   // 1.6.12 한 화면에 다 보이면 처음부터 골라 둠
      if (c.zone === "opts" && c.optPos[c.opt]) { const [y, h] = c.optPos[c.opt]; if (y < (c.scroll || 0) + 8) c.scroll = y - 8; if (y + h > (c.scroll || 0) + H - 8) c.scroll = y + h - H + 8 }
      c.scroll = Math.max(0, Math.min(c.scroll || 0, c.max)); rd.scrollTop = c.scroll;
      if (c.max > 0) { const bar = el("div", "sbar"), bh = Math.max(30, H * H / inn.offsetHeight); bar.style.height = bh + "px"; bar.style.top = (top0 + (H - bh) * (c.scroll / c.max)) + "px"; view.appendChild(bar) }
      if (c.zone === "opts") hint(["위아래", "고르기"], ["가운데", "정함"], ["음성", "한마디"]);
      else if (items.length) hint(["위아래", "내리기"], ["길게", "선택지로"], ["음성", "한마디"]);
      else hint(["위아래", "내리기"], ["가운데", "한 쪽"], ["Esc", "뒤로"]);
    }
  } else if (c.v === "pdf") {
    hint(...pdfDraw(c, view));
  } else if (PANEL.includes(c.v)) {
    hint(...panelDraw(c, view, scr));
  } else if (c.v === "help") {
    const hp = el("div", "help"), chat = document.body.classList.contains("chat");
    [["위 · 아래", "선택지 · 답 속 파일 고르기 · 지난 대화 올려 보기"], ["가운데", "고른 것 보내기 · 파일 열기 · 긴 답 펼치기" + (chat ? " · 글 입력칸" : "")], ["파일 뷰어", "좌우 = 쪽 · 위아래 = 이동 · 가운데 = 2 배 · 화면 키 = 닫기"], ["가운데 길게", "일하는 세션 멈추기"], ["왼 · 오", "칸 넘기기 (세션 칸끼리 · 앱 칸끼리)"], ["화면 키", "끄기 · 꺼진 때 짧게 = 켜기, 길게 = 답 기다리는 수만큼 진동 (다른 키는 안 먹음)"], ["뒤로 키", "뒤로 · 보내기 취소 · 길게 = 세션 칸 ↔ 앱 칸 (녹음 · 게임 · 카메라 · 갤러리 · 설정)"], ["L1 · 키보드 L", "누른 채 말하기: 세션 칸 = 그 세션에 · 녹음 카드 = 말한 세션으로 · 사진 = 메모" + (chat ? " · 짧게 = 글 입력칸" : "")], ["키보드", "↑ ↓ ← → · Enter · Esc = 화면 · Backspace = 뒤로 · Tab = 전환 · H = 길게"], ["불빛", "1 · 2 · 3 = 앞 세션 칸 셋"]]
      .forEach(([k, v]) => { const r = el("div", "hr"); r.appendChild(el("b", null, k)); r.appendChild(el("span", null, v)); hp.appendChild(r) });
    view.appendChild(hp); hint(["위 · 아래", "넘겨 보기"], ["다른 키", "닫기"]);
    c.viewH = view.clientHeight; c.max = Math.max(0, hp.offsetHeight - c.viewH); c.scroll = Math.min(c.scroll || 0, c.max); view.scrollTop = c.scroll;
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
    rows.forEach((r, i) => { const o = el("div", "op set" + (i === c.sel ? " sel" : "")); o.appendChild(el("span", "sl", r.l)); if (r.v) o.appendChild(el("span", "sv", r.v)); ops.appendChild(o);
      if (r.act || r.hold) {                                          // 1.5 손가락: 누르기 = 고르고 정함 · 누르고 있기 (0.6 초) = 길게
        let t = null, long = false;
        o.onpointerdown = e => { if (sleeping || !r.hold) return; long = false; clearTimeout(t); t = setTimeout(() => { long = true; if (input()) return; c.sel = i; r.hold() }, 600);
          const up = () => { clearTimeout(t); removeEventListener("pointerup", up, true); removeEventListener("pointercancel", up, true) }; addEventListener("pointerup", up, true); addEventListener("pointercancel", up, true) };
        o.onclick = () => { if (long) return; if (input()) return; c.sel = i; tick(); if (r.act) r.act(); else draw() };
      } });
    view.appendChild(ops); ops.style.top = sh.offsetHeight + "px";
    const so = ops.querySelector(".op.sel"); if (so) { const vh = ops.clientHeight, y = so.offsetTop, h = so.offsetHeight; ops.scrollTop = y + h > vh - 6 ? y + h - vh + 6 : 0 }
    hint(...(sp.hint || [["위아래", "고르기"], ["가운데", "정함"], ["Esc", "뒤로"]]));
  } else if (c.v === "pt") {
    ptDraw(c, view, hint);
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
      if (mode === "qr" && !c.qr) { box.appendChild(el("div", "camframe qr")); box.appendChild(el("div", "camtip", c.pc ? "PC 화면의 짝 QR 을 노란 칸에 · 보기용: 가운데 = 읽었다고 치기" : DEMO ? "보기용 예시 · QR 은 PC가 읽어요" : c.qrErr ? "PC 에 못 붙어요 · 다시 시도 중" : "QR 을 노란 칸에 · 알아서 읽어요")) }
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
    else hint(mode === "qr" ? ["", "알아서 읽음"] : ["가운데", mode === "scan" ? "스캔" : "찍기"], ["좌우", "칸"], ["위아래", "줌"]);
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
      if (c.multi) hint(["가운데", "체크"], ["길게", "넘기기"], ["전환", "풀기"]); else hint(["가운데", "크게"], ["길게", "여러 장"], ["Esc", "뒤로"]);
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
      const ops = el("div", "ops camops"), its = sessItems(c); c.sel = Math.max(0, Math.min(c.sel || 0, its.length - 1));
      ops.appendChild(el("div", "fh", "어느 세션에 보낼까"));
      its.forEach((it, i) => { const on = i === c.sel, asks = it.sid && sessAsks(it.sid), o = el("div", "op" + (it.cls ? " " + it.cls : "") + (asks ? " asks" : "") + (on ? " sel" : "")); if (it.no) o.appendChild(el("span", "no", it.no)); o.appendChild(document.createTextNode(it.t));
        if (on && ph && it.sid && !asks) { o.classList.add("hcr"); o.appendChild(el("span", "lh", c.sending ? "보내는 중…" : "길게")); xhBar(o, c, i) } ops.appendChild(o) });
      view.appendChild(ops);
      const so = ops.querySelector(".op.sel"); if (so) { const vh = ops.clientHeight, y = so.offsetTop, h = so.offsetHeight; ops.scrollTop = y + h > vh - 6 ? y + h - vh + 6 : 0 }
      if (c.sending) hint(["", "보내는 중…"]); else if (ph) hint(["길게", "보내기"], ["음성", "말"], ["Esc", "뒤로"]); else hint(["가운데", "보내기"], ["Esc", "뒤로"]);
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
    if (c.phase === "rec") { const m = el("div", "mic"); m.id = "micdot"; m.innerHTML = '<svg viewBox="0 0 24 24" fill="#fff"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M6 11a6 6 0 0 0 12 0" stroke="#fff" stroke-width="2" fill="none"/><path d="M12 17v4" stroke="#fff" stroke-width="2"/></svg>'; vc.appendChild(m); const ts = c.target && find(c.target); vc.appendChild(el("div", "big", "듣는 중")); vc.appendChild(el("div", "sub", c.dfix ? "떼면 고칠 말로 그 세션에" : c.handN || c.msgN ? "떼면 넘길 때 붙일 한마디로" : c.recT ? "떼면 이 녹음에 붙일 한마디로" : c.camN ? "떼면 사진에 붙일 말로" : c.photoN ? "떼면 사진 메모로" : c.newS ? "떼면 새 세션 할 일로" : c.recT ? "보낼 세션 이름을 말해 줘" : ts ? "떼면 「" + ts.title + "」에 보냄" : "떼면 이 말로 세션 찾기")); hint(["떼기", c.camN || c.photoN || c.handN || c.recT ? "붙이기" : ts || c.dfix ? "보내기" : "찾기"], ["Esc", "취소"]) }
    else if (c.phase === "stt") { vc.appendChild(el("div", "big", "받아 적는 중…")); hint(["Esc", "취소"]) }
    else if (c.phase === "keep") {
      vc.appendChild(el("div", "big", "못 보냈어요")); vc.appendChild(el("div", "sub", c.why));
      vc.appendChild(el("div", "sub", "녹음은 그대로 있어요 (" + durLong(Math.round(c.buf.length / 16000)) + ")")); vc.appendChild(el("div", "sub", "가운데 = 다시 보내기 · 뒤로 키 = 버리기"));
      hint(["가운데", "다시 보내기"], ["Esc", "버리기"]);
    }
    else { vc.appendChild(el("div", "big", "말한 글")); vc.appendChild(el("div", "said", c.text)); vc.appendChild(el("div", "sub", "가운데 = 다시 넣기 · 뒤로 키 = 버리기")) }   // 1.6.20 phase "said" (saidOpen)
  }
  if (pendingSend) {
    const left = Math.max(0, Math.ceil((pendingSend.at - Date.now()) / 1000)), u = el("div", "undo");
    u.appendChild(el("div", "ut", left + " · " + pendingSend.label));
    u.appendChild(el("div", "uh", "뒤로 키 = 취소"));
    const bar = el("div", "ub"); bar.style.width = Math.max(0, (pendingSend.at - Date.now()) / UNDO_MS * 100) + "%"; u.appendChild(bar);
    scr.appendChild(u);
  }
  if (banner) { const b = el("div", "ban " + banner.state); b.appendChild(el("div", "k", ST[banner.state])); b.appendChild(el("div", "t", banner.title)); b.appendChild(el("div", "h", "가운데 = 열기 · Esc = 닫기")); scr.appendChild(b) }
  if (toastT && !pendingSend) scr.appendChild(toastEl());
  BOARD.shown = boardOn();
  if (BOARD.shown || sleeping) { const lk = lockEl(BOARD.shown); scr.appendChild(lk); lockFit(lk) }
  leds();
}
function recWhen(c) { const t = new Date(c.at), d = new Date(), same = t.toDateString() === d.toDateString(); return (same ? "" : (t.getMonth() + 1) + "/" + t.getDate() + " ") + String(t.getHours()).padStart(2, "0") + ":" + String(t.getMinutes()).padStart(2, "0") }
function recLine(c) {
  if (c.inbox) {
    if (c.status === "working") return (c.step || "읽는 중") + "…";
    if (c.status === "queued") { const s = find(c.sent_to); return "「" + (s ? s.title : "세션") + "」 차례 끝나면 들어감" }
    if (!c.new && c.sent_to) { const s = find(c.sent_to); return "→ 「" + (s ? s.title : "세션") + "」 에 보냄" }
    return (c.gist || [])[(c.gist || []).length - 1] || "";
  }
  if (c.status === "working") return (c.step || "받아 적는 중") + "…";
  if (c.status === "failed") return "실패 · " + (c.err || "").slice(0, 40);
  if (c.status === "queued") { const s = find(c.sent_to); return "「" + (s ? s.title : "세션") + "」 차례 끝나면 들어감" }
  return (c.gist && c.gist[0]) || c.title || "소리 파일 · 길게 = 같이 넘기기";
}
const APP = { "톡": "a-ka", "텔레": "a-tg", "메일": "a-ml", "통화": "a-ca", "회의": "a-mt", "녹음": "a-mt" };
function appCls(c) { return " app " + (APP[c.kind] || "a-mt") }
function tabsBar(scr, view) {
  const T = tabNow(), bar = el("div", "tabs");
  TABS.filter(t => (t.k === "muse") === (T.k === "muse")).forEach(t => { const b = el("div", "tb " + t.cls + (t === T ? " on" : "")), n = t.k === "muse" ? (typeof hvUnseen === "function" ? hvUnseen(t.sid) : 0) : tabBadge(t); if (t.k === "muse") b.appendChild(el("span", "hvsn", t.n)); else b.innerHTML = APPICON[t.k] || (t.k === "gal" ? PHOTOS_SVG : IC_SVG[t.k]) || ""; b.dataset.t = t.t; b.title = t.n; if (n) b.appendChild(el("i", null, n > 99 ? "99" : String(n))); bar.appendChild(b) });
  if (T.k === "muse") { view.style.top = (DEMO ? 0 : SB_H) + "px"; return } view.style.top = (58 + (DEMO ? 0 : SB_H)) + "px"; if (typeof hvHead === "function") hvHead(scr, view);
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
    g.appendChild(el("div", "r2", "다 빠짐 · 3초 안 뒤로 키 = 취소")); return g }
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
  if (s.handItem) { const g = el("div", "it group handit" + (sel ? " sel" : "")), r1 = el("div", "r1"); r1.appendChild(el("div", "tt", s.n + " 개 세션에 넘기기")); r1.appendChild(el("div", "ag", "›")); g.appendChild(r1);
    g.appendChild(el("div", "r2", "길게 = 고르기 · 풀기")); return g }
  if (s.newSess) { const g = el("div", "it group newsess" + (sel ? " sel" : "")), r1 = el("div", "r1"); r1.appendChild(el("div", "tt", "＋ 새 세션")); r1.appendChild(el("div", "ag", "›")); g.appendChild(r1);
    g.appendChild(el("div", "r2", "")); return g }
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
  if (T.k === "game") return it.game ? "게임" : "~tools"; if (T.k === "cam" || T.k === "gal") return "~tools";
  return it.allSeen ? "~all" : it.pastItem ? "~past" : "새 " + T.n;
}
const IC_SVG = {
  pt: '<svg viewBox="0 0 36 36"><rect x="7" y="8.5" width="22" height="14.5" rx="2" fill="#fff"/><path d="M18 23v4.2M13 28.2h10" stroke="#fff" stroke-width="2.2" stroke-linecap="round"/><path d="M15.4 12.6l5.6 3.2-5.6 3.2z" fill="#ff9f0a"/></svg>',
  board: '<svg viewBox="0 0 36 36"><rect x="8" y="8" width="20" height="20" rx="3.4" fill="#fff"/><circle cx="13" cy="13.6" r="1.9" fill="#ff3b30"/><circle cx="13" cy="18.6" r="1.9" fill="#0a84ff"/><circle cx="13" cy="23.6" r="1.9" fill="#30d158"/><path d="M17 13.6h7M17 18.6h7M17 23.6h5" stroke="#8e8e93" stroke-width="1.9" stroke-linecap="round"/></svg>',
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
  if (s.handItem) return ["w", "→"];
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
  if (s.id && s.bell) { const tt = bd.querySelector(".tt"); if (tt) { const b = el("span", "bell"); b.innerHTML = BELL_SVG; tt.appendChild(b) } }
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
function kClock(t) { const m = String(t || "").match(/^(\d{1,2}):(\d{2})/); if (!m) return t || ""; const h = +m[1]; return (h < 12 ? "오전 " : "오후 ") + ((h + 11) % 12 + 1) + ":" + m[2] }
function kTime(at, k) {
  const t = new Date(at); if (isNaN(t)) return "";
  const d = new Date(), y = new Date(d - 864e5), hm = String(t.getHours()).padStart(2, "0") + ":" + String(t.getMinutes()).padStart(2, "0");
  if (t.toDateString() === d.toDateString()) return k === "텔레" ? hm : kClock(hm);
  if (t.toDateString() === y.toDateString()) return "어제";
  if (k === "텔레") return d - t < 6 * 864e5 ? "일월화수목금토"[t.getDay()] : String(t.getMonth() + 1).padStart(2, "0") + "." + String(t.getDate()).padStart(2, "0");
  return (t.getMonth() + 1) + "월 " + t.getDate() + "일";
}
function mmss(sec) { sec = Math.max(0, Math.round(sec || 0)); const h = Math.floor(sec / 3600), m = Math.floor(sec % 3600 / 60), s = String(sec % 60).padStart(2, "0"); return h ? h + ":" + String(m).padStart(2, "0") + ":" + s : m + ":" + s }
function whenLong(at) {
  const t = new Date(at); if (isNaN(t)) return "";
  const hm = kClock(String(t.getHours()).padStart(2, "0") + ":" + String(t.getMinutes()).padStart(2, "0")), d = new Date();
  if (t.toDateString() === d.toDateString()) return hm;
  if (t.toDateString() === new Date(d - 864e5).toDateString()) return "어제 " + hm;
  return (t.getMonth() + 1) + "월 " + t.getDate() + "일 " + hm;
}
function durLong(sec) { sec = Math.round(sec || 0); const h = Math.floor(sec / 3600), m = Math.floor(sec % 3600 / 60), x = sec % 60; return ((h ? h + "시간 " : "") + (m ? m + "분 " : "") + (h ? "" : x + "초")).trim() }
function wave(seed, n) {
  const w = el("div", "wave"); let x = 7; for (const ch of String(seed)) x = (x * 33 + ch.charCodeAt(0)) >>> 0;
  for (let i = 0; i < n; i++) { x = (x * 1103515245 + 12345) >>> 0; const b = el("i"); b.style.height = (16 + (x >>> 16) % 84) + "%"; w.appendChild(b) }
  return w;
}
function memoRow(s, sel) {
  const c = s.card, pk = RPICK.has(String(c.id)), g = el("div", "it vr " + c.status + (sel ? " sel" : "") + (pk ? " pk" : "")), r2 = el("div", "r2b");
  g.appendChild(el("div", "tt", (pk ? "✓ " : "") + recName(c)));
  r2.appendChild(el("span", null, c.kind + " · " + kTime(c.at, "메일"))); r2.appendChild(el("span", "du", c.status === "working" ? (c.step || "받아 적는 중") + "…" : c.dur ? mmss(c.dur) : "")); g.appendChild(r2);
  if (sel) { g.appendChild(wave(c.id, 44)); g.appendChild(el("div", "r2", recLine(c))) }
  return g;
}
function recBtn(sel) {
  const g = el("div", "it recb" + (meet ? " on" : "") + (sel ? " sel" : "")), b = el("span", "rb"); b.appendChild(el("i")); g.appendChild(b);
  g.appendChild(el("div", "rl", meet ? "녹음 중 · " + meetClock() : MEETS.cut ? "끊긴 녹음 잇기" : MEETS.up.some(m => m.q.length) ? "앞 녹음 올리는 중" : "회의 녹음"));
  return g;
}
function miniRow(t, sel, cls, right) { const g = el("div", "it mini " + cls + (sel ? " sel" : "")); g.appendChild(el("div", "tt", t)); if (right) g.appendChild(el("div", "tm", right)); return g }
const PHOTOS_SVG = '<svg viewBox="0 0 68 68">' + ["#fdc02f", "#f7932a", "#ec4a3f", "#c8409f", "#8a4ccb", "#3f7ff5", "#2db7e7", "#5bc45a"].map((c, i) => '<ellipse cx="34" cy="21.5" rx="7.2" ry="11.5" fill="' + c + '" opacity=".86" transform="rotate(' + i * 45 + ' 34 34)"/>').join("") + "</svg>";
function starGrid(view, items, c) {
  const grid = el("div", "sgrid"); view.appendChild(grid);
  items.forEach((s, i) => {
    const rom = s.game && String(s.game).startsWith("rom:");
    const [k, html, lab] = s.ptItem ? ["pt", IC_SVG.pt, "발표 리모컨"] : s.boardItem ? ["brd", IC_SVG.board, "상태판"] : s.camItem ? ["cam", IC_SVG.cam, "카메라"] : s.galItem ? ["gal", PHOTOS_SVG, "갤러리"] : s.musItem ? ["mus", IC_SVG.note, "음악"]
      : s.game ? (rom ? ["rom", "", s.t] : ["star", APPICON.game, s.t]) : ["m", "", s.t || "?"];
    const short = String(lab).replace(/\s*[(（].*$/, "") || lab;
    const g = el("div", "it gi" + (i === c.sel ? " sel" : "")), ic = el("span", "sic " + k);
    if (html) ic.innerHTML = html; else ic.textContent = [...String(lab).trim()][0] || "?";
    g.appendChild(ic); g.appendChild(el("div", "sl", short)); grid.appendChild(g);
  });
  const s = items[c.sel]; if (!s) return;
  const inf = el("div", "sinfo");
  inf.appendChild(el("b", null, s.ptItem ? "발표 리모컨" : s.boardItem ? "상태판" : s.camItem ? "카메라" : s.galItem ? "갤러리" : s.musItem ? "음악" : s.t || ""));
  inf.appendChild(document.createTextNode(s.ptItem ? "PC 의 PPT · PDF 쪽 넘기기" : s.boardItem ? "세션 상태 · 시계 · 충전 중이면 저절로" : s.camItem ? "사진" : s.galItem ? (GAL.list.length ? GAL.list.length + "장" : "찍은 사진 없음") : s.musItem ? (MUS.list.length ? MUS.list.length + "곡" : "곡 없음") : s.d || ""));
  view.appendChild(inf);
}
function appRows(view, items, c, T, calm) {
  const K = T ? T.k : c.v === "inbox" ? c.kind : null, sk = SKIN[K]; if (!sk) return false;
  $("scr").dataset.app = sk;
  if (sk === "star") { if (calm) view.appendChild(calm); starGrid(view, items, c); return true }
  let pin = null;
  if (T) {
    const hd = el("div", "ahd"), ai = items.findIndex(x => x.allSeen), ri = items.findIndex(x => x.kaRead);
    hd.appendChild(el("span", "at", { ka: "채팅", tg: "대화", ml: "받은 편지함", vm: "모든 녹음" }[sk]));
    if (ri >= 0) hd.appendChild(miniRow("새로 읽기", ri === c.sel, "all kard"));
    if (ai >= 0) hd.appendChild(miniRow("모두 읽음", ai === c.sel, "all"));
    view.appendChild(hd);
  }
  if (calm) view.appendChild(calm);
  items.forEach((s, i) => {
    const sel = i === c.sel;
    if (s.allSeen) { if (!T) view.appendChild(miniRow("모두 읽음", sel, "all")) }
    else if (s.kaRead) { if (!T) view.appendChild(miniRow("새로 읽기", sel, "all")) }
    else if (s.pastItem) view.appendChild(miniRow("지난 것 " + s.n + "개 ›", sel, "past"));
    else if (s.inItem) view.appendChild(miniRow("폰 녹음 가져오기 ›", sel, "past recin"));
    else if (s.meetItem) pin = recBtn(sel);
    else if (s.rec) view.appendChild(memoRow(s, sel));
    else { const g = item(s, sel); decorate(g, s); g.classList.add("g1", "gl"); view.appendChild(g) }
  });
  if (pin) { pin.classList.add("pin"); $("scr").appendChild(pin); view.style.bottom = (land && !game ? 26 + 70 : 34 + 108) + "px" }
  return true;
}
function memoHead(card) {
  const h = el("div", "vhd");
  h.appendChild(el("div", "vt", recName(card)));
  h.appendChild(el("div", "vs", [card.kind, whenLong(card.at), card.dur ? durLong(card.dur) : ""].filter(Boolean).join(" · ")));
  h.appendChild(wave(card.id, 60));
  return h;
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
  if (r.danger && body.behavior === "allow") { edge(); toast("위험 명령 · 세션 화면에서 1.5초 길게"); return }
  const s = data && data.sessions.find(x => x.req && x.req.id === r.id);
  queueSend({ r, body: Object.assign({ id: r.id }, body), msg, sid: s ? s.id : null, now: !!body.pc });
}
let camStream = null, camBusy = false;
const camVid = document.createElement("video"); camVid.muted = true; camVid.autoplay = true; camVid.playsInline = true; camVid.setAttribute("playsinline", ""); camVid.setAttribute("muted", "");
const camBox = document.createElement("div"); camBox.className = "cambox"; camBox.appendChild(camVid); $("camLayer").appendChild(camBox);
function camOpen() { stack.push({ v: "cam", sel: 0, mode: 0, zoom: 0 }); tick(); draw(); galOpen().then(() => { if (cur().v === "cam") draw() }) }   // 구석의 마지막 사진
async function camStart(c) {
  camBusy = true;
  try {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) throw { name: "NoApi" };
    const st = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: "environment" }, width: { ideal: 1920 }, height: { ideal: 1080 } }, audio: false });
    if (!stack.some(x => x.v === "cam")) { st.getTracks().forEach(t => t.stop()); return }
    camStream = st; camVid.srcObject = st; try { await camVid.play() } catch (e) {}
  } catch (e) { c.err = (e && e.name) || "Error" }
  finally { camBusy = false }
  if (cur() === c) draw();
  if (cur() === c && camMode(c) === "qr" && !c.qr) qrLoop(c);
}
function camStop() { const st = camStream; camStream = null; camVid.srcObject = null; camVid.style.transform = ""; clearTimeout(qrT); if (st) st.getTracks().forEach(t => t.stop()) }
const CAM_IDLE_MS = 180000;                                            // 01/02 3 분 손 안 대면 끔 = 칸 첫 화면
setInterval(() => { const c = cur(); if (c.v === "cam" && !c.busy && !l1.down && Date.now() - touchAt >= CAM_IDLE_MS) { stack = [stack[0]]; draw() } }, 1000);
function camErrText(n) { return n === "NotAllowedError" ? "카메라 허락이 꺼져 있어요 · 브라우저 설정에서 켜 줘" : n === "NotFoundError" ? "카메라가 없어요" : n === "NoApi" ? "이 브라우저는 카메라를 못 써요 (https 주소로)" : "카메라 오류 (" + n + ")" }
const CAM_MODES = [["photo", "사진"]], ZOOMS = [1, 1.5, 2, 3, 4];
let qrT = null;
function camMode(c) { return CAM_MODES[c.mode || 0][0] }
function camSide(c, d) {
  if (c.qr || c.busy) { edge(); return }
  const m = Math.max(0, Math.min(CAM_MODES.length - 1, (c.mode || 0) + d)); if (m === (c.mode || 0)) { edge(); return }
  c.mode = m; tick(); draw(); if (camMode(c) === "qr") qrLoop(c); else clearTimeout(qrT);
}
function camZoom(c, d) {
  const z = Math.max(0, Math.min(ZOOMS.length - 1, (c.zoom || 0) + d)); if (z === (c.zoom || 0)) { edge(); return }
  c.zoom = z; camVid.style.transform = ZOOMS[z] > 1 ? "scale(" + ZOOMS[z] + ")" : ""; tick(); draw();
}
function camFrame(c, maxPx) {
  const z = ZOOMS[c.zoom || 0], w0 = camVid.videoWidth, h0 = camVid.videoHeight, sw = w0 / z, sh = h0 / z, k = Math.min(1, maxPx / Math.max(sw, sh));
  const cv = document.createElement("canvas"); cv.width = Math.round(sw * k); cv.height = Math.round(sh * k);
  cv.getContext("2d").drawImage(camVid, (w0 - sw) / 2, (h0 - sh) / 2, sw, sh, 0, 0, cv.width, cv.height); return cv;
}
function thumbOf(cv) { const k = Math.min(1, 320 / Math.max(cv.width, cv.height)), t = document.createElement("canvas"); t.width = Math.round(cv.width * k); t.height = Math.round(cv.height * k); t.getContext("2d").drawImage(cv, 0, 0, t.width, t.height); return t }
function toBlobP(cv, q) { return new Promise(res => cv.toBlob(res, "image/jpeg", q)) }
function newId() { return Date.now().toString(36) + Math.random().toString(36).slice(2, 6) }
async function galAdd(cv, extra, blob) {
  await galOpen();                                                       // 갤러리에 안 들어간 채 찍어도 저장됨
  const b = blob || await toBlobP(cv, 0.85), t = await toBlobP(thumbOf(cv), 0.7); if (!b) return null;
  const ph = Object.assign({ id: newId(), at: Date.now(), w: cv.width, h: cv.height, blob: b, thumb: t || b, sent: [] }, extra || {}); galPut(ph); return ph;
}
const GAL = { db: null, ok: false, list: [], urls: {}, ready: null };
function galOpen() {
  if (GAL.ready) return GAL.ready;
  GAL.ready = new Promise(res => {
    try {
      const rq = indexedDB.open("hermesGallery" + (DEMO ? "Demo" : ""), 1);
      rq.onupgradeneeded = () => rq.result.createObjectStore("p", { keyPath: "id" });
      rq.onerror = () => res(false);
      rq.onsuccess = () => { GAL.db = rq.result; const g = GAL.db.transaction("p").objectStore("p").getAll();
        g.onsuccess = () => { GAL.list = (g.result || []).concat(GAL.list).sort((a, b) => b.at - a.at); GAL.ok = true; res(true) }; g.onerror = () => res(false) };
    } catch (e) { res(false) }
  });
  return GAL.ready;
}
function galStore(ph, del) { if (!GAL.db) return; try { const os = GAL.db.transaction("p", "readwrite").objectStore("p"); if (del) os.delete(ph.id); else os.put(ph) } catch (e) {} }
function galPut(ph) { GAL.list.unshift(ph); galStore(ph) }
function galFind(id) { return GAL.list.find(x => x.id === id) }
function galUrl(ph, big) { const k = ph.id + (big ? "b" : "t"); return GAL.urls[k] || (GAL.urls[k] = URL.createObjectURL(big ? ph.blob : ph.thumb)) }
function galDel(id) { const ph = galFind(id); if (!ph) return; GAL.list = GAL.list.filter(x => x !== ph); ["b", "t"].forEach(x => { if (GAL.urls[id + x]) { URL.revokeObjectURL(GAL.urls[id + x]); delete GAL.urls[id + x] } }); galStore(ph, true) }
function galView() { stack.push({ v: "gal", sel: 0 }); tick(); draw(); galOpen().then(() => { if (cur().v === "gal") draw() }) }
function markSent(ph, what) { ph.sent = (ph.sent || []).filter(x => x !== what).concat([what]).slice(-4); galStore(ph) }
function photoErr(e) { return (e && e.name === "TimeoutError" ? "PC 응답 없음" : e instanceof TypeError ? "PC 에 못 보냈어요" : String((e && e.message) || "못 보냈어요")).slice(0, 28) }
async function photoPost(q, blob) {
  const r = await fetch("/api/photo?" + q, { method: "POST", headers: { "Content-Type": "image/jpeg" }, body: blob, signal: AbortSignal.timeout(30000) });
  const j = await r.json(); if (!j.ok) throw new Error(j.error || "못 보냈어요"); return j;
}
function stopSession(s) { queueSend({ stop: true, sid: s.id, msg: "멈추기 · " + s.title }) }
function queueSend(p) {
  if (HD.panel) p.panel = true;
  if (pendingSend) flushSend();
  nextAsk(p);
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
// 01/02 물음에 답하면 확인 글 (「보냄」 1.5 초 · 되돌리기 띠 3 초) 이 사라질 때 다음 물음 세션으로. 갈 곳은 답한 순간의 탭 줄에서 오른쪽 (없으면 맨 왼쪽부터): 답하면 줄이 다시 섞임
let NQ = null;
function askOpen(sid) { const s = queue().find(x => x.id === sid); return !!s && !(s.req && MUSE.isSent(s.req)) }
function askNext(sid) { const L = TABS.filter(t => t.sid).map(t => t.sid), i = L.indexOf(sid); return L.slice(i + 1).concat(L.slice(0, Math.max(0, i))).find(askOpen) || "" }
function nextAsk(p) {
  NQ = null; if (p.panel || p.stop || p.allSeen || (p.body && p.body.again) || !(p.r || p.tell) || !queue().some(x => x.id === p.sid)) return;
  NQ = { p, from: p.sid, to: askNext(p.sid), at: Date.now() + (p.now ? 1500 : 0) };
}
function nqTick() {
  const n = NQ; if (!n) return;
  if (sleeping || BOARD.shown || game || !MUSE.here() || tabNow().sid !== n.from) { NQ = null; return }   // 그새 다른 곳으로 감 · 화면 꺼짐
  if (pendingSend || Date.now() <= n.at || l1.down || HC.on || keyHeld()) return;   // 누르던 키의 뗌이 다음 물음에 안 먹게
  NQ = null; const to = askOpen(n.to) ? n.to : askNext(n.from); if (to) hvSlide(1, 0, () => hvGo(to));
}
setInterval(nqTick, 100);
function keyHeld() { return !!$("pad").dataset.dir || ["kEsc", "kVoice"].some(id => $(id).classList.contains("down")) }
function flushSend() { const p = pendingSend; if (!p) return; pendingSend = null; clearTimeout(send.t); clearInterval(send.i); doSend(p) }
function cancelSend() {
  const p = pendingSend; pendingSend = null; NQ = null; clearTimeout(send.t); clearInterval(send.i); beep([392], 0.08, 0.12);
  if (p && (p.draft || p.dfix)) { stack = [stack[0]]; stack.push({ v: "draft", id: p.draft || p.dfix, sel: 0 }) }
  else if (p && p.rec) { stack = [stack[0]]; openRec(p.rec) }
  else if (p && p.sid && find(p.sid)) { stack = [stack[0]]; hvGo(p.sid) }
  if (p && p.typed) hdBack(p, "");
  toast("취소함"); if (p && p.said) saidOpen(p.sid, p.text);
}
// 1.6.20 말한 글을 들고 있는 화면: 3 초 세는 중 취소 · 「언제 넣을까」 에서 뒤로. 가운데 = 다시 넣기 (지금 말한 것과 같은 길) · 아래 키 = 버리기
function heldVoice(c) { return c.v === "voice" && (c.phase === "keep" || c.phase === "said") }   // 못 보낸 녹음 · 말한 글
function isCut(c) { return c.v === "lst" && c.k === "cut" }
function saidGone() { edge(); toast("세션이 빠져 말을 못 보냈어요", 2) }
function saidOpen(sid, text) { if (!find(sid)) { saidGone(); return } stack.push({ v: "voice", phase: "said", target: sid, text }); draw() }
function saidAgain(c) { stack.pop(); tick(); if (!voiceTell(c.target, c.text)) saidOpen(c.target, c.text) }
function saidTick() { const c = cur(); if ((c.v === "voice" && c.phase === "said" && !find(c.target)) || (isCut(c) && !find(c.sid))) { stack.pop(); saidGone() } }
function voiceTell(sid, text) {                                          // 말한 글 → 그 세션. 일하는 중 = 대기열에 / 멈추고 먼저 (1.5)
  const ts = find(sid);
  if (ts && ts.state === "working" && !ts.req && !matchNo(text)) { if (pendingSend) flushSend(); stack.push({ v: "lst", k: "cut", sid: ts.id, text, sel: 0 }); tick(); draw(); return true }
  const ok = hvTell(sid, text, true).ok; draw(); return ok;
}
async function doSend(p) {
  let ok = false, err = "", how = "", mid = null, path = "", body = null, down = false;
  if (p.cut || p.tell || p.r || p.hand) p.cid = p.cid || newId();                // 1.5 말마다 고유 cid (다시 보내도 뇌가 한 번만 넣음)
  try {
    const post = (u, b) => { path = u; body = b; return fetch(u, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b), signal: AbortSignal.timeout(10000) }) };
    let res = p.stop ? await post("/api/stop", { id: p.sid })
              : p.rec ? await post("/api/rec", { id: p.rec, act: p.act, sid: p.sid })
              : p.cut ? await post("/api/cut", { sid: p.sid, text: p.text, cid: p.cid })
              : p.tell ? await post("/api/tell", { sid: p.sid, text: p.text, cid: p.cid })
              : p.hand ? await post(p.hand.path, Object.assign({}, p.hand.body, { cid: p.cid }))
              : await post("/api/answer", p.cid ? Object.assign({}, p.body, { cid: p.cid }, p.panel ? { from: "panel" } : {}) : p.body);
    if (p.cut && res.status === 404) { toast("PC 판이 낮아 못 멈춰요 · 대기열로"); res = await post("/api/tell", { sid: p.sid, text: p.text, cid: p.cid }) }   // 옛 뇌
    if (NET_DOWN.includes(res.status) || res.status === 401) throw new TypeError("down");   // 1.6.12 401 = 로그인이 풀림 → 쌓아 두었다가 다시 들어오면 보냄
    if (p.hand && res.status === 404) { const e = await res.json().catch(() => ({})); if (p.hand.fail) p.hand.fail(); sendFail(); toast(e.error || "PC 판이 낮아 아직 못 넘겨요"); draw(); return }
    const j = await res.json(); ok = !!j.ok; err = j.error || ""; how = j.how || ""; mid = j.mid != null ? j.mid : null;
  } catch (e) { err = "PC 에 못 보냈어요"; down = e instanceof TypeError || (e && (e.name === "TimeoutError" || e.name === "AbortError")) }
  if (!ok && down && p.cid && path) {                                   // 12 연결이 안 됨 → 쌓아 두고 다시 붙으면 보냄
    outqAdd({ cid: p.cid, path, body, rid: p.rid || (p.body && p.body.id) || "", sid: p.sid || "", label: String(p.label || p.msg || "").replace(/^보냄 · /, "").slice(0, 40), at: Date.now() });
    if (p.hand && p.hand.done) p.hand.done();
    sendFail(); toast("못 보냄 · 다시 붙으면 보냄"); draw(); return;
  }
  if (!ok) { if (NQ && NQ.p === p) NQ = null; sendFail(); if (p.hand && p.hand.fail) p.hand.fail(); MUSE.unsent(p); if ((p.tell || p.cut) && !p.rid) hdBack(p, err || "못 보냈어요"); toast(err || "못 보냈어요"); draw(); return }
  obMark(p.sid, how, mid); MUSE.sentOk(p);
  if (p.hand && p.hand.done) p.hand.done();
  if (p.tell && !p.dfix && p.text && p.text.length <= 80) PHR.last = p.text;   // 자주 쓰는 말에 「방금 보낸 말 넣기」
  if (p.stop) { HD.stopAt[p.sid] = Date.now(); hdNotify() }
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
const recDetail = {};
function openRec(cid) { seen.add("rec:" + cid); stack.push({ v: "rec", id: cid, scroll: 0, zone: "top", opt: -1 }); fetchRec(cid) }
function recTargets(c) {
  const A = all().filter(s => !s.personal), out = [], add = s => { if (s && !out.includes(s) && out.length < 4) out.push(s) };
  const words = [c.title, c.who].concat(c.gist || []).join(" ").split(/[\s·,()/]+/).filter(w => w.length >= 2);
  const score = s => { const t = s.title.replace(/\s/g, ""); return words.filter(w => t.includes(w) || w.includes(t)).length };
  add(A.find(s => s.id === c.session));
  A.map(s => [score(s), s]).filter(x => x[0] > 0).sort((a, b) => b[0] - a[0]).forEach(x => add(x[1]));
  A.filter(s => s.state !== "done").forEach(add); A.filter(s => s.state === "done").forEach(add);
  return out;
}
function recSpoken(cid, text) {
  const card = findRec(cid); if (!card || card.status !== "ready") { edge(); toast("아직 보낼 수 없어요"); draw(); return }
  const its = recItems(card), no = matchNo(text);
  const byNo = no && its.find(x => x.no === String(no)); if (byNo) return recAct(card, byNo);
  const words = text.replace(/[.,!?]/g, " ").split(/\s+/).filter(w => w.length >= 2).map(w => w.replace(/(에|으로|로|한테|에게)$/, ""));
  const hits = all().filter(s => words.some(w => w.length >= 2 && s.title.replace(/\s/g, "").includes(w)));
  if (hits.length !== 1) { edge(); toast(hits.length ? "세션이 " + hits.length + "개 · 더 자세히" : "「" + text.slice(0, 12) + "」 세션 없음"); draw(); return }
  recAct(card, { act: "send", sid: hits[0].id });
}
function matchNo(text) {
  const m = (text || "").trim().replace(/[.!?。]/g, "").match(/^(?:(\d)\s*번?|([일이삼사])\s*번)$/);   // 01/02 한글 숫자 = 「번」 이 붙었을 때만 (「이」 한 글자는 말)
  return m ? (m[1] ? parseInt(m[1], 10) : "일이삼사".indexOf(m[2]) + 1) : null;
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
function padSide(d) { const c = cur(); if (c.v === "voice" && c.phase === "said" && !game) { if (!input()) edge(); return } if (c.v === "pt" && !game) { if (input()) return; ptKey(c, d > 0 ? "next" : "prev"); return } if (c.v === "lst" && c.k === "phr" && !game) { if (input()) return; if (d < 0) esc(); else phrDel(c); return } if (c.v === "pdf" && !game) { if (input()) return; pdfMove(c, d, 0); return } if (c.v === "cam" && !game) { if (input()) return; camSide(c, d); return } if (c.v === "photo" && !game) { if (input()) return; photoStep(c, d); return } if (c.v === "gal" && !game) { if (input()) return; galMove(c, d); return } if (c.v === "music" && !game) { if (input()) return; musPad(d); return } if (stack.length > 1 && !game) { if (input()) return; if (d < 0) esc(); else edge(); return } side(d) }
// 갤러리 (세 칸): 좌우 = 한 장씩 · 위아래 = 윗줄 · 아랫줄 (그 칸이 없으면 마지막 사진, 맨 위 · 맨 아래 줄에서 더 = 톡)
const GCOLS = 3;
function galMove(c, d, row) {
  const n = GAL.list.length, s = c.sel || 0; let s2 = s + d * (row ? GCOLS : 1);
  if (row) { const last = Math.floor((n - 1) / GCOLS) * GCOLS + s % GCOLS; if (s2 < 0) s2 = s % GCOLS; if (s2 > n - 1) s2 = Math.min(last, n - 1) }
  if (!n || s2 === s || s2 < 0 || s2 > n - 1) { edge(); return }
  c.sel = s2; c.armed = false; const r = inRoll; inRoll = true; try { tick() } finally { inRoll = r } draw();
}
function photoStep(c, d) {
  if (c.menu || c.sending) { edge(); return }
  const i = GAL.list.findIndex(x => x.id === c.id), j = i + d;
  if (i < 0 || j < 0 || j >= GAL.list.length) { edge(); return }
  c.id = GAL.list[j].id; c.armed = false;
  const g = stack[stack.length - 2]; if (g && g.v === "gal") g.sel = j;
  tick(); draw();
}
const SPEEDS = [1, 2, 4];
function gameSpeed() {
  const g = game; if (!g || g.menu) return;
  g.speed = SPEEDS[(SPEEDS.indexOf(g.speed || 1) + 1) % SPEEDS.length];
  if (g.emu && EMU && !g.status) try { EMU.setFastForwardMultiplier(g.speed) } catch (e) {}
  g.flash = { t: g.speed > 1 ? "빨리 감기 ×" + g.speed : "보통 속도", until: Date.now() + 1200 }; beep([g.speed > 1 ? 1320 : 880], 0.03, 0.06); hap("tick");
}
// 잠깐 뜨는 알림 (1.6.10 위쪽 진한 띠): kind 0 보통 · 1 됨 ✓ · 2 못 함 !. 새 알림마다 표시를 새로 정해 앞 표시가 안 남음
function toast(t, kind = 0, ms = 1500) { toastT = t; toastK = kind; draw(); clearTimeout(toast.t); toast.t = setTimeout(() => { toastT = null; toastK = 0; draw() }, ms) }
// 첫 「 · 」 앞 = 제목 · 뒤 = 까닭. 앞이 한 글자 (UTF-8 6 바이트 미만, 「폰 · PC 에서 …」) 면 나열이라 안 나눔. 못 함 알림만 맨 끝 (…) = 점검 글
function toastEl() {
  let t = toastT, s = "", code = "";
  const at = t.indexOf(" · ");
  if (at >= 0 && new TextEncoder().encode(t.slice(0, at)).length >= 6) { s = t.slice(at + 3); t = t.slice(0, at) }
  const m = toastK === 2 && /^(.+) \(([^(]+)\)$/.exec(s); if (m) { s = m[1]; code = m[2] }
  const b = el("div", "toast" + (s ? "" : " one")), w = el("div", "tw");
  if (toastK) b.appendChild(el("div", "ti" + (toastK === 2 ? " bad" : ""), toastK === 2 ? "!" : "✓"));
  w.appendChild(el("div", "tt", t)); if (s) w.appendChild(el("div", "ts", s)); if (code) w.appendChild(el("div", "tc", code));
  b.appendChild(w); return b;
}
// 1.6.28 세션마다 색 (뇌 = 키만, 없거나 모르는 키 = 주황): 앞 불빛 셋 · 세션 칸 머리 로고 귀퉁이 점 · 잠금 · 충전 중 카드 점
const SES_COLOR = { orange: "#e8590c", blue: "#2f6fed", green: "#2e9e5b", purple: "#8b5cf6", pink: "#e64980", yellow: "#f2b705" };
function sesColor(s) { const k = s && s.color; return Object.hasOwn(SES_COLOR, k) ? SES_COLOR[k] : SES_COLOR.orange }
function sesDot(s) { const d = el("i", "sesd"); d.style.backgroundColor = sesColor(s); return d }
// 불빛 (01/02 「가」): 그 세션의 색 (1.6.28) · 깜빡임 없음. 1 · 2 · 3 = 앞 세션 칸 셋, 켜짐 = 나를 기다림 (물음 · 안 본 새 답 · 1.6.26 오류로 멈춤, 10 분까지), 일하는 중 = 꺼짐. 끝 불빛 = 그 뒤 세션들의 물음 · 멈춤도 대신 (그 세션의 색). L1 = 주황, 앱 칸 새 소식 · 회의 녹음 중
const LED_N = 3;                                      // 앞 구멍 가운데 불빛 수 (실물 = 앞 셋 + L1)
function leds() {
  const L = TABS.filter(t => t.sid).map(t => find(t.sid)), ask = s => !!s && (s.state === "question" || stopLed(s));
  for (let i = 1; i <= LED_N; i++) { const h = $("h" + i), s = L[i - 1], x = ask(s) || (!!s && unseen(s)) ? s : i === LED_N ? L.slice(LED_N).find(ask) : null; if (!h) continue; h.className = "abs hole led" + (x ? " on" : ""); if (x) h.style.setProperty("--sc", sesColor(x)) }
  const k = $("kL1"); if (k) k.className = "abs" + (l1Led() ? " on" : "") + (k.dataset.down ? " down" : "");
}
function tabNews(t) {
  if (MSGT[t.k]) return msgNew(t.k) + draftsOf(t.k).length;
  if (t.k === "claude") return all().filter(s => s.state === "question" && !seen.has(qkey(s))).length;
  if (t.k === "rec") return recs().filter(r => !r.card.inbox && r.card.status === "ready" && !seen.has(r.id)).length;
  return inboxAll().filter(r => r.card.kind === t.k && r.card.new && !seen.has(r.id)).length;
}
function l1Led() { return !!meet || TABS.some(t => t.k !== "claude" && (tabNews(t) || (FEAT && drafts(t.k).length))) }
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
  bell:     { drv: 12, vib: [12, 70, 12, 70, 90] },   // 끝나면 알림 (1.4.23): 짧게 두 번 + 길게
  // 1.5 AI 무전기
  got:      { drv: 4,  vib: [22] },                   // 수신 확인 「톡」: 세션이 내 말을 받음 (outbox st → got)
  confirm:  { drv: 14, vib: [45] },                   // 길게 눌러 확정: 막대가 다 참
  pocket0:  { drv: 3,  vib: [8] },                    // 주머니 확인: 답 기다리는 것 없음 (짧고 약하게)
  pocket:   { drv: 1,  vib: [40, 180] },              // 주머니 확인: 한 번 = 답 기다리는 것 하나 (n 번 되풀이)
  ch1:      { drv: 1,  vib: [30, 90, 30, 90, 30] },   // 채널 1: 짧게 셋
  ch2:      { drv: 1,  vib: [120, 90, 30] },          // 채널 2: 길게 · 짧게
  ch3:      { drv: 1,  vib: [30, 90, 120] },          // 채널 3: 짧게 · 길게
  ch4:      { drv: 1,  vib: [120, 90, 120] },         // 채널 4: 길게 둘
  // 1.6
  link_lost: { drv: 47, vib: [250, 120, 250] },       // 뇌 연결이 10 초 넘게 끊김 (한 번)
  link_back: { drv: 24, vib: [18] },                  // 다시 붙음 「톡」
};
const HAP_GAIN = [0, 0.6, 1, 1.5], HAP_GAP = 250;
const HAPLOG = [];                                    // 최근 진동 (검사 · 확인용): {name, rep, why, t}
let inRoll = false, lastHap = null;
// rep = 같은 무늬를 HAP_GAP 쉬고 되풀이 (채널 진동: 1 번 = 끝남, 2 번 = 질문 · 허락) · why = 왜 울렸나 (기록만)
function hap(name, rep, why) {
  const h = HAP[name], g = HAP_GAIN[S.haptic == null ? 2 : S.haptic] || 0;
  if (!h || !g || (name === "dir" && S.hapWheel === false)) return;
  rep = Math.max(1, Math.min(9, rep || 1));
  lastHap = { name, drv: h.drv, level: S.haptic, t: Date.now(), rep };
  if (name !== "dir" && name !== "click") { HAPLOG.push({ name, rep, why: why || "", t: Date.now() }); if (HAPLOG.length > 40) HAPLOG.shift() }
  let vib = h.vib; for (let k = 1; k < rep; k++) vib = vib.concat(vib.length % 2 ? [HAP_GAP] : [], h.vib);
  if (vib.length % 2 === 0) vib = vib.slice(0, -1);
  if (navigator.vibrate) { const ua = navigator.userActivation; if (ua && !ua.hasBeenActive) return;   // 1.6.27 아직 화면을 한 번도 안 누름 = 브라우저가 진동을 막고 오류를 남김 → 안 부름
    try { navigator.vibrate(vib.map((ms, i) => i % 2 ? ms : Math.max(4, Math.round(ms * g)))) } catch (e) {} return }
  if (IOS_HAP) iosHap(vib);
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
function sendFail() { beep([700], 0.03, 0.06); hap("double", 1, "fail") }   // 1.6.26 보내기 · 저장 실패 = 짧게 두 번 (됨 = tick 한 번)
// ── 1.5 AI 무전기 (뇌 ↔ 기기 약속) ──
// 5 채널 진동: 세션 줄의 ch (1~4) 로 부르는 무늬를 고름. 끝남 = 1 번, 질문 · 허락 = 2 번. ch 가 없거나 설정 끔 = 예전 무늬
function chHap(s, kind, why) {
  const ch = s ? +s.ch : 0;
  if (S.hapCh !== false && ch >= 1 && ch <= 4) { hap("ch" + ch, kind === "done" ? 1 : 2, why); return }
  hap(kind === "done" ? "double" : kind === "bell" ? "bell" : "triple", 1, why);
}
// 2 · 3 보낸 말 (뇌 outbox): st queued → sent → got. 바뀐 것을 보고 got 이면 「톡」
const OBST = new Map();                              // "sid|mid" → 마지막으로 본 st
function obList(s) { return s && Array.isArray(s.outbox) ? s.outbox.filter(o => o && o.mid != null) : [] }
function obQueued(s) { return obList(s).filter(o => o.st === "queued") }
function obFailed(s) { return obList(s).filter(o => o.st === "fail") }      // 1.6.12 끝내 못 들어간 말 (까닭 why · 하루 동안)
function obTrack(d) {
  let got = 0, bad = null;
  (d.sessions || []).forEach(s => obList(s).forEach(o => {
    const k = s.id + "|" + o.mid, was = OBST.get(k);
    if (was && was !== "got" && o.st === "got") got++;
    if (was && was !== "fail" && o.st === "fail") bad = o;
    OBST.set(k, o.st);
  }));
  if (bad) { sendFail(); toast("못 넣었어요 · " + (bad.why || bad.text)) }
  if (got) hap("got", 1, "got");
}
function obMark(sid, how, mid) { if (sid && mid != null && (how === "queued" || how === "sent" || how === "app")) { const k = sid + "|" + mid; if (!OBST.has(k)) OBST.set(k, how === "queued" ? "queued" : "sent") } }
// 받은 (got) 말과 같은 내 말 차례 → ✓ (뒤에서부터, 말 하나에 차례 하나)
function obGotTurns(s, L) {
  const out = new Set(), cut = t => String(t || "").replace(/…$/, "").replace(/\s+/g, " ").trim().slice(0, 30);
  obList(s).filter(o => o.st === "got").forEach(o => {
    const g = cut(o.text); if (!g) return;
    for (let i = L.length - 1; i >= 0; i--) if (!out.has(i) && L[i].me && cut(L[i].me).startsWith(g.slice(0, Math.min(g.length, 30)))) { out.add(i); break }
  });
  return out;
}
function obOpen(s) { stack.push({ v: "lst", k: "outbox", sid: s.id, sel: 0 }); draw() }
async function obCancel(sid, mid, quiet) {
  try {
    const r = await fetch("/api/outbox/cancel", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ sid, mid }) });
    if (r.status === 404) { edge(); toast("PC 판이 낮아 취소를 못 해요"); return }
    const j = await r.json().catch(() => ({}));
    if (!j.ok) { edge(); toast(j.error || "못 뺐어요"); return }
    const s = find(sid); if (s && Array.isArray(s.outbox)) s.outbox = s.outbox.filter(o => o.mid !== mid);
    if (!quiet) { beep([392], 0.08, 0.12); hap("tick"); toast("취소함") }
    const c = cur(); c.key = null; if (c.v === "lst" && c.k === "outbox" && !obRows(c).length) stack.pop();
    draw(); setTimeout(poll, 300);
  } catch (e) { edge(); toast("PC 에 못 붙었어요") }
}
function obRows(c) {
  const s = find(c.sid), late = f => () => { if (Date.now() - (c.slid || 0) < 1000) { edge(); return } f() };   // 고른 말이 방금 들어가 줄이 바뀜 → 이번 누름은 버림
  const rows = obQueued(s).map(o => ({ key: "m" + o.mid, l: o.text, v: "대기", hold: late(() => obCancel(c.sid, o.mid)) }));
  obFailed(s).forEach(o => rows.push({ key: "m" + o.mid, l: o.text, v: "못 넣음", why: o.why || "", hold: late(() => obCancel(c.sid, o.mid)) }));
  OUTQ.list.forEach(x => rows.push({ key: "c" + x.cid, l: x.label, v: "못 보냄", hold: late(() => { outqDrop(x.cid); MUSE.unsent(x); toast("지움"); const c2 = cur(); c2.key = null; if (c2.v === "lst" && c2.k === "outbox" && !obRows(c2).length) stack.pop(); draw() }) }));
  if (rows.length) {                                                // 1.6.12 앞말이 들어가 줄이 밀려도 고른 말 그대로 (전엔 번호라 다른 말이 취소됨)
    const i = c.key && c.at === c.sel ? rows.findIndex(r => r.key === c.key) : -1;
    if (c.key && c.at === c.sel && i < 0) c.slid = Date.now();
    c.sel = i >= 0 ? i : Math.max(0, Math.min(rows.length - 1, c.sel || 0)); c.at = c.sel; c.key = rows[c.sel].key;
  }
  return rows;
}
// 12 끊겨도 안 잃음: tell · cut · 답에 cid. 연결이 안 되면 여기 쌓았다가 다시 붙으면 차례대로 (같은 cid → 뇌가 두 번 안 넣음)
const OUTQ = { list: (() => { try { const a = JSON.parse(localStorage.getItem("hermesOutq") || "[]"); return Array.isArray(a) ? a.filter(x => x && x.cid && x.path).slice(-50) : [] } catch (e) { return [] } })(), busy: false };
function outqSave() { try { localStorage.setItem("hermesOutq", JSON.stringify(OUTQ.list)) } catch (e) {} }
function outqAdd(x) { if (!OUTQ.list.some(y => y.cid === x.cid)) OUTQ.list.push(x); outqSave() }
function outqDrop(cid) { OUTQ.list = OUTQ.list.filter(x => x.cid !== cid); outqSave() }
const NET_DOWN = [502, 503, 504];
async function outqFlush() {
  if (OUTQ.busy || !OUTQ.list.length) return;
  OUTQ.busy = true;
  try {
    while (OUTQ.list.length) {
      const x = OUTQ.list[0];
      let res; try { res = await fetch(x.path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(x.body), signal: AbortSignal.timeout(10000) }) } catch (e) { break }
      if (NET_DOWN.includes(res.status) || res.status === 401) break;
      const j = await res.json().catch(() => ({}));
      outqDrop(x.cid);
      if (j.ok) { obMark(x.sid, j.how, j.mid); MUSE.sentOk(x); hap("tick"); toast("보냄 · " + x.label) } else { MUSE.unsent(x); if (x.body && x.body.text && !x.rid) hdBack({ sid: x.sid, text: x.body.text }, j.error || "못 보냈어요"); sendFail(); toast((j.error || "못 보냄") + " · " + x.label) }
    }
  } finally { OUTQ.busy = false; draw() }
}
// 6 안 받은 호출 다시 톡: 질문 · 허락이 열린 지 10 분 넘으면 한 번 더 (물음 하나에 한 번)
const REMIND = new Map(), REMIND_MS = 10 * 60 * 1000;   // "sid|req id" → {t: 처음 본 때, done}
function remindTick() {
  const now = Date.now(), open = new Set();
  queue().forEach(s => {
    const k = s.id + "|" + (s.req ? s.req.id : s.note); open.add(k);
    const x = REMIND.get(k);
    if (!x) { REMIND.set(k, { t: now, done: false }); return }
    if (!x.done && now - x.t >= REMIND_MS) { x.done = true; if (S.alerts !== "off" && !quiet(s.id, s.title, "다시 · 답 기다림")) { chHap(s, "ask", "remind"); toast("답 기다림 · " + (s.title || "세션")) } }
  });
  [...REMIND.keys()].forEach(k => { if (!open.has(k)) REMIND.delete(k) });
}
// 7 주머니 확인: 꺼진 화면에서 화면 키 1 초 = 화면 안 켜고 진동 횟수 = 답 기다리는 수 (1.6.10, 그 전 = 짧게)
function pocket() { const n = queue().length; if (n) hap("pocket", n, "pocket"); else hap("pocket0", 1, "pocket") }
// 8 길게 눌러 확정: 보내는 줄에서 가운데 (또는 손가락) 를 누르고 있으면 막대가 차고 다 차면 보냄. 일찍 떼면 안 보냄
const HC = { on: null }, HC_MS = 700, HC_RED_MS = 1500;
function hcStart(touch) {
  if (!MUSE.here() && !HC.on) return xhStart(touch);                  // 1.6 넘기기 · 보낼 준비 화면
  if (sleeping || BOARD.shown || game || HC.on || !MUSE.here()) return false;
  const t = MUSE.target(); if (!t) return false;
  const ms = t.red ? HC_RED_MS : HC_MS; lastInput = Date.now();          // 막대가 차는 동안 충전 상태판이 위를 안 덮게
  HC.on = { sid: t.s.id, rid: t.s.req.id, i: t.i, act: t.it.act, t0: Date.now(), ms, red: t.red, tm: setTimeout(hcDone, ms) };
  if (touch) { const up = () => { removeEventListener("pointerup", up, true); removeEventListener("pointercancel", up, true); hcEnd() }; addEventListener("pointerup", up, true); addEventListener("pointercancel", up, true) }
  toastT = null; toastK = 0; hap("tick"); draw(); return true;
}
function hcEnd() {
  const h = HC.on; if (!h) return xhEnd();
  clearTimeout(h.tm); HC.on = null; edge(); toast(h.red ? "1.5초 눌러야 보냄" : "길게 눌러야 보냄"); draw(); return true;
}
function hcDone() {
  const h = HC.on; HC.on = null; if (!h) return;
  const s = find(h.sid), O = s && s.req && s.req.id === h.rid ? MUSE.opts(s) : null, it = O && O.list[h.i];
  if (!it || it.act !== h.act) { edge(); toast("물음이 바뀌었어요"); draw(); return }
  hap("confirm", 1, "hold"); MUSE.pick(s, it, true);
}
function alertFor(s) {
  const last = alerted.get(s.id);
  if (last && last.state === s.state && Date.now() - last.t < 10 * 60 * 1000) return;
  const busy = Date.now() - lastRoll;
  if (busy < 1500) { clearTimeout(alertFor.t); alertFor.t = setTimeout(() => alertFor(s), 1600 - busy); return }
  alerted.set(s.id, { state: s.state, t: Date.now() });
  if (quiet(s.id, s.title, s.state === "done" ? "끝남" : s.state === "stalled" ? "멈춤" : "물음")) { draw(); return }
  if (s.state === "done") { beep([523], 0.09, 0.16); chHap(s, "done", "alert") }
  else { beep(s.state === "stalled" ? [330, 262, 330] : [660, 880, 660], 0.2, 0.22); if (s.state === "stalled") hap("triple", 1, "alert"); else chHap(s, "ask", "alert") }
  wakeScreen(); draw();
}
// 화면 끄기. 막대가 차던 중이면 안 보냄
function sleepNow() {
  if (HC.on || XH.on) hcEnd();
  sleeping = true; autoOff = 0; offN++; sleepAt = Date.now(); draw(); clearTimeout(sleepNow.t); sleepNow.t = setTimeout(draw, LOCK_DIM_MS + 50);
}
// 1.6.10 꺼진 화면 = 화면 키만. 키마다 누를 때 keyAt() 을 적어 두고 길게 · 반복 · 뗌은 keyLive() 일 때만 씀 → 꺼진 채 누른 키 (−1) · 누른 채 꺼진 키는 끝까지 버림
function undim() { document.body.classList.remove("dim") }              // 어두울 때 누른 키 = 그대로 먹고 밝아짐
function keyAt() { if (!sleeping) { autoOff = 0; lastInput = Date.now(); undim() } return sleeping ? -1 : offN }   // 켜진 화면의 키 = 손을 댐 (1.6.20)
function keyLive(at) { return !sleeping && at === offN }
// 1.6.12 누른 순간의 자리 (깊이 · 화면 · 세션). 누르고 있는 사이 다른 화면 · 세션으로 바뀌면 가운데 누름은 버림 (옆 세션 멈추기 막음)
function keySpot() { const c = cur(), T = tabNow(); return [stack.length, c.v, c.k || "", c.id || c.sid || "", c.v === "home" ? (T.sid || T.k) : ""].join("|") }
let touchAt = Date.now();                                              // 손을 댄 때 (알림은 안 침)
function input() { lastInput = touchAt = Date.now(); autoOff = 0; document.body.classList.remove("dim"); if (BOARD.shown) { BOARD.manual = false; BOARD.shown = false; sleeping = false; draw(); return true } if (sleeping) { sleeping = false; draw(); return true } return false }
function roll(d) { inRoll = true; try { roll0(d) } finally { inRoll = false } }
function roll0(d) {
  if (input()) return;
  lastRoll = Date.now();
  if (MUSE.here() && MUSE.roll(d)) return;
  const c = curS();
  if (c.v === "help") { const y = Math.max(0, Math.min(c.max || 0, (c.scroll || 0) + d * Math.round((c.viewH || 500) * 0.6))); if (y === (c.scroll || 0)) { edge(); return } c.scroll = y; tick(); draw(); return }   // 1.6.12 길어서 넘겨 봄 (전엔 끝이 안 보임)
  if (msgHere()) { msgRoll(d); return }
  if (c.v === "msg" || c.v === "hand" || c.v === "dsend") { xRoll(c, d); return }
  if (PANEL.includes(c.v)) { const n = panelOps(c).length, s2 = Math.max(0, Math.min(n - 1, (c.sel || 0) + d)); if (!n || s2 === (c.sel || 0)) { edge(); return } c.sel = s2; c.armed = false; tick(); draw(); return }
  if (c.v === "pdf") { pdfMove(c, 0, d); return }
  if (c.v === "pt") { ptKey(c, d > 0 ? "next" : "prev"); return }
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
  if (c.v === "gal") { galMove(c, d, true); return }
  if (c.v === "gsend" || c.v === "gmulti") {
    const n = c.v === "gsend" ? sessItems(c).length : multiItems(c).length, s2 = Math.max(0, Math.min(n - 1, (c.sel || 0) + d));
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
    const n = (lstSpec(c).rows || []).length, s2 = Math.max(0, Math.min(n - 1, (c.sel || 0) + d)); if (s2 === c.sel) { edge(); return } c.sel = s2; c.armed = false; c.del = null; tick(); draw();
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
function side(d) {
  if (input()) return;
  const c = cur();
  if (c.v === "voice" || c.v === "meet" || (curS().v === "settings" && curS().edit)) { edge(); return }
  recLeave();
  const h = stack[0], n = TABS.length, from = h.tab || 0, G = TABS.map((t, i) => i).filter(i => (TABS[i].k === "muse") === (TABS[from].k === "muse")), to = G[(G.indexOf(from) + d + G.length) % G.length];
  h.keys = h.keys || {}; h.keys[from] = TABS[from].k === "rec" ? null : h.key;
  h.tab = to; h.key = h.keys[to] != null ? h.keys[to] : null; h.sel = 0;
  if (TABS[to].k === "game") loadGames();
  beep([2600], 0.010, 0.05); hap((d > 0 && to === 0) || (d < 0 && to === n - 1) ? "double" : "tick");
  stack = [h]; draw();
}
const l1 = { down: false };
function l1Down() {
  if (game) { $("kL1").dataset.down = "1"; leds(); gameSpeed(); return }
  if (l1.down || sleeping) return; lastInput = Date.now(); undim();
  if (cur().v === "photo" && devLink() === "off") { input(); $("kL1").dataset.down = "1"; edge(); toast("지금은 사진 메모를 못 붙여요"); return }   // 01/02 끊긴 때
  l1.down = true; l1.t = Date.now(); $("kL1").dataset.down = "1"; leds();
  l1.held = heldVoice(cur()); if (!l1.held) hap("tick"); if (MUSE.talk(true)) return;
  recStart();
}
function l1Up() {
  if (game || (!l1.down && $("kL1").dataset.down)) { delete $("kL1").dataset.down; leds(); return }
  if (!l1.down) return; l1.down = false; delete $("kL1").dataset.down; leds();
  if (recTry) { voiceHeld = false; recUntry(); return }                  // 1.6.20 스친 L1 = 들고 있던 녹음 · 글 그대로
  hap("double"); if (MUSE.talk(false)) return;
  voiceHeld = false; if (rec) recStop(); else { const c = cur(); if (c.v === "voice" && c.phase === "rec") { stack.pop(); draw() } }
  if (Date.now() - (l1.t || 0) < TALK_MS) hdTalk();
}
function click() {
  if (input()) return;
  if (MUSE.here() && MUSE.click()) return;
  const c = curS();
  if (c.v === "help") { stack.pop(); draw(); return }
  if (c.v === "pdf") { pdfZoom(c); return }
  if (c.v === "pt") { ptKey(c, "next"); return }
  if (msgHere()) { msgClick(); return }
  if (c.v === "msg" || c.v === "hand" || c.v === "dsend") { xClick(c); return }
  if (PANEL.includes(c.v)) { panelAct(c); return }
  if (c.v === "home" || c.v === "done" || c.v === "found" || c.v === "inbox") {
    const items = listItems(c); anchor(c, items);
    const it = items[c.sel]; if (!it) return;
    if (it.draft) { stack.push({ v: "draft", id: it.draft, sel: 0 }); tick(); draw(); return }
    if (it.kaRead) { stack.push({ v: "rooms", sel: 0 }); tick(); draw(); return }
    if (it.connItem) { edge(); toast("PC 에 다시 붙는 중"); return }
    if (it.usageItem) { stack.push({ v: "usage" }); tick(); draw(); return }
    if (it.allSeen) { queueSend({ allSeen: it.kind, msg: "모두 확인 · " + it.n + "개" }); return }
    if (it.pastItem) { stack.push({ v: "inbox", kind: it.kind, sel: 0 }); tick(); draw(); return }
    if (it.ptItem) { ptOpen(); return }
    if (it.handItem) { const ids = recPicked(); handOpen("recs", ids, "녹음 " + ids.length + " 개"); return }
    if (it.inItem) { msgLink("rec"); return }                    // 1.6.5 다른 앱으로 녹음한 파일 → 제어 앱의 그 시트
    if (it.boardItem) { BOARD.manual = true; tick(); draw(); return }
    if (it.camItem) { camOpen(); return }
    if (it.galItem) { galView(); return }
    if (it.musItem) { musOpen(); return }
    if (it.game) { if (it.game.startsWith("rom:")) { stack.push({ v: "saves", rom: it.game.slice(4), sel: 0 }); loadGames(); tick(); draw() } else gameStart(it.game); return }
    if (it.settings) stack.push({ v: "settings", sel: 0 }); else if (it.newSess) { hdTalk(); return } else if (it.inboxGroup) stack.push({ v: "inbox", sel: 0 }); else if (it.group) stack.push({ v: "done", sel: 0 }); else if (it.rec) openRec(it.card.id); else if (it.meetItem) { if (meet) stack.push({ v: "meet" }); else if (MEETS.cut) stack.push({ v: "lst", k: "meetcut", sel: 0 }); else { meetStart(); return } } else { hvGo(it.id); tick(); return } tick(); draw();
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
    const it = sessItems(c)[c.sel || 0]; if (it && it.act === "more") { c.its = null; c.all = true; tick(); draw(); return } if (!it || c.sending) return; if (sessAsks(it.sid)) { edge(); toast(ANSWER1); return } if (c.qr) qrSendSess(c, it); else { edge(); toast("길게 눌러야 해요") }   // 1.6.20 한 장도 길게 (xhRow)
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
    const r = (lstSpec(c).rows || [])[c.sel || 0]; if (r && r.act) r.act(); else if (c.k === "calls") edge();
  } else if (c.v === "settings") {
    settingAct(c);
  } else if (c.v === "read") {
    const s = find(c.id);
    if (c.zone === "opts" && s) { const it = readItems(s, c)[c.opt]; if (!it) return;
      if (it.act === "file") { stack.push({ v: "file", sid: s.id, fi: it.fi, sel: 0 }); tick(); draw(); return }
      if (it.act === "notify") { bellSet(s); return }
      if (it.act === "phr") { phrOpen(s); return }
      if (s.req) pickAct(s, c, it); else stallAct(s, it); return }
    if ((c.scroll || 0) >= (c.max || 0)) { edge(); return }
    c.scroll = Math.min(c.max, (c.scroll || 0) + Math.round((c.viewH || 500) * 0.8)); c.mode = s && s.state === "working" && c.scroll >= c.max - 2 ? "follow" : "free"; tick(); draw();
  } else if (c.v === "meet") {
    edge(); if (meet) toast("끝내려면 1.5초 누르세요"); else { stack.pop(); draw() } return;
  } else if (c.v === "rec") {
    const card = findRec(c.id), its = card ? recItems(card) : [];
    if (c.zone === "opts" && its[c.opt]) { recAct(card, its[c.opt]); return }
    if ((c.scroll || 0) >= (c.max || 0)) { edge(); return }
    c.scroll = Math.min(c.max, (c.scroll || 0) + Math.round((c.viewH || 500) * 0.8)); tick(); draw();
  } else if (c.v === "voice" && c.phase === "keep") { voiceSend(c); return;
  } else if (c.v === "voice" && c.phase === "said") { saidAgain(c) }
}
function hold() {
  if (!sleeping && !BOARD.shown && MUSE.here() && MUSE.hold()) return;   // 켜진 상태판 = 닫기만
  if (input()) return;
  const c = cur();
  if (msgHere()) { msgHold(); return }
  if (c.v === "meet") { click(); return }                              // 1.6.20 끝내기 = 1.5 초 막대뿐 (xhRow)
  if (c.v === "msg") { const m = msgFind(c.k, c.id); if (m) { msgPick(m); return } edge(); return }
  if (c.v === "home" && tabNow().k === "rec") {                        // 1.6 녹음 카드 길게 = 같이 넘기기에 넣기 · 빼기
    const its = homeItems(); anchor(c, its); const it = its[c.sel];
    if (it && it.meetItem) { click(); return }                         // 1.6.20 빨간 단추 길게 = 짧게와 같음 (그 전 = 설정 칸)
    if (it && it.rec && it.card.status === "ready") { recPick(it.card.id); return }
    if (it && it.handItem) { RPICK.clear(); tick(); toast("고른 것 풀었어요"); draw(); return }
  }
  if (c.v === "home") {
    const its = homeItems(); anchor(c, its); const it = its[c.sel];
    if (tabNow().k === "claude" && it && it.state && it.title != null) { togglePin(it); return }
    const to = TABS.findIndex(t => t.k === "set"), from = stack[0].tab || 0; if (to !== from) side(to - from); beep([523, 659], 0.06, 0.12)
  }
  else if (c.v === "gal") {
    const ph = GAL.list[c.sel || 0]; if (!ph) { edge(); return }
    if (!c.multi) { c.multi = new Set([ph.id]); tick(); toast("여러 장 고르기 · 가운데 = 넣고 빼기"); draw(); return }
    const ids = GAL.list.filter(p => c.multi.has(p.id)).map(p => p.id); if (!ids.length) { edge(); toast("고른 사진 없음"); return }
    handOpen("gal", ids, "사진 " + ids.length + " 장");
  }
  else if (c.v === "read") {
    const s = find(c.id);
    if (s && s.state === "working" && !s.stopping) stopSession(s);
    else if (s && (c.optPos || []).length) { c.zone = "opts"; c.opt = Math.max(0, readItems(s, c).findIndex(it => !it.file)); tick(); draw() }
    else { c.mode = "anchor"; c.zone = "top"; c.opt = -1; tick(); draw() }
  }
  else if (c.v === "rec") { if ((c.optPos || []).length) { c.zone = "opts"; c.opt = 0 } else { c.scroll = 0; c.zone = "top" } tick(); draw() }
  else if (c.v === "gsend") { const it = sessItems(c)[c.sel || 0]; edge(); if (it && it.sid && sessAsks(it.sid)) toast(ANSWER1) }
  else if (c.v === "music") musLong(c);
  else if (c.v === "lst") { const r = (lstSpec(c).rows || [])[c.sel || 0]; if (r && r.hold) r.hold(); else edge() }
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
  if (hits.length === 1) { hvGo(hits[0].id); tick(); return }
  stack.push({ v: "found", ids: hits.map(s => s.id), q: text.slice(0, 14), sel: 0 }); tick(); draw();
}
function esc() {
  if (input()) return;
  if (pendingSend) { cancelSend(); return }
  const c = curS();
  if (c.v === "help") { stack.pop(); draw(); return }
  if (c.v === "pdf") { stack.pop(); docFree(); beep([392], 0.06, 0.1); draw(); hdNotify(); return }
  if (c.v === "settings" && c.edit) { S[c.edit] = c.orig; c.edit = null; layout(); beep([392], 0.06, 0.1); draw(); return }
  if (c.v === "voice") { voiceCancel = true; stack.pop(); draw(); return }
  if (isCut(c)) { stack.pop(); saidOpen(c.sid, c.text); return }         // 1.6.20 말없이 버리지 않음
  if (c.v === "gal" && c.multi) { c.multi = null; beep([392], 0.06, 0.1); draw(); return }
  if (c.v === "hand" && c.step === "go" && !c.busy) { c.step = "sess"; c.sel = Math.max(0, handSess().findIndex(x => x.id === c.sid)); beep([392], 0.06, 0.1); draw(); return }
  if (c.v === "hand" && c.busy) { edge(); return }
  if (c.v === "photo" && c.menu) { c.menu = false; c.armed = false; draw(); return }
  if (c.v === "music" && c.armed) { c.armed = false; beep([392], 0.06, 0.1); draw(); return }
  if (c.v === "cam" && c.qr && c.qr.kind === "pair") { c.qr = null; draw(); qrLoop(c); return }
  if (c.v === "cam" && c.qr) { c.qrLast = c.qr.text; c.qr = null; draw(); qrLoop(c); return }
  if (c.v === "rec") recLeave();
  if (stack.length > 1) { stack.pop(); draw(); return }
  sleepNow();
}
(function padInput() {
  const p = $("pad"), LOCAL = { R: "U", D: "R", L: "D", U: "L" };
  let dir = null, t1 = null, t2 = null, rep = null, held = false, hc = false, at = -1, spot = "";
  p.addEventListener("contextmenu", e => e.preventDefault());
  const clear = () => { clearTimeout(t1); clearTimeout(t2); clearTimeout(rep); t1 = t2 = rep = null };
  p.addEventListener("pointerdown", e => {
    e.preventDefault(); if (dir) return; try { p.setPointerCapture(e.pointerId) } catch (x) {}
    const r = p.getBoundingClientRect(), dx = e.clientX - (r.left + r.width / 2), dy = e.clientY - (r.top + r.height / 2);
    dir = Math.hypot(dx, dy) < Math.max(r.width / 2 * 0.4, 22) ? "C" : Math.abs(dx) > Math.abs(dy) ? (dx > 0 ? "R" : "L") : (dy > 0 ? "D" : "U");
    p.dataset.dir = dir === "C" || !(game || land) ? dir : LOCAL[dir]; held = false; at = keyAt(); spot = keySpot();
    if (sleeping && !game) return;                                  // 꺼진 화면 = 화면 키만
    beep([1600], 0.008, 0.04);
    if (game) { if (dir === "C") { game.exitAt = Date.now() + GAME_MENU_MS; t2 = setTimeout(() => { held = true; if (game) gameMenu() }, GAME_MENU_MS) } else gpad(dir, true); return }
    if (BOARD.shown) { at = -1; input(); return }                   // 켜진 상태판 = 이 누름은 닫기만
    if (dir === "C") { if (hcStart()) { hc = true; return } t1 = setTimeout(() => { if (!keyLive(at)) return; held = true; if (spot !== keySpot()) { edge(); return } hold() }, 600); return }   // 1.5 보내는 줄 = 길게 눌러 확정
    if (dir === "L" || dir === "R") { padSide(dir === "R" ? 1 : -1); return }
    const d = dir === "D" ? 1 : -1; roll(d);
    rep = setTimeout(function again() { if (!dir || !keyLive(at)) return; roll(d); rep = setTimeout(again, S.repeatMs || 130) }, 400);
  });
  const end = e => {
    if (!dir) return; const was = dir, cut = e && e.type === "pointercancel"; dir = null; delete p.dataset.dir; clear();
    if (game) { if (was === "C") { if (cut && game.exitAt && !held) game.flash = { t: "누름이 끊겼어요 (브라우저)", until: Date.now() + 2000 }; game.exitAt = 0; if (game.menu && !held && !cut) menuAct(game) } else gpad(was, false); return }
    if (hc) { hc = false; hcEnd(); return }
    if (was === "C" && !held && !cut && keyLive(at) && spot === keySpot()) click();
  };
  p.addEventListener("pointerup", end); p.addEventListener("pointercancel", end);
  p.addEventListener("wheel", e => { e.preventDefault(); if (game || sleeping || !e.deltaY || Math.abs(e.deltaX) > Math.abs(e.deltaY)) return; roll(e.deltaY > 0 ? 1 : -1) }, { passive: false });
})();
["l1a", "l1b"].forEach(id => {
  const h = $(id);
  h.addEventListener("pointerdown", e => { e.preventDefault(); try { h.setPointerCapture(e.pointerId) } catch (x) {} if (sleeping && !game) return; beep([1500], 0.012, 0.06); l1Down() });
  h.addEventListener("pointerup", l1Up); h.addEventListener("pointercancel", l1Up);
});
const GKEY = { ArrowUp: "U", ArrowDown: "D", ArrowLeft: "L", ArrowRight: "R", x: "A", X: "A", z: "B", Z: "B", Enter: "START", Shift: "SELECT" };
addEventListener("keydown", e => {
  if (game) { if ((e.key === "l" || e.key === "L") && !e.repeat) { gameSpeed(); return } const b = GKEY[e.key]; if (b) { e.preventDefault(); if (!e.repeat) gpad(b, true) } else if (e.key === "Escape" && !e.repeat) { if (!game.menu) gameMenu(); else if (!game.menu.busy) menuClose(game) } return }
  if (e.key === "l" || e.key === "L") { if (!e.repeat) l1Down(); return }
  if (e.repeat) return;
  if (e.key === "Escape") { scrKey.down(); return }
  if (sleeping) { if (e.key === "Tab") e.preventDefault(); return }   // 꺼진 화면 = 화면 키 (Esc) 만
  if (e.key === "ArrowDown") roll(1); else if (e.key === "ArrowUp") roll(-1); else if (e.key === "ArrowRight") padSide(1); else if (e.key === "ArrowLeft") padSide(-1); else if (e.key === "Enter") { if (!hcStart()) click() } else if (e.key === "Backspace") { e.preventDefault(); goBack() } else if (e.key === "Tab") { e.preventDefault(); hvLayer() } else if (e.key === "h") { if (!hcStart()) hold() }
});
addEventListener("keyup", e => { if (game) { const b = GKEY[e.key]; if (b) gpad(b, false); return } if (e.key === "l" || e.key === "L") l1Up(); if (e.key === "Enter" || e.key === "h") hcEnd(); if (e.key === "Escape") scrKey.up() });
function keyInput(id, down, up, hd, hu) {
  const k = $(id), gb = id === "kEsc" ? "A" : "B", gl = id === "kEsc" ? "START" : "SELECT"; let woke = false, g = false, gt = null, at = -1;
  k.addEventListener("contextmenu", e => e.preventDefault());
  k.addEventListener("pointerdown", e => { e.preventDefault(); try { k.setPointerCapture(e.pointerId) } catch (x) {} k.classList.add("down");
    if (game) { g = true; gpad(gb, true); clearTimeout(gt); gt = setTimeout(() => { const G = game; if (!G || ["U", "D", "L", "R"].some(d => G.keys[d])) return; gpad(gb, false); beep([1200, 1500], 0.03, 0.06); hap("tick"); gtap(gl) }, GAME_LONG_MS); return }
    g = false; at = keyAt(); if (sleeping && id !== "kEsc") return;   // 꺼진 화면 = 화면 키만
    beep([1800], 0.012, 0.06); woke = sleeping || BOARD.shown; if (woke && id !== "kEsc") { at = -1; input(); return }
    const h1 = typeof hd === "function" ? hd() : hd; if (!woke && h1) hap(h1); down && down() });
  const u = () => { if (!k.classList.contains("down")) return; k.classList.remove("down"); clearTimeout(gt); if (g) { g = false; gpad(gb, false); return } if (id !== "kEsc" && !keyLive(at)) return; if (!woke && hu) hap(hu); up && up() };
  k.addEventListener("pointerup", u); k.addEventListener("pointercancel", u);
}
["pad", "kEsc", "kVoice", "l1a", "l1b"].forEach(id => { const n = $(id); if (n) n.addEventListener("touchstart", e => e.preventDefault(), { passive: false }) });
// 1.6.12 아래 키 (펌웨어와 같음): 짧게 = 뒤로 (칸 첫 화면이면 끝 진동만) · 0.5 초 길게 (01/02, 그 전 0.4) = 어디서든 세션 칸 ↔ 앱 칸 (누른 채 바뀜)
// 하던 것 (3 초 세는 글 · 누르고 있는 보내는 줄) 이 있으면 누르자마자 취소만 하고 그 누름은 끝
const LAYER_MS = 500;
function keyBusy() { return !!(pendingSend || HC.on || XH.on) }
function keyDrop() { if (HC.on || XH.on) hcEnd(); if (pendingSend) { cancelSend(); draw() } }
function goBack() {
  if (input() || game) return;
  if (keyBusy()) { keyDrop(); return }
  const c = curS();
  if (stack.length > 1 || (c.v === "settings" && c.edit)) esc(); else edge();
}
(function escKey() {
  let t = null, done = false;
  keyInput("kVoice", () => {
    clearTimeout(t); done = keyBusy(); if (done) { keyDrop(); return }
    const at = keyAt(); t = setTimeout(() => { if (!keyLive(at)) return; done = true; hap("click"); hvLayer(); offN++ }, LAYER_MS);   // offN++ = 같이 누르고 있던 방향 · 가운데도 그 누름은 끝
  }, () => { clearTimeout(t); if (!done) goBack() }, "soft");
})();
const GAMES = [{ id: "stars", t: "별 받기 (조작 시험)", d: "가로로 돌려서 · 롬은 PC 의 games 폴더" }];
let game = null, land = false, jit = [0, 0], devScale = 1;
function devXf() { $("dev").style.transform = `translate(${jit[0]}px, ${jit[1]}px)` + (game || land ? ` rotate(90deg) scale(${devScale})` : "") }
const LAND_MS = 1000, SIDE_W = 248;
function twoCol(c) { return land && !game && c.v === "read" }
function toggleLand() {
  land = !land; hap("double"); beep(land ? [660, 880] : [880, 660], 0.05, 0.08); layout(); draw(); toast(land ? "가로 · 바로 길게 = 세로" : "세로");
}
function newRound() { return { px: 120, py: 132, items: [], shots: [], score: 0, lives: 3, over: false, paused: false, cool: 0, shield: 0, shCool: 0, spawn: 30, f: 0 } }
let romList = [], EMU = null, emuCv = null, emuBoot = null, emuRom = null;
const EMU_BTN = { U: "Up", D: "Down", L: "Left", R: "Right", A: "A", B: "B", RB: "R", START: "Start", SELECT: "Select" };
async function loadGames() {
  if (DEMO) return;
  try { const r = await fetch("/api/games", { cache: "no-store" }); if (r.ok) { romList = (await r.json()).games || []; if (!game) draw() } } catch (e) {}
}
function emuInit() {
  if (!emuBoot) emuBoot = (async () => {
    if (!window.crossOriginIsolated) throw new Error("이 브라우저는 게임을 못 돌려요 (크롬으로)");
    emuCv = document.createElement("canvas"); emuCv.id = "emuCv"; emuCv.width = 240; emuCv.height = 160;
    const mod = await import("/emu/mgba.js");
    const E = await mod.default({ canvas: emuCv });
    await E.FSInit();
    try { E.toggleInput(false) } catch (e) {}
    EMU = E; return E;
  })().catch(e => { emuBoot = null; throw e });
  return emuBoot;
}
function gfile(g, kind, slot) { return "/api/games/file?name=" + encodeURIComponent(g.rom) + "&slot=" + (slot || g.slot) + "&kind=" + kind }
async function emuStart(g) {
  try {
    const E = await emuInit(); if (game !== g) return;
    const fp = E.filePaths(), stem = g.rom.replace(/\.gba$/i, ""), romPath = fp.gamePath + "/" + g.rom, savPath = fp.savePath + "/" + stem + ".sav", autoPath = "/autosave/" + stem + "_auto.ss";
    if (emuRom !== g.rom || !E.FS.analyzePath(romPath).exists) {
      if (!bigSendOk("롬")) throw new Error("롬은 와이파이 잡히면 받아요");
      const rr = await fetch("/api/games/rom?name=" + encodeURIComponent(g.rom)); if (!rr.ok) throw new Error("롬을 못 받았어요");
      E.FS.writeFile(romPath, new Uint8Array(await rr.arrayBuffer())); emuRom = g.rom;
    }
    const info = g.info || {};
    const sr = info.sav ? await fetch(gfile(g, "sav"), { cache: "no-store" }) : null;
    if (sr && sr.ok) E.FS.writeFile(savPath, new Uint8Array(await sr.arrayBuffer())); else try { E.FS.unlink(savPath) } catch (e) {}
    const tr = info.state ? await fetch(gfile(g, "state"), { cache: "no-store" }) : null, state = tr && tr.ok ? new Uint8Array(await tr.arrayBuffer()) : null;
    if (state) E.FS.writeFile(autoPath, state); else try { E.FS.unlink(autoPath) } catch (e) {}
    if (game !== g) return;
    gameDraw($("scr"));
    try { E.setCoreSettings({ autoSaveStateEnable: false, restoreAutoSaveStateOnLoad: !!state }) } catch (e) {}
    if (!E.loadGame(romPath)) throw new Error("롬을 못 열었어요");
    if (state) g.flash = { t: "이어하기", until: Date.now() + 1800 };
    E.setVolume(S.sound === false ? 0 : 1);
    try { const d0 = E.getSave(); g.savSig = d0 ? savSig(d0) : "" } catch (e) {}
    g.status = ""; g.saveT = setInterval(() => emuSave(g), 15000);
  } catch (e) { if (game === g) g.status = "못 켰어요 · " + (e.message || e) + "\nA · B = 나가기" }
}
function emuUp(g, kind, d, slot) {
  if (DEMO || !d || !d.length) return Promise.resolve(true);
  const body = new Uint8Array(d), n = slot || g.slot;
  const signal = window.AbortSignal && AbortSignal.timeout ? AbortSignal.timeout(20000) : undefined;
  return fetch(gfile(g, kind, n), { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body, signal })
    .then(r => r.text().then(() => { if (r.ok) noteSlot(g, kind, n); return r.ok })).catch(() => false);
}
function noteSlot(g, kind, n) {
  const r = romList.find(x => x.name === g.rom); if (!r) return;
  r.slots = r.slots || []; let s = r.slots.find(x => x.n === n);
  if (!s) { s = { n, sav: false, state: false, at: 0 }; r.slots.push(s); r.slots.sort((a, b) => a.n - b.n) }
  s[kind] = true; s.at = Date.now() / 1000;
}
function savSig(d) { let h = 2166136261; for (let i = 0; i < d.length; i++) h = Math.imul(h ^ d[i], 16777619); return d.length + ":" + (h >>> 0) }
async function emuSave(g, force) {
  if (!EMU || !g.emu || g.status) return;
  let d = null; try { d = EMU.getSave() } catch (e) {}
  if (!d || !d.length) return;
  const sig = savSig(d); if (!force && sig === g.savSig) return;
  if (await emuUp(g, "sav", d)) g.savSig = sig;
}
function emuState(g, slot) {
  if (!EMU || !g.emu || g.status) return Promise.resolve(false);
  let st = null; try { if (EMU.forceAutoSaveState()) st = EMU.getAutoSaveState() } catch (e) {}
  if (!st || !st.data || !st.data.length) return Promise.resolve(false);
  const data = new Uint8Array(st.data), sv = (() => { try { return EMU.getSave() } catch (e) { return null } })();
  g.hasState = true;
  return Promise.all([emuUp(g, "state", data, slot), emuUp(g, "sav", sv && new Uint8Array(sv), slot)]).then(r => r.every(Boolean));
}
function emuAll(up) { if (EMU) Object.values(EMU_BTN).forEach(n => { try { up ? EMU.buttonUnpress(n) : 0 } catch (e) {} }) }
function saveItems(c) {
  const r = romList.find(x => x.name === c.rom), sl = (r && r.slots) || [];
  return sl.map(x => ({ slot: x.n, x })).concat([{ slot: sl.reduce((m, x) => Math.max(m, x.n), 0) + 1, fresh: true }]);
}
function whenText(t) { const d = new Date(t * 1000); return (d.getMonth() + 1) + "/" + d.getDate() + " " + String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0") }
function gameStart(id, slot, info) {
  if (game) return;
  const emu = id.startsWith("rom:");
  game = Object.assign({ id, el: null, keys: {}, menu: null, hintUntil: Date.now() + 4000, last: 0, acc: 0, emu, rom: emu ? id.slice(4) : null, slot: slot || 1, info: info || null, status: emu ? "불러오는 중…" : "" }, newRound());
  stack.push({ v: "game" }); tick(); hap("double"); layout(); draw(); requestAnimationFrame(gameLoop);
  if (emu) emuStart(game);
}
function gameStop(saved) {
  const g = game; if (!g) return;
  if (g.emu) {
    clearInterval(g.saveT); emuAll(true);
    const done = saved ? null : emuSave(g, true);
    try { EMU && EMU.setFastForwardMultiplier(1) } catch (e) {}
    try { EMU && !g.status && EMU.quitGame() } catch (e) {}
    Promise.resolve(done).finally(() => setTimeout(loadGames, 300));
  }
  game = null; if (emuCv) emuCv.style.visibility = "";
  if (cur().v === "game") stack.pop();
  delete $("pad").dataset.dir; delete $("kL1").dataset.down; ["kEsc", "kVoice"].forEach(id => $(id).classList.remove("down"));
  beep([523, 392], 0.06, 0.12); layout(); draw();
}
const GAME_LONG_MS = 1500, GAME_MENU_MS = 3000;
const GMENU = ["나가기", "저장", "불러오기"];
function gameMenu() {
  const g = game; if (!g || g.menu) return;
  g.menu = { sel: 0 }; g.keys = {}; menuShow(g); beep([660, 523], 0.05, 0.08); hap("double");
  if (g.emu && EMU && !g.status) { emuAll(true); try { EMU.pauseGame() } catch (e) {} }
}
function menuClose(g, msg) { g.menu = null; g.keys = {}; menuShow(g); if (msg) g.flash = { t: msg, until: Date.now() + 1500 }; if (g.emu && EMU && !g.status) try { EMU.resumeGame() } catch (e) {} }
function menuShow(g) {
  if (g.ui) {
    const m = g.menu, L = m && m.list;
    g.ui.menu.style.display = m ? "flex" : "none";
    g.ui.ops.forEach((o, i) => { o.style.display = L ? "none" : ""; o.classList.toggle("sel", !!m && !L && i === m.sel) });
    g.ui.list.style.display = L ? "" : "none";
    if (L) {
      g.ui.list.textContent = "";
      const W = 4, a = Math.max(0, Math.min(L.sel - 1, L.items.length - W));
      L.items.slice(a, a + W).forEach((it, k) => {
        const i = a + k, row = el("div", "row" + (i === L.sel ? " sel" : "") + (L.confirm === it.slot && !it.fresh ? " warn" : ""));
        if (L.kind === "load" && L.confirm === it.slot) { row.appendChild(el("b", "", "지금 판은 사라져요 · 한 번 더")); g.ui.list.appendChild(row); return }   // 1.6.20 그 줄에서 물음
        row.appendChild(el("b", "", it.fresh ? "＋ 새 세이브" : "세이브 " + it.slot));
        row.appendChild(el("span", "", it.fresh ? "" : [it.x ? whenText(it.x.at) : "", L.kind === "load" && it.x && !it.x.state ? "게임 저장만" : "", it.slot === g.slot ? "지금" : ""].filter(Boolean).join(" · ")));
        g.ui.list.appendChild(row);
      });
      if (L.items.length > W) g.ui.list.appendChild(el("div", "more", (L.sel + 1) + " / " + L.items.length));
    }
    if (m) g.ui.hd.textContent = menuHd(g);
  }
  if (g.emu && emuCv) emuCv.style.visibility = g.menu ? "hidden" : "";
}
function menuHd(g) {
  const m = g.menu, L = m.list;
  if (m.busy) return typeof m.busy === "string" ? m.busy : "저장하는 중…";
  if (L && L.confirm && L.kind === "save") return "세이브 " + L.confirm + " 에 덮어써요\nA 한 번 더 = 덮어쓰기 · B = 뒤로";
  if (L) return L.kind === "save" ? "저장할 칸 · A = 저장 · B = 뒤로" : "불러올 칸 · A = 불러오기 · B = 뒤로";
  return m.note || "A · 가운데 = 고르기 · B = 닫기";
}
function slotItems(g, kind) {
  const r = romList.find(x => x.name === g.rom), sl = ((r && r.slots) || []).filter(x => x.sav || x.state);
  const its = sl.map(x => ({ slot: x.n, x }));
  if (kind === "save") {
    if (!its.some(x => x.slot === g.slot)) { its.push({ slot: g.slot, x: null }); its.sort((a, b) => a.slot - b.slot) }
    its.push({ slot: its.reduce((mx, x) => Math.max(mx, x.slot), 0) + 1, fresh: true });
  }
  return its;
}
async function listAct(g, m) {
  const L = m.list, it = L.items[L.sel]; if (!it) return;
  if (L.kind === "save") {
    if (!it.fresh && it.slot !== g.slot && L.confirm !== it.slot) { L.confirm = it.slot; menuShow(g); beep([880, 660], 0.05, 0.08); return }
    m.busy = "저장하는 중…"; menuShow(g);
    const ok = await emuState(g, it.slot); m.busy = false;
    if (game !== g) return;
    if (ok) g.slot = it.slot; else hap("double", 1, "fail");
    menuClose(g, ok ? "세이브 " + it.slot + " 에 저장했어요" : "저장 못 했어요 (PC 연결)");
    return;
  }
  if (L.confirm !== it.slot) { L.confirm = it.slot; menuShow(g); hap("triple"); return }   // 1.6.20 불러오기 = 두 번 (지금 칸도: 마지막 저장 뒤 한 것이 사라짐)
  m.busy = "불러오는 중…"; menuShow(g);
  clearInterval(g.saveT); emuAll(true);
  await emuSave(g, true);
  if (game !== g) return;
  try { EMU.quitGame() } catch (e) {}
  g.slot = it.slot; g.info = it.x; g.status = "불러오는 중…"; g.menu = null; g.keys = {}; menuShow(g);
  await emuStart(g);
  if (game === g && !g.status) g.flash = { t: "세이브 " + it.slot + " 불러왔어요", until: Date.now() + 1800 };
}
async function menuAct(g) {
  if (!g.menu || g.menu.busy) return;
  if (g.menu.list) return listAct(g, g.menu);
  const what = GMENU[g.menu.sel], m = g.menu;
  if (what === "나가기") {
    if (g.emu && !g.status && !m.failed) {
      m.busy = true; menuShow(g); const ok = await emuState(g); m.busy = false; menuShow(g);
      if (game !== g) return;
      if (!ok) { m.failed = true; m.note = "못 올렸어요 (PC 연결)\n한 번 더 = 저장 없이 나감"; menuShow(g); beep([330, 262], 0.08, 0.1); hap("double", 1, "fail"); return }
    }
    gameStop(true); return;
  }
  if (!g.emu || g.status) { menuClose(g, "이 게임은 저장 없음"); return }
  const kind = what === "저장" ? "save" : "load", items = slotItems(g, kind);
  if (!items.length) { m.note = "저장한 게 없어요"; menuShow(g); return }
  m.note = null; m.list = { kind, items, sel: Math.max(0, items.findIndex(x => x.slot === g.slot)), confirm: null }; menuShow(g);
}
function gtap(b) { const g = game; if (g) g.lastTap = b; gpad(b, true); setTimeout(() => gpad(b, false), 100) }
function gpad(b, down) {
  const g = game; if (!g) return;
  lastInput = Date.now(); autoOff = 0; document.body.classList.remove("dim"); sleeping = false;
  g.keys[b] = down;
  const emuOn = g.emu && EMU && !g.status, name = EMU_BTN[b];
  if (!down) { if (emuOn && name && !g.menu) try { EMU.buttonUnpress(name) } catch (e) {} return }
  if (g.menu) {
    if (g.menu.busy) return;
    const L = g.menu.list;
    if (b === "U" || b === "D") {
      const d = b === "D" ? 1 : -1;
      if (L) { L.sel = Math.max(0, Math.min(L.items.length - 1, L.sel + d)); L.confirm = null } else g.menu.sel = Math.max(0, Math.min(GMENU.length - 1, g.menu.sel + d));
      menuShow(g); beep([2600], 0.01, 0.05);
    }
    else if (b === "A") menuAct(g);
    else if (b === "B") { if (L) { g.menu.list = null; menuShow(g) } else menuClose(g) }
    return;
  }
  if (g.emu) {
    if (emuOn && name) try { EMU.buttonPress(name) } catch (e) {}
    else if (g.status && (b === "B" || (b === "A" && g.status.startsWith("못 켰어요")))) gameStop();   // 01/02 켜는 중 뒤로 키 = 그만두기
    return;
  }
  if (b === "A" && !g.paused && !g.over && g.cool <= 0) { g.shots.push({ x: g.px, y: g.py - 7 }); g.cool = 10; g.fired = (g.fired || 0) + 1; beep([1320], 0.02, 0.03) }
  if (b === "START") { if (g.over) Object.assign(g, newRound()); else g.paused = !g.paused }
}
function gameStep(g) {
  if (g.paused || g.over || g.menu) return;
  g.f++; const k = g.keys, sp = k.B ? 2.6 : 1.4;
  if (k.L) g.px -= sp; if (k.R) g.px += sp; if (k.U) g.py -= sp; if (k.D) g.py += sp;
  g.px = Math.max(7, Math.min(233, g.px)); g.py = Math.max(56, Math.min(152, g.py));
  if (k.RB && g.shCool <= 0) { g.shield = 120; g.shCool = 300; beep([440, 660], 0.05, 0.06) }
  g.cool--; g.shCool--; if (g.shield > 0) g.shield--;
  if (--g.spawn <= 0) { g.items.push({ x: 8 + Math.random() * 224, y: -6, v: 0.6 + Math.random() * 0.6 + Math.min(1.2, g.f / 3600), rock: Math.random() < 0.45 }); g.spawn = Math.max(14, 40 - g.f / 120) }
  g.shots.forEach(s => { s.y -= 4 }); g.items.forEach(it => { it.y += it.v });
  for (const it of g.items) {
    const hit = it.rock && g.shots.find(s => !s.dead && Math.abs(s.x - it.x) < 6 && Math.abs(s.y - it.y) < 7);
    if (hit) { hit.dead = it.dead = true; g.score++; continue }
    if (Math.abs(it.x - g.px) < 8 && Math.abs(it.y - g.py) < 8) {
      it.dead = true;
      if (!it.rock) { g.score++; beep([1760], 0.03, 0.04) }
      else if (g.shield <= 0) { g.lives--; beep([220], 0.12, 0.08); hap("soft"); if (g.lives <= 0) { g.over = true; beep([392, 330, 262], 0.12, 0.1) } }
    }
  }
  g.items = g.items.filter(it => !it.dead && it.y < 170); g.shots = g.shots.filter(s => !s.dead && s.y > -6);
}
function gameRender(g) {
  const x = g.cv.getContext("2d"), X = g.px | 0, Y = g.py | 0;
  x.fillStyle = "#0b1020"; x.fillRect(0, 0, 240, 160);
  x.fillStyle = "#2a3555"; for (let i = 0; i < 34; i++) x.fillRect((i * 53) % 240, ((i * 37 + g.f * (1 + i % 3) / 3) % 160) | 0, 1, 1);
  g.items.forEach(it => { const a = it.x | 0, b = it.y | 0;
    if (it.rock) { x.fillStyle = "#8a8a92"; x.fillRect(a - 4, b - 4, 8, 8); x.fillStyle = "#5c5c63"; x.fillRect(a - 2, b, 3, 2); x.fillRect(a + 1, b - 3, 2, 2) }
    else { x.fillStyle = "#ffd84a"; x.fillRect(a - 1, b - 4, 2, 8); x.fillRect(a - 4, b - 1, 8, 2); x.fillRect(a - 2, b - 2, 4, 4) } });
  x.fillStyle = "#9be15d"; g.shots.forEach(s => x.fillRect((s.x - 1) | 0, (s.y - 3) | 0, 2, 5));
  if (g.shield > 0 && (g.shield > 30 || g.f % 8 < 4)) { x.strokeStyle = "#5ac8fa"; x.lineWidth = 1; x.strokeRect(X - 8.5, Y - 8.5, 17, 17) }
  x.fillStyle = "#f2f2f4"; x.fillRect(X - 1, Y - 6, 2, 3); x.fillRect(X - 3, Y - 3, 6, 6); x.fillRect(X - 6, Y + 1, 12, 3);
  x.fillStyle = "#e8590c"; x.fillRect(X - 1, Y + 4, 2, 2);
}
function gameDraw(scr) {
  const g = game;
  if (!g.el) {
    const gm = el("div", "gm"), cv = document.createElement("canvas"); cv.width = 240; cv.height = 160; gm.appendChild(cv);
    const s = el("div", "gs"), m = el("div", "gmsg"), h = el("div", "ghint"), l = el("div", "gb l"), r = el("div", "gb r"), x = el("div", "gx"), k = {};
    ["", "U", "", "L", "", "R", "", "D", ""].forEach(b => { const i = el("i", b ? "d" : ""); if (b) k[b] = i; x.appendChild(i) }); l.appendChild(x);
    [["SELECT", "SE"], ["START", "ST"]].forEach(([b, t]) => { k[b] = el("div", "gk", t); l.appendChild(k[b]) });
    [["RB", "▶▶"], ["A", "A"], ["B", "B"]].forEach(([b, t]) => { k[b] = el("div", "gk", t); r.appendChild(k[b]) });
    const menu = el("div", "gmenu"), ops = GMENU.map((t, i) => el("div", "op" + (i ? " sub" : ""), t)); ops.forEach(o => menu.appendChild(o));
    const list = el("div", "glist"), hd = el("div", "hd"); list.style.display = "none"; menu.appendChild(list); menu.appendChild(hd);
    [l, r, s, m, h, menu].forEach(e => gm.appendChild(e));
    g.el = gm; g.cv = cv; g.ui = { s, m, h, k, menu, ops, list, hd };
    if (g.emu) { cv.style.display = "none"; s.style.display = "none" }
  }
  if (g.emu && emuCv && emuCv.parentNode !== g.el) g.el.insertBefore(emuCv, g.el.firstChild);
  if (g.el.parentNode !== scr) { scr.textContent = ""; scr.appendChild(g.el) }
}
function gameHud(g) {
  const set = (e, t) => { if (e.textContent !== t) e.textContent = t };
  const left = g.exitAt && !g.menu ? g.exitAt - Date.now() : 0, counting = left > 0 && left < GAME_MENU_MS - 600;
  const flash = g.flash && Date.now() < g.flash.until ? g.flash.t : "";
  const keysHint = "A 1.5 초 = 스타트 · B 1.5 초 = 셀렉트 · L1 = 빨리 감기 · 가운데 3 초 = 메뉴";
  const big = counting ? "메뉴 " + Math.ceil(left / 1000) + "\n계속 누르고 있기" : flash;
  if (g.emu) {
    set(g.ui.m, g.menu ? "" : big || g.status || "");
    set(g.ui.h, !g.status && !big && !g.menu && Date.now() < g.hintUntil + 2000 ? keysHint : "");
  } else {
    set(g.ui.s, "★ " + g.score + "   " + "♥".repeat(Math.max(0, g.lives)));
    set(g.ui.m, g.menu ? "" : big || (g.over ? "끝 · ★ " + g.score + "\nA 1.5 초 (스타트) = 다시" : g.paused ? "멈춤\nA 1.5 초 (스타트) = 계속" : ""));
    set(g.ui.h, !big && !g.menu && Date.now() < g.hintUntil ? "십자 = 움직이기 · A 쏘기 · B 빠르게 · " + keysHint : "");
  }
  g.ui.menu.style.display = g.menu ? "flex" : "none";
  if (g.menu) { if (!g.menu.list) g.ui.ops.forEach((o, i) => o.classList.toggle("sel", i === g.menu.sel)); set(g.ui.hd, menuHd(g)) }
  for (const b in g.ui.k) g.ui.k[b].classList.toggle("on", !!g.keys[b]);
  if (g.ui.k.RB) { const sp = g.speed || 1; g.ui.k.RB.classList.toggle("on", sp > 1); set(g.ui.k.RB, sp > 1 ? "×" + sp : "▶▶") }
}
function gameLoop(t) {
  const g = game; if (!g) return;
  requestAnimationFrame(gameLoop);
  try {
    g.acc += Math.min(100, g.last ? t - g.last : 0); g.last = t;
    if (!g.emu) while (g.acc >= 1000 / 60) { for (let k = 0; k < (g.speed || 1); k++) gameStep(g); g.acc -= 1000 / 60 }
    if (g.cv && g.cv.isConnected) { if (!g.emu) gameRender(g); gameHud(g) }
  } catch (e) { if (!g.loopErr) { g.loopErr = true; console.error("gameLoop", e) } }
}
function toPcm16(chunks, rate) {
  const n = chunks.reduce((a, x) => a + x.length, 0), ratio = rate / 16000, out = new Int16Array(Math.floor(n / ratio)), flat = new Float32Array(n);
  let o = 0; chunks.forEach(x => { flat.set(x, o); o += x.length });
  for (let i = 0; i < out.length; i++) { const a = Math.floor(i * ratio), b = Math.min(n, Math.floor((i + 1) * ratio)); let s = 0; for (let j = a; j < b; j++) s += flat[j]; out[i] = Math.max(-1, Math.min(1, s / Math.max(1, b - a))) * 32767 }
  return out;
}
// 회의 녹음 (1.6.3 안 잃기):
//   소리 → 2 초 조각 → 폰 저장소 (IndexedDB) 에 먼저 → 뇌에 올라간 것만 지움. 뇌가 없어도 녹음은 시작 · 계속됨.
//   마이크가 끊기거나 소리가 안 오면 저절로 다시 잡고 (meetFix) 그동안 진동 · 빨간 글, 빠진 만큼은 조각의 t= 로 뇌가 적음.
//   화면이 새로 열리면 (meetBoot) 남은 조각을 올리고 「이어서 / 끝내기」 를 물음. 끝내기 = 길게.
let meet = null;
const MEET_SLICE_S = 2, MEET_DEAD_MS = 2500, MEET_ZERO_S = 20, MEET_CUT_MS = 600000;
const MEETS = { up: [], cut: null, db: null, ready: null };
let rangAt = null;
const mmDur = s => s >= 60 ? Math.floor(s / 60) + "분 " + Math.round(s % 60) + "초" : Math.max(1, Math.round(s)) + "초";
function meetClock() { if (!meet) return ""; const s = Math.floor((Date.now() - meet.t0) / 1000); return (s >= 3600 ? Math.floor(s / 3600) + ":" : "") + String(Math.floor(s % 3600 / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0") }
// 폰 저장소: 조각 {k: [녹음, 번호], t, data}. 안 되는 브라우저 (비공개 창) 면 이 화면이 들고만 있음.
function meetDb() {
  if (MEETS.ready) return MEETS.ready;
  MEETS.ready = new Promise(res => {
    try {
      const rq = indexedDB.open("hermesMeet", 1);
      rq.onupgradeneeded = () => rq.result.createObjectStore("p", { keyPath: "k" });
      rq.onerror = () => res(false); rq.onsuccess = () => { MEETS.db = rq.result; res(true) };
    } catch (e) { res(false) }
  });
  return MEETS.ready;
}
function meetPut(m, c) {
  if (DEMO || !MEETS.db) return;
  try { const tx = MEETS.db.transaction("p", "readwrite"); tx.objectStore("p").put({ k: [m.key, c.n], t: c.t, data: c.data.buffer }); tx.onabort = () => { m.noStore = true }; if (tx.commit) tx.commit() } catch (e) { m.noStore = true }
}
function meetDel(m, c) { if (MEETS.db) try { MEETS.db.transaction("p", "readwrite").objectStore("p").delete([m.key, c.n]) } catch (e) {} }
function meetParts(key) {
  return meetDb().then(ok => !ok ? [] : new Promise(res => {
    const g = MEETS.db.transaction("p").objectStore("p").getAll(IDBKeyRange.bound([key, 0], [key, Infinity]));
    g.onsuccess = () => res((g.result || []).map(r => ({ n: r.k[1], t: r.t, data: new Int16Array(r.data) }))); g.onerror = () => res([]);
  }));
}
function meetBook(f) { try { const b = JSON.parse(localStorage.getItem("hermesMeets") || "{}"); f(b); localStorage.setItem("hermesMeets", JSON.stringify(b)) } catch (e) {} }
function meetNote(m) { if (!DEMO) meetBook(b => { b[m.key] = { id: m.id, base: m.base, tb: m.tb, next: m.next, t0: m.t0, at: Date.now(), stop: !!m.stop } }) }
function meetHold(m) {                               // 다른 탭이 「끊긴 녹음」 으로 잘못 알지 않게 녹음 · 올리기 동안 자물쇠
  if (navigator.locks) navigator.locks.request("meet-" + m.key, () => new Promise(r => { m.unlock = r })).catch(() => {});
}
async function meetStart(old) {
  if (meet || meetStart.busy) return;
  if (!audio) { toast("먼저 화면을 한 번 눌러 시작하세요"); return }
  meetStart.busy = true;
  const m = old || { key: Date.now().toString(36) + Math.random().toString(36).slice(2, 6), id: DEMO ? "demo" : null, base: 0, tb: 0, next: 0, t0: Date.now(), q: [] };
  Object.assign(m, { buf: [], n: 0, lv: 0, zero: 0, bad: "", badAt: 0, last: Date.now(), acked: 0, sending: false, live: { n: 0, lines: [], err: "", at: 0, busy: false } });
  try { await meetDb(); await meetMic(m) }
  catch (e) { meetStart.busy = false; edge(); toast(micErrText(e), 0, 4000); if (old) { MEETS.cut = old; draw() } return }
  if (!old) m.t0 = Date.now();
  meet = m; meetStart.busy = false; if (!m.unlock) meetHold(m); meetNote(m); keepAwake();
  m.timer = setInterval(meetTick, 500);
  if (cur().v !== "meet") stack.push({ v: "meet" });
  beep([660, 880], 0.08, 0.16); hap("rampUp"); toast(old ? "이어서 녹음해요" : "회의 녹음 시작"); draw();
  meetSend(m);
}
async function meetMic(m) {                          // 마이크 열기 · 다시 열기. 앞 마이크는 먼저 놓음 (아이폰은 하나만 됨)
  meetUnmic(m); const gen = m.gen = (m.gen || 0) + 1, off = () => m.gone || m.gen !== gen;
  if (audio.state === "closed") audio = new (window.AudioContext || window.webkitAudioContext)();
  if (audio.state !== "running") try { await Promise.race([audio.resume(), new Promise(r => setTimeout(r, 800))]) } catch (e) {}
  const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
  if (off()) { stream.getTracks().forEach(t => t.stop()); return }
  let node = null;
  try {
    if (!audio.meetMod) { await audio.audioWorklet.addModule("/web/meet-mic.js"); audio.meetMod = true }
    node = new AudioWorkletNode(audio, "meet-mic", { numberOfOutputs: 1 }); node.port.onmessage = ev => { if (m.node === node) meetHear(m, ev.data) };
  } catch (e) {                                      // 옛 브라우저
    node = audio.createScriptProcessor(4096, 1, 1); node.onaudioprocess = ev => { if (m.node === node) meetHear(m, new Float32Array(ev.inputBuffer.getChannelData(0))) };
  }
  if (off()) { stream.getTracks().forEach(t => t.stop()); return }
  if (m.n) meetFlush(m);                             // 앞 마이크 소리는 앞 조각으로 (빈 시간이 가운데 묻히지 않게)
  const src = audio.createMediaStreamSource(stream), mute = audio.createGain(); mute.gain.value = 0;
  Object.assign(m, { stream, src, node, rate: audio.sampleRate, last: Date.now(), zero: 0 });
  src.connect(node); node.connect(mute).connect(audio.destination);
}
function meetUnmic(m) { try { if (m.node) m.node.disconnect(); if (m.src) m.src.disconnect(); if (m.stream) m.stream.getTracks().forEach(t => t.stop()) } catch (e) {} m.node = m.src = m.stream = null }
function meetHear(m, x) {
  if (meet !== m) return;
  const now = Date.now(); if (now - m.last > 1500 && m.n) meetFlush(m);
  if (!m.n) m.bt = Math.max(0, (now - m.t0) / 1000 - x.length / m.rate);
  m.last = now; m.buf.push(x); m.n += x.length;
  if (rec && rec.shared) rec.chunks.push(x);
  let v = 0; for (let i = 0; i < x.length; i += 16) v = Math.max(v, Math.abs(x[i])); m.lv = v;
  m.zero = v === 0 ? m.zero + x.length / m.rate : 0;
  if (m.n >= m.rate * MEET_SLICE_S) meetFlush(m);
}
function meetWhy(m) {                                // 지금 소리가 안 담기는 까닭 ("" = 잘 담김)
  const tr = m.stream && m.stream.getAudioTracks()[0];
  if (!tr || tr.readyState === "ended" || Date.now() - m.last > MEET_DEAD_MS) return "마이크가 끊겼어요";
  if (tr.muted) return "다른 앱이 마이크를 쓰고 있어요";
  return m.zero > MEET_ZERO_S ? "소리가 하나도 안 들려요" : "";
}
function meetTick() {
  const m = meet; if (!m) return; const t = meetClock(), now = Date.now();
  [$("meetT"), $("meetBig"), $("meetLock")].forEach(e => { if (e) e.textContent = (e.id === "meetT" ? "● " : e.id === "meetLock" && !e.dataset.short ? "녹음 " : "") + t });
  const lv = $("meetLv"); if (lv) lv.style.width = Math.min(100, m.lv * 260) + "%";
  const ag = document.querySelector(".it.meet.on .ag"); if (ag) ag.textContent = t;
  if (now - m.last > 1000) m.lv = 0;
  const why = meetWhy(m);
  if (why && !m.bad) { m.badAt = m.last; m.badN = 0; m.rung = 0 }
  if (why) {
    m.bad = why;
    if (now - m.rung > 5000) { m.rung = now; m.badN++; if (sleeping) wakeScreen(); beep([880, 440, 880], 0.12, 0.3); hap("long"); toast("‼ 녹음 멈춤 · " + why) }
    if (now - (m.fixAt || 0) > 4000 && (m.zero <= MEET_ZERO_S || !m.zeroTry)) { if (m.zero > MEET_ZERO_S) m.zeroTry = true; meetFix(m) }
  } else if (m.bad) {
    const gap = (now - m.badAt) / 1000; m.bad = ""; m.zeroTry = false;
    hap("double"); toast("녹음 다시 이어졌어요 · " + mmDur(gap) + " 빠짐"); draw();
  }
  if (document.visibilityState === "visible" && (!wl || wl.released) && now - (m.wlAt || 0) > 5000) { m.wlAt = now; keepAwake() }
  if (m.q.length && now - (m.triedAt || 0) > 2000) meetSend(m);
  const nt = $("meetNote"); if (nt) { const s = meetSay(m); if (nt.textContent !== s) nt.textContent = s; nt.classList.toggle("bad", !!m.bad); const en = $("meetEnd"); if (en) en.hidden = !meetWarn(m) }
  hdNotify();
  const c = cur(); if (!DEMO && m.id && c && c.v === "meet" && !m.live.busy && now - m.live.at > 1800) meetLive(m);
}
const MEET_END = "1.5초 누르면 끝";
function meetWarn(m) { return !!m.bad || m.q.length > 3 || !!m.live.err }
function meetSay(m) {                                // 녹음 화면 맨 아래 한 줄
  if (m.bad) return "‼ " + m.bad + " · 다시 잇는 중";
  if (m.q.length > 3) return "PC 에 못 붙음 · 폰에 " + mmDur(m.q.length * MEET_SLICE_S) + " 쌓아 둠" + (m.noStore ? " (화면 닫지 마세요)" : "");
  return m.live.err ? m.live.err : (wl && !wl.released || DEMO ? "저장되는 중 · " : "화면을 켜 두세요 · ") + MEET_END;
}
async function meetFix(m) {                          // 마이크 다시 잡기
  if (m.fixing) return;
  m.fixing = true; m.fixAt = Date.now();
  try { await Promise.race([meetMic(m), new Promise((_, no) => setTimeout(() => no(new Error("늦음")), 8000))]) } catch (e) { console.warn("meetFix", e.name) }
  m.fixing = false; m.fixAt = Date.now();
}
async function meetLive(m) {                         // 실시간 자막 (1.4.23): 회의 화면이 보이는 동안 1.8 초마다 새 줄
  const L = m.live, id = m.id; L.busy = true; L.at = Date.now();
  try {
    const j = await (await fetch("/api/meet/live?id=" + id + "&n=" + L.n, { cache: "no-store", signal: meetCut(8000) })).json();
    if (j.ok && id === m.id) { const was = L.lines.length + "|" + L.n + "|" + L.err;
      (j.lines || []).forEach(x => { if (x.n > L.n) { L.lines.push(x); L.n = x.n } }); L.lines = L.lines.slice(-40); L.err = j.err || "";
      const c = cur(); if (meet === m && c && c.v === "meet" && was !== L.lines.length + "|" + L.n + "|" + L.err) draw() }
  } catch (e) {}
  L.busy = false;
}
function meetCut(ms) { const a = new AbortController(); setTimeout(() => a.abort(), ms); return a.signal }
function meetFlush(m) {
  if (!m || !m.n) return;
  const c = { n: m.next++, t: m.bt || 0, data: toPcm16(m.buf, m.rate) }; m.buf = []; m.n = 0;
  if (DEMO) return;
  m.q.push(c); meetPut(m, c); meetNote(m); meetSend(m);
}
function meetPost(path, body) { return fetch(path, { method: "POST", headers: { "Content-Type": body ? "application/json" : "application/octet-stream" }, body: body ? JSON.stringify(body) : undefined, signal: meetCut(10000) }) }
const meetUrl = (m, c) => "/api/meet/chunk?id=" + m.id + "&seq=" + (c.n - m.base) + "&t=" + Math.max(0, c.t - m.tb).toFixed(2);
async function meetSend(m) {                         // 앞에서부터 차례로. 못 올리면 그대로 두고 다음 박자에 다시
  if (m.sending || DEMO) return; m.sending = true;
  try {
    while (m.q.length || (m === meet && !m.id)) {
      m.triedAt = Date.now();
      if (!m.id) {                                   // 뇌 쪽 녹음 열기 (처음 · 뇌에서 없어졌을 때는 남은 것부터 새 녹음으로)
        const j = await (await meetPost("/api/meet/start")).json(); if (!j.ok) break;
        m.base = m.q.length ? m.q[0].n : m.next; m.tb = m.q.length && m.base ? m.q[0].t : 0; m.id = j.id; m.live.n = 0; meetNote(m); continue;
      }
      const c = m.q[0];
      const r = await fetch(meetUrl(m, c), { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: c.data.buffer, signal: meetCut(15000) });
      if (r.status === 409) { m.id = null; continue }
      if (!r.ok) break;
      m.q.shift(); m.acked = Date.now(); meetDel(m, c);
    }
  } catch (e) {}
  m.sending = false;
}
function meetStop() {
  const m = meet; if (!m) return;
  meetFlush(m); meet = null; m.gone = true; m.stop = true; clearInterval(m.timer); meetUnmic(m); meetNote(m);
  beep([880, 660], 0.08, 0.16); hap("rampDown"); toast(m.next ? "회의 녹음 끝 · 정리 중" : "녹음 끝 · 담긴 소리 없음"); quietShow(); draw();
  meetUp(m);
}
async function meetUp(m) {                           // 끝난 녹음: 남은 조각을 다 올릴 때까지 → 끝 신호. 화면을 닫아도 다음에 열 때 이어 올림
  if (DEMO) return;
  MEETS.up.push(m); m.live = m.live || { n: 0 };
  for (let k = 0; ; k++) {
    if (m.q.length) await meetSend(m);
    if (!m.q.length && !m.sending) {
      if (!m.id) break;
      try { if ((await meetPost("/api/meet/stop", { id: m.id })).ok) break } catch (e) {}
    }
    if (k === 2) { toast("PC 에 못 붙음 · 붙으면 올려요"); draw() }
    await new Promise(r => setTimeout(r, m.sending ? 300 : 3000));
  }
  meetBook(b => { delete b[m.key] }); MEETS.up = MEETS.up.filter(x => x !== m); if (m.unlock) m.unlock();
  draw(); setTimeout(poll, 1500);
}
async function meetBoot() {                          // 화면을 새로 열었을 때: 지난번에 끊긴 녹음
  if (DEMO) return;
  let book = {}; meetBook(b => { book = b });
  for (const key of Object.keys(book)) {
    const o = book[key], m = { key, id: o.id || null, base: o.base || 0, tb: o.tb || 0, t0: o.t0, stop: !!o.stop, at: o.at, live: { n: 0 }, sending: false };
    let mine = !navigator.locks;
    for (let i = 0; i < 4 && !mine; i++) {           // 다른 탭이 녹음 중이면 손 안 댐
      mine = await new Promise(res => navigator.locks.request("meet-" + key, { ifAvailable: true }, l => { if (!l) { res(false); return } res(true); return new Promise(r => { m.unlock = r }) }));
      if (!mine) await new Promise(r => setTimeout(r, 700));
    }
    if (!mine) continue;
    m.q = await meetParts(key); m.next = Math.max(o.next || 0, ...m.q.map(c => c.n + 1));
    if (!m.stop && Date.now() - o.at < MEET_CUT_MS && !MEETS.cut && !meet) {
      MEETS.cut = m; if (m.q.length) meetSend(m);
      stack.push({ v: "lst", k: "meetcut", sel: 0 }); hap("long"); draw();
    } else { m.stop = true; meetUp(m) }
  }
}
function meetCutGo(go) {                             // 끊긴 녹음: 이어서 / 여기까지
  const m = MEETS.cut; if (!m) { stack.pop(); draw(); return }
  if (go && !audio) { toast("먼저 화면을 한 번 눌러 시작하세요"); return }
  MEETS.cut = null; if (cur().v === "lst" && cur().k === "meetcut") stack.pop();
  if (go) meetStart(m); else { m.stop = true; meetNote(m); toast("여기까지 저장해요"); draw(); meetUp(m) }
}
addEventListener("pagehide", () => {                 // 닫히는 순간 남은 조각: 폰 저장소 + (앞이 다 올라갔으면) 바로 보냄
  const m = meet; if (!m || DEMO) return; const busy = m.sending; m.sending = true; meetFlush(m); m.sending = busy;
  if (!busy && m.id && m.q.length === 1 && m.q[0].data.byteLength < 64000) fetch(meetUrl(m, m.q[0]), { method: "POST", keepalive: true, headers: { "Content-Type": "application/octet-stream" }, body: m.q[0].data.buffer }).catch(() => {});
});
addEventListener("beforeunload", e => { if (!DEMO && (meet || MEETS.up.some(m => m.q.length))) { e.preventDefault(); e.returnValue = "" } });
addEventListener("pointerdown", () => { if (meet && audio && audio.state !== "running") audio.resume().catch(() => {}) }, true);
meetBoot();
let rec = null, voiceHeld = false, voiceCancel = false;
// 1.6.20 못 보낸 녹음 · 말한 글을 들고 있는 화면의 L1 = 누른 순간부터 담되 0.45 초를 넘겨야 옛것을 버리고 새로 말하기 (펌웨어 l1_try 와 같음)
const TALK_MS = 450; let recTry = null;
function recTake() { const x = recTry; recTry = null; if (!x) return; if (cur() !== x.old || sleeping || !voiceHeld) { recFree(); return } stack.pop(); stack.push(x.fr); hap("tick"); draw() }
function recUntry() { const x = recTry; recTry = null; if (x) clearTimeout(x.tm); recFree() }
function recFree() {                                                     // 마이크를 놓음 (담던 것은 돌려줌)
  const r = rec; rec = null; if (!r) return null; clearTimeout(r.lim);
  if (!r.shared) try { r.proc.disconnect(); r.src.disconnect(); r.stream.getTracks().forEach(t => t.stop()) } catch (e) {}
  return r;
}
// 뇌는 한 번에 90 초까지 받음 → 그 앞에서 저절로 끊어 보냄 (전엔 넘으면 전부 잃음)
function voiceLimit(r) { r.lim = setTimeout(() => { if (rec !== r) return; toast("한 번에 90초까지예요 · 여기까지 보내요"); recStop() }, 88000) }
// 마이크 · 카메라 오류 이름 → 어디를 보면 되는지
function micErrText(e) {
  if (!navigator.mediaDevices) return "이 주소에선 마이크가 안 돼요 · PC 웹앱의 「폰에서 열기」로 들어와 주세요";
  const n = (e && e.name) || "";
  return n === "NotAllowedError" || n === "SecurityError" ? "마이크 허락이 꺼져 있어요 · 브라우저 설정에서 켜 주세요"
    : n === "NotFoundError" || n === "OverconstrainedError" ? "마이크가 없어요 · 연결됐는지 봐 주세요"
      : n === "NotReadableError" || n === "AbortError" ? "다른 앱이 마이크를 쓰고 있어요 · 닫고 다시 해 주세요" : "마이크를 못 열었어요 · 다시 눌러 주세요";
}
async function recStart() {
  voiceHeld = true; voiceCancel = false; input();
  const old = heldVoice(cur()) ? cur() : null, fail = () => { if (old) recUntry(); if (!old || cur() !== old) stack.pop() };
  let target = null;
  let recT = null, newS = false, camN = false, photoN = false, dfix = null, handN = false, msgN = false;
  if (cur().v === "voice") { target = cur().target; recT = cur().recT; newS = !!cur().newS; camN = !!cur().camN; photoN = !!cur().photoN; dfix = cur().dfix || null; handN = !!cur().handN; msgN = !!cur().msgN; if (!old) stack.pop() } else { target = cur().v === "read" ? cur().id : MUSE.here() ? tabNow().sid : null; recT = cur().v === "rec" ? cur().id : null; newS = cur().v === "new"; camN = cur().v === "gsend"; photoN = cur().v === "photo"; dfix = cur().v === "draft" ? cur().id : null; handN = cur().v === "hand"; msgN = cur().v === "msg" }
  const fr = { v: "voice", phase: "rec", target, recT, newS, camN, photoN, dfix, handN, msgN };
  if (old) recTry = { old, fr, tm: setTimeout(recTake, TALK_MS) }; else { stack.push(fr); draw() }
  if (!audio) { fail(); toast("먼저 화면을 한 번 눌러 시작하세요"); return }
  try {
    if (meet) { rec = { shared: true, chunks: [], rate: meet.rate, t: Date.now() }; voiceLimit(rec); if (!voiceHeld) recStop(); return }
    const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    const src = audio.createMediaStreamSource(stream), proc = audio.createScriptProcessor(4096, 1, 1), mute = audio.createGain(); mute.gain.value = 0;
    const chunks = [];
    proc.onaudioprocess = ev => { const x = ev.inputBuffer.getChannelData(0); chunks.push(new Float32Array(x)); let m = 0; for (let i = 0; i < x.length; i += 64) m = Math.max(m, Math.abs(x[i])); const dot = $("micdot"); if (dot) dot.style.transform = `scale(${1 + Math.min(0.35, m * 1.4)})` };
    src.connect(proc); proc.connect(mute).connect(audio.destination);
    rec = { stream, src, proc, chunks, rate: audio.sampleRate, t: Date.now() }; voiceLimit(rec);
    if (!voiceHeld) recStop();
  } catch (e) { if (cur().v === "voice") { fail(); edge(); toast(micErrText(e), 0, 4000) } }
}
async function recStop() {
  const r = recFree(); if (!r) return;
  const c = cur(); if (c.v !== "voice" || c.phase !== "rec") return;
  if (Date.now() - r.t < TALK_MS) { stack.pop(); draw(); return }
  c.buf = toPcm16(r.chunks, r.rate); voiceSend(c);
}
// 1.6.12 녹음 보내기: 못 보냈으면 (끊김 · 받아쓰기 오류) 녹음을 들고 있다가 가운데 = 다시 보내기 (전엔 말한 것이 사라짐)
async function voiceSend(c) {
  c.phase = "stt"; voiceCancel = false; draw();
  let text = "", why = "";
  try {
    const res = await fetch("/api/voice", { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: c.buf.buffer, signal: AbortSignal.timeout(120000) });
    const j = await res.json().catch(() => ({})); text = (j.text || "").trim(); if (!text && (j.error || !res.ok)) why = "받아 적기 실패 · " + (j.error || res.status);
  } catch (e) { why = "PC 에 못 보냈어요" }
  if (voiceCancel || cur() !== c) return;
  if (why) { c.phase = "keep"; c.why = why; sendFail(); draw(); return }
  stack.pop();
  if (!text) { edge(); toast("못 알아들었어요"); draw(); return }
  beep([880], 0.07, 0.14);
  if (c.camN) { const cv = cur(); if (cv.v === "gsend") { cv.note = text.slice(0, 500); draw(); return } }
  if (c.handN) { const hv = cur(); if (hv.v === "hand") { hv.note = text.slice(0, 2000); if (hv.step === "go") hv.sel = 0; draw(); return } }
  if (c.msgN) { const mv = cur(), m = mv.v === "msg" && msgFind(mv.k, mv.id);   // 01/02 받은 말에 한마디 = 녹음 카드처럼 그 글을 세션에 넘기기
    if (!m) { edge(); toast("목록에서 빠졌어요"); draw(); return }
    const ids = msgPicked(mv.k).filter(id => id !== m.id).concat([m.id]); return handOpen("msgs", ids, srcName(mv.k) + " " + ids.length + " 개", text.slice(0, 2000)) }
  if (c.photoN) { const pv = cur(), ph = pv.v === "photo" && galFind(pv.id); if (ph) { ph.note = text.slice(0, 500); galStore(ph); toast("메모 붙였어요"); return } }
  if (c.newS) { const nv = cur(); if (nv.v === "new") { nv.text = text; nv.sel = 0; draw(); return } }
  if (c.dfix) { const d = findDraft(c.dfix), s = d && find(d.sid); if (!d || !s) { edge(); toast("올려 둔 세션이 없어요"); draw(); return }
    return queueSend({ tell: true, sid: s.id, dfix: d.id, home: true, text: "보낼 준비 고쳐 줘 (" + DRAFT_APP[d.src] + " · " + d.room + "): " + text, msg: "고칠 말 → " + s.title }) }
  if (c.recT) { const card = findRec(c.recT); if (!card || card.status !== "ready") { edge(); toast("아직 넘길 수 없어요"); draw(); return }
    const ids = recPicked().filter(id => id !== String(c.recT)).concat([String(c.recT)]); return handOpen("recs", ids, "녹음 " + ids.length + " 개", text) }
  if (c.target) { voiceTell(c.target, text); return }
  findSessions(text);
}
// 화면 키 (위 키 · PC Esc): 짧게 = 끄기 · 켜기 (상태판 · 파일 뷰어 = 닫기) · 꺼진 때 1 초 = 안 켜고 진동만 (1.6.10, 그 전 = 짧게 진동 · 길게 켜기)
const scrKey = {
  t: null, on: false, held: false, was: false,                          // was = 누를 때 꺼져 있었나. 누르는 사이 저절로 꺼지거나 켜졌으면 떼도 그대로
  down() {
    if (talking()) { edge(); return }                                    // 01/02 말하는 중 = 끝 진동만
    this.on = true; this.held = false; this.was = sleeping; clearTimeout(this.t); this.t = setTimeout(() => { if (this.was && sleeping) { this.held = true; pocket() } }, LAND_MS);
  },
  up() { if (!this.on) return; this.on = false; clearTimeout(this.t); if (talking()) edge(); else if (!this.held && this.was === sleeping) hvScreen() },   // 01/02 켜진 화면 = 오래 눌렀다 떼어도 끔
};
function talking() { return !sleeping && (l1.down || (cur().v === "voice" && cur().phase === "rec")) }
keyInput("kEsc", () => scrKey.down(), () => scrKey.up(), () => talking() ? "" : "click");
function waitList() {
  const T = k => TABS.findIndex(t => t.k === k), out = [];
  queue().forEach(s => out.push({ key: s.id, tab: T("claude"), t: s.title, go: () => openSession(s.id) }));
  all().filter(s => s.state === "stalled" && !acked.has(qkey(s))).forEach(s => out.push({ key: s.id, tab: T("claude"), t: s.title, go: () => openSession(s.id) }));
  if (FEAT) drafts().forEach(d => out.push({ key: "#draft:" + d.id, tab: T(DRAFT_APP[d.src]), t: "보낼 준비 · " + d.room, go: () => stack.push({ v: "draft", id: d.id, sel: 0 }) }));
  inboxAll().filter(r => r.card.new).forEach(r => out.push({ key: "rec:" + r.card.id, tab: T(r.card.kind), t: r.card.kind + " · " + (r.card.room || r.card.who || ""), go: () => openRec(r.card.id) }));
  recs().filter(r => !r.card.inbox && r.card.status === "ready" && !seen.has(r.card.id)).forEach(r => out.push({ key: "rec:" + r.card.id, tab: T("rec"), t: recName(r.card), go: () => openRec(r.card.id) }));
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
           const r = await fetch("/api/state?dev=1&on=" + on + "&idle=" + Math.round((Date.now() - lastInput) / 1000), { cache: "no-store", signal: AbortSignal.timeout(8000) }); if (!r.ok) throw 0; d = await r.json() }
    lastOk = Date.now(); trackSess(d); obTrack(d); MUSE.sentTrack(d); linkOk(true); msgTrack(d);
    let rung = null;                                  // 종 (1.4.23): 뇌의 rang.at 이 커지면 울림 (처음 본 값 = 기준)
    if (!DEMO) { const ra = d.rang && +d.rang.at || 0;
      if (rangAt == null) rangAt = ra;
      else if (ra > rangAt) { rangAt = ra; rung = d.rang.id; if (!quiet(d.rang.id, d.rang.title, "끝남")) { beep([660, 880, 1175], 0.09, 0.2); chHap((d.sessions || []).find(x => x.id === d.rang.id), "bell", "bell"); wakeScreen(); toast("끝남 · " + (d.rang.title || "세션")) } } }
    if (!DEMO && d.phone != null) { const a = $("phoneLink"); if (a) a.textContent = "받은 사진" + (d.phone ? " " + d.phone : "") }
    if (prev && prev.v !== d.v) {
      const before = new Map(prev.sessions.map(s => [s.id, s.state])), rank = { question: 3, stalled: 2, done: 1 };
      let pick = null; for (const s of d.sessions) { const w = before.get(s.id); if (w && w !== s.state && rank[s.state] && !(s.state === "stalled" && s.note === "멈춤") && (!pick || rank[s.state] > rank[pick.state])) pick = s }
      const pr = new Set((prev.recs || []).filter(c => c.status === "ready").map(c => c.id)), hid = x => JSON.stringify(x.hidden_calls || []), newRec = hid(prev) === hid(d) && (d.recs || []).some(c => c.status === "ready" && !pr.has(c.id));   // 1.6.26 숨기기 · 다시 보이기로 나온 카드 = 새것 아님
      data = d; prev = d;
      if (newRec && S.alerts !== "off" && !meet) { beep([523, 784], 0.1, 0.18); hap("double"); wakeScreen() }
      if (pick && pick.id !== rung && S.alerts !== "off" && !(S.alerts === "important" && pick.state === "done")) { alertFor(pick); return }
    }
    prev = d; data = d; usageAlert(); remindTick(); saidTick(); if (OUTQ.list.length && !DEMO) outqFlush(); if (cur().v !== "voice") draw(); else leds(); hvTry();
    if (cur().v === "read" && (poll.n = (poll.n || 0) + 1) % 2 === 0) fetchFeed(cur().id);
  } catch (e) { linkOk(false); if (data && cur().v !== "voice") draw() }
  document.body.classList.toggle("dim", S.dimMin > 0 && !game && Date.now() - lastInput > S.dimMin * 60 * 1000);
}
// 1.6.20 꺼진 화면을 알림이 켬 = 15 초 뒤 다시 끔 (위 키로 끈 것과 같음 · 자리 그대로). 그 사이 아무 키나 누르면 안 끔 · 또 온 알림 = 그때부터 15 초 · 게임 중엔 안 끔
const AUTO_OFF_MS = 15000;
function wakeScreen() { if (sleeping || autoOff) autoOff = Date.now() + AUTO_OFF_MS; sleeping = false; lastInput = Date.now(); document.body.classList.remove("dim") }
setInterval(() => { if (autoOff && !sleeping && !game && Date.now() >= autoOff) sleepNow() }, 250);
let wl = null;
async function keepAwake() { try { if ("wakeLock" in navigator && document.visibilityState === "visible") wl = await navigator.wakeLock.request("screen") } catch (e) {} }
setInterval(() => { jit = [Math.round(Math.random() * 4 - 2), Math.round(Math.random() * 4 - 2)]; devXf() }, 60000);
document.addEventListener("visibilitychange", () => {
  const g = game, emuOn = g && g.emu && EMU && !g.status;
  if (document.visibilityState === "visible") { keepAwake(); poll(); meetTick(); if (emuOn && !g.menu) try { EMU.resumeGame() } catch (e) {} }
  else if (emuOn) { emuAll(true); g.keys = {}; try { EMU.pauseGame() } catch (e) {} emuSave(g, true) }
});
$("start").addEventListener("click", () => {
  $("start").style.display = "none";
  try { audio = new (window.AudioContext || window.webkitAudioContext)(); audio.resume() } catch (e) {}
  keepAwake();
  pushSetup(false);
});
function openCal() { $("cal").style.display = "flex"; const k0 = kNow(); $("cr").value = k0; showCal(k0) }
function showCal(k) { document.documentElement.style.setProperty("--k", k); place($("card"), 0, 0, 53.98, 85.60); Object.assign($("card").style, { position: "relative", left: "auto", top: "auto" }); $("cv").textContent = (k * 25.4 * devicePixelRatio).toFixed(0) + " ppi 로 계산 중" }
$("cr").addEventListener("input", e => showCal(parseFloat(e.target.value)));
$("cm").onclick = () => { $("cr").value = (parseFloat($("cr").value) - 0.01).toFixed(2); showCal(parseFloat($("cr").value)) };
$("cp").onclick = () => { $("cr").value = (parseFloat($("cr").value) + 0.01).toFixed(2); showCal(parseFloat($("cr").value)) };
$("co").onclick = () => { K = parseFloat($("cr").value); try { localStorage.setItem("pxPerMm", K) } catch (e) {} $("cal").style.display = "none"; layout(); draw() };
$("cc").onclick = () => { $("cal").style.display = "none"; layout(); draw() };
$("calopen").onclick = e => { e.preventDefault(); openCal() };
addEventListener("pointerdown", () => { autoOff = 0; if (!audio) try { audio = new (window.AudioContext || window.webkitAudioContext)(); audio.resume() } catch (e) {} }, true);
const hvIsMuse = i => TABS[i].k === "muse";
function hvLayer0() {
  if (input()) return;
  if (game) return;
  if (keyBusy()) { keyDrop(); return }
  if (isCut(cur())) { esc(); return }                                   // 1.6.20 「언제 넣을까」 = 짧게와 같음
  const h = stack[0], from = h.tab || 0, m = hvIsMuse(from), c = curS();
  const to = HV.last[m ? "app" : "muse"] != null ? HV.last[m ? "app" : "muse"] : TABS.findIndex((t, i) => hvIsMuse(i) !== m);
  if (to < 0) { edge(); toast("PC 세션 없음"); return }                  // 갈 칸이 없음 = 보던 화면 그대로
  HV.last[m ? "muse" : "app"] = from;
  if (stack.some(x => x.v === "voice")) voiceCancel = true;              // 안쪽 화면을 한꺼번에 접기 전 뒷정리 (esc 가 한 단계씩 하던 것)
  if (c.v === "settings" && c.edit) { S[c.edit] = c.orig; c.edit = null; layout() }
  if (stack.some(x => x.v === "pdf")) docFree();
  recLeave(); stack = [h];
  h.keys = h.keys || {}; h.keys[from] = TABS[from].k === "rec" ? null : h.key; h.tab = to; h.key = h.keys[to] != null ? h.keys[to] : null; h.sel = 0;
  if (TABS[to].k === "game") loadGames();
  stack = [h]; tick(); draw();
}
function hvLayer() { hvSlide(0, hvIsMuse(stack[0].tab || 0) ? 1 : -1, hvLayer0) }
const HV_MS = 150;
function hvSlide(dx, dy, fn) {
  const scr = $("scr"), wrap = scr.parentNode, tab = () => stack[0].tab || 0;
  if (sleeping || game || !scr.animate || matchMedia("(prefers-reduced-motion: reduce)").matches) { fn(); return }
  wrap.querySelectorAll(".hvghost").forEach(g => g.remove());
  const g = scr.cloneNode(true), a = tab(); fn(); if (tab() === a || sleeping) return;
  const r = scr.getBoundingClientRect(), L = /rotate/.test(scr.style.transform);
  const vx = (L ? dy : dx) * r.width, vy = (L ? -dx : dy) * r.height, o = { duration: HV_MS, easing: "cubic-bezier(.25,.7,.3,1)" };
  g.querySelectorAll("video, canvas, iframe").forEach(x => x.remove());
  g.classList.add("hvghost"); wrap.appendChild(g);
  const ga = g.animate([{ translate: "0 0" }, { translate: -vx + "px " + -vy + "px" }], { ...o, fill: "forwards" });
  ga.onfinish = ga.oncancel = () => g.remove();
  scr.animate([{ translate: vx + "px " + vy + "px" }, { translate: "0 0" }], o);
  setTimeout(() => g.remove(), HV_MS + 300);
}
function hvDots(scr) {
  const T = tabNow(), ds = el("div", "hvdots bot"), M = T.k === "muse";
  TABS.filter(t => (t.k === "muse") === M).forEach(t => { const x = M ? hvSessDot(t.sid) : ""; ds.appendChild(el("i", (t === T ? "on" : "") + (x ? " " + x : ""))) });
  scr.appendChild(ds);
}
function hvHead(scr, view) {
  const T = tabNow(), hd = el("div", "hvhd"), p = hvPill(T);
  hd.appendChild(el("div", "hvn", T.n));
  if (p) hd.appendChild(el("div", "hvpill", p));
  scr.insertBefore(hd, view);
}
function hvScreen(off) {
  if (sleeping && !off) {
    if (HV.jump != null && !game && !heldVoice(cur()) && !isCut(cur())) { const i = TABS.findIndex(t => t.k === "muse" && t.sid === HV.jump), h = stack[0]; if (i >= 0) { h.tab = i; h.key = null; h.sel = 0; stack = [h] } }
    HV.jump = null; input(); return;
  }
  if (sleeping || input()) return;                                  // 켜진 상태판 = 닫기만
  sleepNow();
}
// 카메라 · 갤러리 칸에서 막 들어간 화면 (좌우 = 그 칸처럼: 끝에서 더 = 옆 칸). 둘 다 첫 화면의 「켜기」 · 「열기」 를 눌러야 들어감 (01/02)
const hvAutoK = { cam: "cam", gal: "gal" };
const hvIsAuto = () => !game && stack.length === 2 && stack[0].v === "home" && hvAutoK[tabNow().k] === stack[1].v;
const hvSide0 = side;
side = function (d) { hvSlide(d > 0 ? 1 : -1, 0, () => { hvSide0(d) }) };
const hvDraw0 = draw;
draw = function () {
  const scr = $("scr"), auto = !sleeping && hvIsAuto() && cur().v === "gal" && !cur().multi;
  const home = !sleeping && !game && stack.length === 1 && stack[0].v === "home", k = home ? tabNow().k : "";
  let none = false; try { none = k === "rec" && !meet && !recs().filter(r => !r.card.inbox).length } catch (e) {}
  scr.classList.toggle("hvauto", auto); scr.classList.toggle("hvdot", home || auto); scr.classList.toggle("hvnone", none); scr.dataset.hk = k;
  hvDraw0();
  if (auto) { const v = scr.querySelector(".view"); if (v) hvHead(scr, v) }
  if (home || auto) hvDots(scr);
  if (k === "cam" || k === "gal") { const l = scr.querySelector(".view .gi .sl"); if (l) l.textContent = k === "cam" ? "켜기" : "열기" }
};
const hvPadSide0 = padSide;
padSide = function (d) {
  const c = cur();
  if (!game && curS().v === "settings" && curS().edit) { roll(d); return }   // 01/02 값 고르는 중 = 좌우로도 (오른쪽 = 다음 값)
  if (stack.length > 1 && !game && !sleeping && ["gal", "cam", "photo", "pdf"].includes(c.v)) {
    const auto = hvIsAuto(); if (d > 0 && !auto) { hvPadSide0(d); return }
    if (c.v === "cam" && stack.length === 2 && !c.qr && !c.busy) { if (input()) return; stack = [stack[0]]; side(d); return }
    const sig = () => { const x = cur(); return stack.length + "|" + Object.keys(x).filter(k => ["number", "string", "boolean"].includes(typeof x[k])).map(k => k + "=" + x[k]).join("|") };
    const a = sig(); hvPadSide0(d); if (sig() !== a) return;
    if (auto) { stack = [stack[0]]; side(d) } else esc();
    return;
  }
  hvPadSide0(d);
};
// 1.6.12 폰 알림을 누름 → 그 세션 (/device?sid= · 서비스 워커 글). 목록을 아직 안 받았으면 받은 뒤, 20 초 안에 없으면 그만. 녹음 · 게임 중엔 안 옮김
let hvWant = null;
function hvOpen(sid) { hvWant = sid ? { sid: String(sid), t: Date.now() } : null; hvTry() }
function hvTry() {
  if (!hvWant) return; if (Date.now() - hvWant.t > 20000 || meet || game) { hvWant = null; return }
  if (TABS.some(t => t.k === "muse" && t.sid === hvWant.sid)) { const s = hvWant.sid; hvWant = null; hvGo(s) }
}
if (QS.get("sid")) { hvWant = { sid: QS.get("sid"), t: Date.now() }; try { history.replaceState(null, "", location.pathname) } catch (e) {} }
if ("serviceWorker" in navigator) navigator.serviceWorker.addEventListener("message", e => { if (e.data && e.data.open) hvOpen(e.data.open) });
function hvGo(sid) {
  if (game) return; const i = TABS.findIndex(t => t.k === "muse" && t.sid === sid), h = stack[0]; if (i < 0) return;
  if (sleeping) input(); h.tab = i; h.key = null; h.sel = 0; stack = [h]; draw();
}
const hvDraw1 = draw;
draw = function () { hvAiSync(); hvDraw1(); hdNotify() };
function hdFit() {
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
  if (game || land) {
    hdFit(); requestAnimationFrame(() => { if (game || land) hdFit() });
    return;
  }
  box.style.height = Math.round(BODY.h * k + 64) + "px";
  dev.style.left = ((W - CONTENT_W * k) / 2 - CONTENT_X0 * k) + "px"; dev.style.top = "52px";
};
const hvScreen1 = hvScreen;
hvScreen = function (off) { if (!off && !sleeping && !BOARD.shown && !game && cur().v === "pdf") { esc(); return } hvScreen1(off) };
const hvCancel0 = cancelSend;
cancelSend = function () { const p = pendingSend; hvCancel0(); MUSE.unsent(p) };
function hvSeenTick() {
  if (sleeping || autoOff || !MUSE.here()) return;
  const T = tabNow(), s = T.sid ? find(T.sid) : null;
  if (s && (unseen(s) || stopNew(s))) { seen.add(qkey(s)); leds(); draw() }
}
const HD = { subs: new Set(), snap: null, sig: "", talk: 0, w: -1, lastSid: null, stopAt: {} };
function hdStopping(sid, x) { const a = HD.stopAt[sid]; return !!x.stopping || (x.state === "working" && !!a && Date.now() - a < 60000) }
function hdStop() {
  const T = hdTab(), s = T && T.sid ? find(T.sid) : null;
  if (!s || s.state !== "working" || hdStopping(s.id, s)) { edge(); return false }
  input(); stopSession(s); return true;
}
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
               note: hdStr(x.note), text: hdStr(x.text), ask: hdStr(x.ask), unseen: !!hvUnseen(t.sid),
               since: x.since != null && isFinite(+x.since) ? +x.since : null, stopping: hdStopping(t.sid, x),
               fails: obFailed(x).map(o => ({ mid: hdStr(o.mid), text: hdStr(o.text), why: hdStr(o.why) })) };
    }),
    current: sid,
    prompt: O && r ? { sid, rid: hdStr(r.id), kind: hdStr(r.kind), head: hdStr(O.head), tool: hdStr(r.tool), desc: hdStr(O.desc || r.desc), why: hdStr(r.why), what: Array.isArray(r.what) ? r.what.map(hdStr) : [],
                       options: hdOpts(O).map(o => hdStr(o.t)), descs: hdOpts(O).map(o => hdStr(o.ds)), acts: hdOpts(O).map(o => hdStr(o.act)), danger: !!r.danger, review: !!O.review } : null,
    pending: p ? { sid: hdStr(p.sid), label: hdStr(p.label), until: p.at || 0, stop: !!p.stop } : null,
    talk: HD.talk,
    back: HD.back || null,
    kept: OUTQ.list.length,
    view: hdView(),
    meet: hdMeet(),
    accts: ((data && data.accts) || []).map(a => ({ key: hdStr(a.key), kind: hdStr(a.kind), label: hdStr(a.label), def: !!a.def })),
  };
}
function hdOpts(O) { return O.list.filter(o => o.act !== "again") }      // 「다시 쉽게」 는 기기 화면만 (맨 끝이라 번호는 그대로)
function hdView() {
  const c = stack.find(x => x.v === "pdf");
  return c ? { sid: hdStr(c.sid), path: hdStr(c.path), name: hdStr(c.name), state: c.st, error: hdStr(c.err), page: c.p + 1, pages: c.pages.length } : null;
}
function hdOpen(sid, path) {
  const s = find(hdStr(sid)), p = hdStr(path), f = docFiles(p)[0];
  if (!s || game || !f || f.path !== p) { edge(); return false }
  input(); if (tabNow().sid !== s.id) hvGo(s.id); stack = [stack[0]]; docOpen(s.id, f); return true;
}
function hdMeet() {
  if (meet) return { state: meet.bad ? "bad" : "on", clock: meetClock(), say: meetSay(meet).replace(MEET_END, "기기 가운데를 " + MEET_END) };
  if (MEETS.cut) return { state: "cut", clock: "", say: new Date(MEETS.cut.t0).toTimeString().slice(0, 5) + " 에 시작한 녹음" };
  return null;
}
function hdNotify() {
  const s = hdSnap(), k = JSON.stringify(s);
  if (k === HD.sig) return;
  HD.sig = k; HD.snap = s;
  HD.subs.forEach(f => { try { f(s) } catch (e) { setTimeout(() => { throw e }, 0) } });
}
// 1.6.12 못 보낸 글 · 취소한 글 = 옆 칸 글 칸으로 돌려줌 (why = 까닭, 취소면 "")
function hdBack(p, why) { if (!p.text) return; HD.back = { n: (HD.back ? HD.back.n : 0) + 1, sid: hdStr(p.sid), text: String(p.text), why }; hdNotify() }
function hdTalk() { if (!document.body.classList.contains("chat")) { toast("L1 을 누른 채 말하세요"); return } HD.talk++; hdNotify() }   // 기기만 있는 화면엔 글 칸이 없음 (1.6.4)
function hdSend(text) {
  const t = hdStr(text).trim(), T = hdTab();
  if (!t) { edge(); return { ok: false, error: "empty" } }
  if (!T || !T.sid) { edge(); toast("PC 세션 없음"); return { ok: false, error: "nosession" } }
  return hvTell(T.sid, t);
}
function hdAnswer(sid, rid, i) {
  const s = find(hdStr(sid)), O = s ? MUSE.opts(s) : null, it = O ? O.list[i] : null;
  if (!it || hdStr(s.req.id) !== hdStr(rid)) { edge(); return false }
  if (s.req.danger && (it.act === "allow" || it.act === "always")) { edge(); toast("위험 명령 · 기기에서 1.5초 길게 눌러 허락"); return false }   // 1.5 위험 명령 허락은 기기 화면에서만
  input(); HD.panel = true; try { MUSE.pick(s, it, false, true) } finally { HD.panel = false } return true;   // 옆 칸 답 = from: "panel" (뇌가 위험 허락을 막음)
}
window.HermesDevice = Object.freeze({
  version: 1,
  snapshot() { if (!HD.snap) hdNotify(); return HD.snap },
  subscribe(fn) { if (typeof fn !== "function") return () => {}; HD.subs.add(fn); return () => { HD.subs.delete(fn) } },
  select(id) { if (id) hvGo(hdStr(id)) },
  send: hdSend,
  answer: hdAnswer,
  cancel() { if (!pendingSend) return false; cancelSend(); return true },
  flush() { if (!pendingSend) return false; flushSend(); return true },   // 1.4.18 3 초 막대를 기다리지 않고 지금 (옆 칸 「지금 멈추기」)
  stop: hdStop,
  logo(kind) { return HV_LOGO[kind] || "" },
  files(text) { return docFiles(text).map(f => Object.assign({}, f)) },
  open: hdOpen,
  drop(sid, mid) { obCancel(hdStr(sid), hdStr(mid), true) },           // 1.6.12 못 넣은 말 치우기
  meet(act) {
    if (act === "stay") { edge(); toast("녹음 중 · 1.5초 눌러 끝낸 뒤 나가세요"); act = "show" }
    if (act !== "show") { meetCutGo(act === "go"); if (act !== "go") return }
    else if (meet && cur().v !== "meet") { input(); stack.push({ v: "meet" }); draw() }
    $("p2-devbox").scrollIntoView({ behavior: "smooth", block: "center" });
  },
});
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
  scr.addEventListener("click", e => {                           // 1.4.18 머리줄 왼쪽 「‹」 = 진짜 뒤로 (파일 뷰어면 닫기)
    const h = e.target.closest && e.target.closest(".mh"); if (!h) return;
    if ((e.clientX - h.getBoundingClientRect().left) / kOf() > 52) return;
    if (input()) return; esc();
  });
  scr.addEventListener("pointerup", end); scr.addEventListener("pointercancel", e => { if (g && e.pointerId === g.id) g = null });
})();
addEventListener("resize", () => { layout(); draw() });
addEventListener("keydown", () => { if (!audio) try { audio = new (window.AudioContext || window.webkitAudioContext)(); audio.resume() } catch (e) {} }, true);
layout(); draw(); loadSettings(); loadGames();
if (window.ResizeObserver) new ResizeObserver(() => { const w = $("p2-devbox").clientWidth; if (w !== HD.w) { HD.w = w; layout(); draw() } }).observe($("p2-devbox"));
poll(); setInterval(poll, 2000); setInterval(leds, 2000); setInterval(hvSeenTick, 300);
window.dispatchEvent(new Event("hermesdevice"));

// ── 1.4.25: 자주 쓰는 말 · 회의 중 조용 · 상태판 · 발표 리모컨 ──
function phrItems(s) { return s.req ? [] : [{ t: "자주 쓰는 말 ›", act: "phr", cls: "sub" }] }
function phrOpen(s) { stack.push({ v: "lst", k: "phr", sid: s.id, sel: 0 }); tick(); draw(); phrLoad() }
async function phrLoad() {
  if (DEMO) { if (!PHR.items) PHR.items = ["커밋하고 업데이트까지 해", "사용자 입장에서 검토해 봐", "올려", "더 줄여"].map((t, i) => ({ t, mine: i < 1 })); draw(); return }
  PHR.loading = true;
  try { const r = await fetch("/api/phrases", { cache: "no-store" }); const j = await r.json(); if (j && j.ok) { PHR.items = j.items || []; PHR.busy = !!j.busy } }
  catch (e) { toast("PC 에 못 붙었어요") }
  PHR.loading = false; draw();
  const c = cur(); if (PHR.busy && c.v === "lst" && c.k === "phr") { clearTimeout(phrLoad.t); phrLoad.t = setTimeout(phrLoad, 2500) }
}
async function phrEdit(body, done) {
  if (DEMO) {
    const L = PHR.items || [];
    PHR.items = body.add ? [{ t: body.add, mine: true }].concat(L.filter(x => x.t !== body.add)) : L.filter(x => x.t !== body.del);
    toast(done); draw(); return;
  }
  try {
    const r = await fetch("/api/phrases", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }); const j = await r.json();
    if (!j.ok) throw j.error; PHR.items = j.items || []; tick(); toast(done);
  } catch (e) { sendFail(); toast(typeof e === "string" && e ? e : "PC 에 못 붙었어요") }
  draw();
}
function phrDel(c) {
  const x = (PHR.items || [])[c.sel || 0]; if (!x) { edge(); return }
  if (c.del !== x.t) { c.del = x.t; tick(); draw(); return }
  c.del = null; phrEdit({ del: x.t }, x.mine ? "뺐어요" : "추천에서 숨김");
}
function phrSend(c, t) { stack.pop(); queueSend({ tell: true, sid: c.sid, text: t, stay: true, msg: "보냄 · " + t }) }
function lstSpec(c) {
  if (c.k === "phr") {
    const s = find(c.sid), L = PHR.items || [];
    const rows = L.map(x => ({ l: x.t, v: c.del === x.t ? "한 번 더 = 빼기" : x.mine ? "" : "추천", act: () => phrSend(c, x.t) }));
    if (PHR.last && !L.some(x => x.t === PHR.last)) rows.push({ l: "＋ 방금 보낸 말 넣기", v: "", act: () => phrEdit({ add: PHR.last }, "넣었어요") });
    if (!rows.length) rows.push({ l: PHR.loading || PHR.busy ? "불러오는 중…" : "아직 없어요 · 웹 설정에서 더해요", v: "", act: none });
    return { sub: s ? s.title : "", title: "자주 쓰는 말", rows, hint: [["가운데", "보내기"], ["오른쪽", "빼기"], ["Esc", "뒤로"]] };
  }
  if (c.k === "calls") {                               // 1.6.26 숨긴 통화 상대: 두 번 눌러 다시 보이기
    const L = callsHid();
    return { sub: "설정", title: "숨긴 통화 상대", info: [["", L.length ? "숨긴 사람 통화는 기기에 안 나와요 (녹음 파일은 PC 에 그대로)" : "숨긴 사람이 없어요"]],
             rows: L.map(n => ({ l: n, v: c.del === n ? "한 번 더 = 다시 보이기" : "다시 보이기", act: () => { if (c.del !== n) { c.del = n; tick(); draw(); return } c.del = null; callHide(n, false) } })) };
  }
  if (c.k === "meetcut") {                             // 1.6.3 화면이 닫혀 끊긴 녹음
    const m = MEETS.cut;
    return { sub: m ? new Date(m.t0).toTimeString().slice(0, 5) + " 시작 · " + mmDur((Date.now() - m.at) / 1000) + " 전에 끊김" : "", title: "녹음이 끊겼어요",
             rows: [{ l: "이어서 녹음", v: "", act: () => meetCutGo(true) }, { l: "여기까지로 끝내기", v: "", act: () => meetCutGo(false) }] };
  }
  if (c.k === "quiet") {
    const L = c.items || [], hm = t => { const d = new Date(t); return String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0") };
    const rows = L.map(x => ({ l: x.title, v: x.what + " · " + hm(x.at), act: () => { stack.pop(); if (find(x.id)) openSession(x.id); tick(); draw() } }));
    rows.push({ l: "닫기", v: "", act: () => { stack.pop(); tick(); draw() } });
    return { sub: L.length + "건", title: "회의 중 온 알림", rows };
  }
  if (c.k === "outbox") {                              // 1.5 아직 안 들어간 말 · 못 보낸 말: 고르고 길게 = 취소
    const s = find(c.sid), rows = obRows(c);
    if (!rows.length) rows.push({ l: "보낼 말 없음", v: "" });
    const on = rows[c.sel || 0];
    return { sub: s ? s.title : "", title: "보낼 말", info: on && on.why ? [["", on.why]] : [], rows, hint: [["위아래", "고르기"], ["길게", on && on.why ? "지우기" : "취소"], ["왼쪽", "뒤로"]] };
  }
  if (c.k === "cut") {                                 // 1.5 일하는 중 끼어들기
    const s = find(c.sid), go = cut => () => { stack.pop(); if (!find(c.sid)) { saidGone(); return }
      MUSE.sent(); queueSend({ tell: true, cut, sid: c.sid, text: c.text, stay: true, said: true, msg: (cut ? "멈추고 먼저 · " : "보냄 · ") + c.text }) };
    return { sub: (s ? s.title + " · " : "") + "일하는 중", title: "언제 넣을까", info: [["", c.text]],
             rows: [{ l: "대기열에", v: "차례 끝나면", act: go(false) }, { l: "멈추고 먼저", v: "지금 차례 멈춤", act: go(true) }],
             hint: [["위아래", "고르기"], ["가운데", "보내기"], ["왼쪽", "취소"]] };
  }
  return { title: "", rows: [] };
}
function quiet(id, title, what) {                    // 회의 녹음 중이면 소리 · 화면 깨우기 없이 모아 둠, 진동은 30 초에 한 번 짧게
  if (!meet) return false;
  QUIET.list.push({ id, title: title || "세션", what, at: Date.now() }); if (QUIET.list.length > 30) QUIET.list.shift();
  if (Date.now() - QUIET.vib > QUIET_VIB_MS) { QUIET.vib = Date.now(); hap("tick") }
  return true;
}
function quietShow() {
  if (!QUIET.list.length) return;
  const items = QUIET.list.slice().reverse(); QUIET.list = [];
  stack = [stack[0]]; stack.push({ v: "lst", k: "quiet", sel: 0, items });
}
function boardOn() {
  if (game || meet || cur().v === "voice") return false;
  if (BOARD.manual) return true;
  return S.board !== false && !!devStat.charging && (sleeping || (stack.length === 1 && Date.now() - lastInput > BOARD_IDLE_MS));
}
// 01/02 잠금 화면 (아이폰식): 상태 줄 · 날짜 · 시계 · 아래 두 줄 카드. 충전 중 화면 (all) = 같은 모양에 카드만 모든 세션
function lockCards(all) {                            // 묶음 안 = 탭 줄 순서
  const L = TABS.filter(t => t.sid).map(t => find(t.sid)).filter(Boolean), pick = (k, f) => L.filter(f).map(s => [k, s]);
  const ask = pick("물음", s => s.state === "question" && (all ? !(s.req && MUSE.isSent(s.req)) : unseen(s))), ans = pick("새 답", s => s.state === "done" && unseen(s));
  return ask.concat(ans, pick("멈춤", s => all ? s.state === "stalled" : stopNew(s)), all ? pick("일하는 중", s => s.state === "working") : []);
}
function lockText(s) {
  const r = s.req, q = r && r.questions && r.questions[0] && r.questions[0].q, note = String(s.note || "").replace(/^\s*▸\s*요약\s*[:：]\s*/, "");
  if (s.state === "question") return r && r.kind === "perm" ? "허락 요청: " + (r.desc || r.tool || "도구 쓰기") : q || note || "질문 있음";
  if (s.state === "done") return MUSE.line(s.text) || note || "다 됨";
  return line2(s);
}
function lockEl(all) {
  const d = new Date(), lk = el("div", "lock" + (all ? " all" : Date.now() - sleepAt >= LOCK_DIM_MS ? " dim" : "")), st = el("div", "hvsb lks"), R = statIcons(), nb = R.querySelector(".nb"), W = lockCards(all);
  if (nb) { if (nb.dataset.brain === "off") nb.lastChild.data = "PC 끊김"; st.appendChild(nb) }
  if (meet) { const m = el("span", "lrec"); m.appendChild(el("i")); const t = el("span", null, "녹음 " + meetClock()); t.id = "meetLock"; m.appendChild(t); st.appendChild(m) }
  st.appendChild(R); lk.appendChild(st);
  lk.appendChild(el("div", "ldate", (d.getMonth() + 1) + "월 " + d.getDate() + "일 " + "일월화수목금토"[d.getDay()] + "요일"));
  const ck = el("div", "lclock"); ck.appendChild(el("span", null, String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0"))); lk.appendChild(ck);
  const box = el("div", "lcards"); box.appendChild(el("div", "lmore")); box.dataset.n = W.length; lk.appendChild(box);
  W.slice(0, all ? 4 : 3).forEach(([k, s]) => {
    const c = el("div", "lc"), t = el("div", "lt"); t.appendChild(sesDot(s)); t.appendChild(el("em", k === "물음" ? "q" : null, k)); t.appendChild(el("b", null, s.title || "세션")); c.appendChild(t); c.appendChild(el("p", null, lockText(s))); box.appendChild(c) });
  return lk;
}
function lockFit(lk) {                               // 글자 크게 · 가로: 시계 = 폭에 맞춤, 카드 = 시계에 안 닿는 만큼만 (나머지는 「외 N」)
  const ck = lk.querySelector(".lclock"), box = lk.querySelector(".lcards"), more = box.firstChild, w = lk.offsetWidth - 16;
  const cw = ck.firstChild.offsetWidth; if (cw > w) ck.style.fontSize = Math.floor(108 * w / cw) + "px";
  const say = () => { const n = +box.dataset.n - (box.children.length - 1); more.textContent = n ? "외 " + n : ""; more.style.display = n ? "" : "none" };
  const mt = lk.querySelector("#meetLock"); if (mt && mt.parentNode.getBoundingClientRect().right > lk.querySelector(".dst").getBoundingClientRect().left - 6) { mt.dataset.short = 1; mt.textContent = meetClock() }   // 안 들어가면 시계만
  say(); while (box.children.length > 1 && box.offsetTop < ck.offsetTop + ck.offsetHeight) { box.lastChild.remove(); say() }
}
function ptOpen() { stack.push({ v: "pt", n: 0, app: "", err: "", flash: "" }); tick(); draw() }
function ptDraw(c, view, hint) {
  const w = el("div", "ptv");
  w.appendChild(el("div", "ptt", "발표 리모컨"));
  const k = el("div", "ptk");
  [["prev", "‹", "이전"], ["next", "›", "다음"]].forEach(([id, a, t]) => { const x = el("div", c.flash === id ? "on" : ""); x.appendChild(el("b", null, a)); x.appendChild(el("span", null, t)); k.appendChild(x) });
  w.appendChild(k);
  w.appendChild(el("div", "ptn" + (c.err ? " pte" : ""), c.err || (c.app ? "보냄 " + c.n + " · " + c.app : "PC 에서 발표 화면을 맨 앞에 두세요")));
  view.appendChild(w);
  hint(["왼 · 위", "이전"], ["오른 · 아래 · 가운데", "다음"], ["Esc", "뒤로"]);
}
async function ptKey(c, key) {
  hap("click"); c.flash = key; clearTimeout(ptKey.t); ptKey.t = setTimeout(() => { c.flash = ""; if (cur() === c) draw() }, 350);
  if (DEMO) { c.n++; c.app = "보기용 · 진짜로는 안 감"; c.err = ""; draw(); return }
  draw();
  try {
    const r = await fetch("/api/pc/key", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ key }) }); const j = await r.json();
    if (j.ok) { c.n++; c.app = j.app || "PC"; c.err = "" } else { edge(); c.err = j.error || "PC 가 안 받았어요" }
  } catch (e) { edge(); c.err = "PC 에 못 붙었어요" }
  if (cur() === c) draw();
}
// ── 1.6 텔레 · 메일 (받은 말) · 보낼 준비 (답장) · 세션에 넘기기 · 연결 표시 ──
// 넘기기 = 고르기 → 세션 고르기 → L1 한마디 (안 해도 됨) → 「넘기기」 0.7 초 길게. 받은 말 · 녹음 · 사진 모두 같은 화면 (handOpen)
function msgOn() { const m = data && data.msgs; return m && Array.isArray(m.on) ? m.on.filter(x => MSGT[x]) : [] }
function msgNew(k) { const m = data && data.msgs; return m && m.new ? Math.max(0, +m.new[k] || 0) : 0 }
function srcName(k) { return MSGT[k] ? MSGT[k].n : String(k || "") }
function draftsOf(src, sid) { const L = data && Array.isArray(data.drafts) ? data.drafts : []; return L.filter(d => d && d.id && (!src || d.src === src) && (!sid || d.sid === sid)) }
function msgHere() { return stack.length === 1 && cur().v === "home" && !!MSGT[tabNow().k] }
function xHere(c) { return c.v === "msg" || c.v === "hand" || c.v === "dsend" }
function line1(t) { return String(t || "").split("\n").map(x => x.trim()).find(Boolean) || "" }
function atText(t) {
  const d = new Date(+t > 1e12 ? +t : +t * 1000); if (!+t || isNaN(d)) return "";
  const p = n => String(n).padStart(2, "0"), n = new Date();
  return d.toDateString() === n.toDateString() ? p(d.getHours()) + ":" + p(d.getMinutes()) : (d.getMonth() + 1) + "/" + d.getDate();
}
function sessState(s) { return !s ? "" : s.state === "question" ? "물음" : s.state === "working" ? "일하는 중" : s.state === "stalled" ? "멈춤" : s.state === "done" ? "끝남" : "" }
// 받은 말 목록: 뇌 msgs.v 가 바뀌면 다시 받음 (없는 뇌 = 404 → 한 줄 안내)
async function msgLoad(k, force) {
  const v = data && data.msgs ? data.msgs.v : null;
  if (MSG.busy[k] || (!force && MSG.list[k] && MSG.v[k] === v) || (!force && MSG.err[k] && MSG.v[k] === v)) return;
  MSG.busy[k] = true; MSG.v[k] = v;
  try {
    const r = await fetch("/api/msgs?src=" + encodeURIComponent(k) + "&n=30", { cache: "no-store" });
    if (r.status === 404) { MSG.err[k] = "PC 판이 낮아 받은 말을 못 줘요"; MSG.list[k] = MSG.list[k] || null }
    else if (!r.ok) { MSG.err[k] = "못 불러왔어요 (" + r.status + ")" }
    else { const L = await r.json(); MSG.list[k] = Array.isArray(L) ? L.filter(m => m && m.id) : []; MSG.err[k] = "" }
  } catch (e) { MSG.err[k] = "PC 에 못 닿았어요"; MSG.v[k] = null }
  MSG.busy[k] = false;
  if ((msgHere() && tabNow().k === k) || (cur().v === "msg" && cur().k === k)) draw();
}
function msgFind(k, id) { return (MSG.list[k] || []).find(m => m.id === id) || null }
function msgPicked(k) { return [...MSG.pick].filter(([, src]) => src === k).map(([id]) => id) }
function msgPick(m) {
  const st = msgHere() && tabNow().k === m.src ? msgSt(m.src) : null, had = msgPicked(m.src).length > 0;
  msgPick1(m);
  const has = msgPicked(m.src).length > 0; if (st && had !== has) st.sel = Math.max(0, st.sel + (has ? 1 : -1));   // 넘기기 줄이 생기거나 빠져도 고른 줄 그대로
  draw();
}
function msgPick1(m) {
  if (MSG.pick.has(m.id)) { MSG.pick.delete(m.id); tick(); toast("뺌") }
  else { if (MSG.pick.size >= 20) { edge(); toast("20 개까지"); return } MSG.pick.set(m.id, m.src); tick(); toast("같이 넘기기 " + msgPicked(m.src).length + " 개") }
}
function msgOpen(k, m) {
  stack.push({ v: "msg", k, id: m.id, sel: 0, scroll: 0 }); tick();
  if (m.new) {
    m.new = false; if (data && data.msgs && data.msgs.new && data.msgs.new[k] > 0) { data.msgs.new[k]--; MSG.sum = Math.max(0, (MSG.sum || 1) - 1) }
    fetch("/api/msgs/seen", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ids: [m.id] }), signal: AbortSignal.timeout(10000) }).catch(() => {});
  }
  draw();
}
// 1.6.1 연결 전 칸: 웹앱의 그 연결 시트를 바로 엶 (/#tg · /#mail, 시트를 닫으면 이 화면으로 돌아옴)
function msgLink(k) {
  if (DEMO) { toast("보기용 화면이에요"); return }
  if (meet) { edge(); toast("녹음을 끝내고 열어 주세요"); return }
  tick(); location.href = "/#" + k;
}
function msgRows(k) {
  if (!msgOn().includes(k)) return [{ l: "연결 화면 열기", l2: k === "tg" ? "로그인하면 받은 말이 여기에 와요" : "붙이면 새 메일이 여기에 와요", v: "›", act: () => msgLink(k) }];
  const L = MSG.list[k] || [], P = msgPicked(k), rows = [];
  draftsOf(k).forEach(d => rows.push({ l: "보낼 준비 · " + String(d.to_label || ""), l2: line1(d.text), v: atText(d.at), cls: "dr", act: () => dOpen(d.id) }));
  if (P.length) rows.push({ l: P.length + " 개 세션에 넘기기", v: "›", cls: "hand", act: () => handOpen("msgs", P, srcName(k) + " " + P.length + " 개"),
                            hold: () => { P.forEach(id => MSG.pick.delete(id)); tick(); toast("고른 것 풀었어요"); draw() } });
  L.forEach(m => { const pk = MSG.pick.has(m.id);
    rows.push({ l: (pk ? "✓ " : "") + [m.chat, m.from].filter(Boolean).join(" · "), l2: (m.subject ? m.subject + " · " : "") + line1(m.text), v: atText(m.at),
                cls: (m.new ? "new" : "") + (pk ? " pk" : ""), act: () => msgOpen(k, m), hold: () => msgPick(m) }) });
  if (!L.length) rows.push({ l: MSG.err[k] || (MSG.busy[k] || !MSG.list[k] ? "불러오는 중…" : "받은 말 없음"), cls: "none" });
  return rows;
}
function msgSt(k) { return (MSG.st = MSG.st || {})[k] || (MSG.st[k] = { sel: 0 }) }
function msgsView(k, c, view, hint) {
  if (!msgOn().includes(k)) {
    xDraw(msgSt(k), view, { title: srcName(k), sub: "연결 전", rows: msgRows(k) });
    hint(["가운데", "연결 화면"], ["좌우", "앱"]); return;
  }
  msgLoad(k);
  const st = msgSt(k), rows = msgRows(k), n = (MSG.list[k] || []).length;
  xDraw(st, view, { title: srcName(k), sub: msgNew(k) ? "새 " + msgNew(k) : n ? n + " 건" : "", rows });
  hint(["가운데", "열기"], ["길게", "고르기"], ["좌우", "앱"]);
}
function msgRoll(d) { const st = msgSt(tabNow().k), n = msgRows(tabNow().k).length, s2 = Math.max(0, Math.min(n - 1, st.sel + d)); if (s2 === st.sel) { edge(); return } st.sel = s2; tick(); draw() }
function msgClick() { const k = tabNow().k, r = msgRows(k)[msgSt(k).sel]; if (r && r.act) r.act(); else edge() }
function msgHold() { const k = tabNow().k, r = msgRows(k)[msgSt(k).sel]; if (r && r.hold) r.hold(); else edge() }
// 한 화면 그리기 (받은 말 칸 · 받은 말 · 넘기기 · 보낼 준비): 머리 + (본문) + 줄. 줄 = {l, l2, v, cls, act, hold, hc:{ms, red, fn}}
function xDraw(c, view, sp) {
  const sh = el("div", "sh xsh");
  if (sp.sub) sh.appendChild(el("div", "st done", sp.sub)); if (sp.title) sh.appendChild(el("div", "tt", sp.title));
  (sp.info || []).forEach(([k, v]) => { const r = el("div", "xin"); if (k) r.appendChild(el("b", null, k)); r.appendChild(el("span", null, v)); sh.appendChild(r) });
  if (sp.err) sh.appendChild(el("div", "xerr", sp.err));
  view.appendChild(sh);
  const rows = sp.rows || [], ops = el("div", "ops xops" + (sp.body != null ? " xbot" : ""));
  c.sel = Math.max(0, Math.min(c.sel || 0, rows.length - 1));
  rows.forEach((r, i) => {
    const o = el("div", "op set xr " + (r.cls || "") + (i === c.sel ? " sel" : "") + (r.hc ? " hcr" + (r.hc.red ? " red" : "") : "")), a = el("div", "xa");
    a.appendChild(el("span", "sl", r.l)); if (r.v) a.appendChild(el("span", "sv", r.v)); o.appendChild(a);
    if (r.l2) o.appendChild(el("div", "x2", r.l2));
    xhBar(o, c, i);
    if (r.hc) o.onpointerdown = e => { if (sleeping) return; e.preventDefault(); if (input()) return; c.sel = i; xhStart(true) };
    else if (r.act || r.hold) {
      let t = null, long = false;
      o.onpointerdown = () => { if (sleeping || !r.hold) return; long = false; clearTimeout(t); t = setTimeout(() => { long = true; if (input()) return; c.sel = i; r.hold() }, 600);
        const up = () => { clearTimeout(t); removeEventListener("pointerup", up, true); removeEventListener("pointercancel", up, true) }; addEventListener("pointerup", up, true); addEventListener("pointercancel", up, true) };
      o.onclick = () => { if (long) return; if (input()) return; c.sel = i; tick(); if (r.act) r.act(); else draw() };
    }
    ops.appendChild(o);
  });
  if (sp.body != null) {
    view.appendChild(ops);
    const bd = el("div", "xbody"), inn = el("div", "in", sp.body); bd.appendChild(inn); bd.style.top = sh.offsetHeight + "px"; bd.style.bottom = ops.offsetHeight + "px"; view.appendChild(bd);
    c.scroll = Math.max(0, Math.min(c.scroll || 0, bd.scrollHeight - bd.clientHeight)); bd.scrollTop = c.scroll; c.room = bd.scrollHeight - bd.clientHeight;
  } else { view.appendChild(ops); ops.style.top = sh.offsetHeight + "px"; keepSel(ops, ops.querySelector(".op.sel"), 6) }
}
function xSpec(c) {
  if (c.v === "msg") {
    const m = msgFind(c.k, c.id); if (!m) return { title: "받은 말", rows: [{ l: "목록에서 빠졌어요", act: () => { stack.pop(); tick(); draw() } }] };
    const others = msgPicked(c.k).filter(id => id !== m.id), pk = MSG.pick.has(m.id), ids = others.concat([m.id]);
    const info = [["", [m.chat, m.from].filter(Boolean).join(" · ") + " · " + atText(m.at)]];
    if (m.subject) info.push(["제목 ", m.subject]);
    if ((m.files || []).length) info.push(["첨부 ", m.files.map(f => f.name).join(", ")]);
    return { sub: srcName(c.k), title: "", info, body: String(m.text || ""), rows: [
      { l: "세션에 넘기기" + (others.length ? " · 고른 것 " + ids.length + " 개" : ""), v: "›", act: () => handOpen("msgs", ids, srcName(c.k) + " " + ids.length + " 개") },
      { l: pk ? "☑ 같이 넘기기에 넣음" : "☐ 같이 넘기기에 넣기", cls: "sub", act: () => msgPick(m) }] };
  }
  if (c.v === "hand") {
    if (c.busy) return { sub: c.label, title: "넘기는 중", rows: [{ l: c.busy, cls: "none" }] };
    if (c.step === "go") {
      const s = find(c.sid);
      return { sub: c.label, title: "넘기기", info: [["세션 ", s ? s.title : "(목록에서 빠짐)"], ["한마디 ", c.note || "L1 = 한마디 붙이기 (안 해도 됨)"]], rows: [
        { l: "넘기기", v: "길게", cls: "go", hc: { ms: HC_MS, fn: () => handGo(c) } }]
        .concat(c.note ? [{ l: "한마디 지우기", cls: "sub", act: () => { c.note = ""; tick(); draw() } }] : [],
                [{ l: "세션 다시 고르기", cls: "sub", act: () => { c.step = "sess"; c.sel = Math.max(0, handSess().findIndex(x => x.id === c.sid)); tick(); draw() } }]) };
    }
    const L = handSess();
    return { sub: c.label, title: "어느 세션에 넘길까", info: c.note ? [["한마디 ", c.note]] : [],
             rows: L.length ? L.map(s => ({ l: s.title, v: sessState(s), act: () => { c.sid = s.id; c.step = "go"; c.sel = 0; tick(); draw() } })) : [{ l: "세션 없음", cls: "none" }] };
  }
  if (c.v === "dsend") {
    const d = draftsOf().find(x => x.id === c.id);
    if (!d) return { title: "보낼 준비", rows: [{ l: "이미 처리됐어요", act: () => { stack.pop(); tick(); draw() } }] };
    const s = find(d.sid), info = [["받는 사람 ", String(d.to_label || "")]]; if (d.subject) info.push(["제목 ", d.subject]);
    return { sub: srcName(d.src) + (s ? " · " + s.title : ""), title: "보낼 준비", info, err: c.err, body: String(d.text || ""),
             rows: c.busy ? [{ l: c.busy, cls: "none" }] : [
               { l: "보내기", v: "1.5초 길게", hc: { ms: HC_RED_MS, red: true, fn: () => dSend(c, d) } },
               { l: "버리기", v: "길게", cls: "sub", hc: { ms: HC_MS, fn: () => dDrop(c, d) } }] };
  }
  return { rows: [] };
}
function xView(c, view, hint) {
  xDraw(c, view, xSpec(c));
  if (c.v === "hand") { if (c.step === "go") hint(["길게", "넘기기"], ["음성", "한마디"], ["Esc", "세션"]); else hint(["가운데", "세션"], ["음성", "한마디"], ["Esc", "취소"]) }
  else if (c.v === "dsend") hint(["길게", "1.5초 = 보내기"], ["Esc", "뒤로"]);
  else hint(["가운데", "정함"], ["길게", "고르기"], ["Esc", "뒤로"]);
}
function msgDraw(c, view, hint) { msgLoad(c.k); xView(c, view, hint) }
function handDraw(c, view, hint) { xView(c, view, hint) }
function dsDraw(c, view, hint) { xView(c, view, hint) }
function xRoll(c, d) {
  const n = (xSpec(c).rows || []).length;
  if (c.room > 0) {                                    // 본문이 길면: 아래 = 본문 먼저 내림 · 위 = 줄 먼저 올림
    if (d > 0 && (c.scroll || 0) < c.room) { c.scroll = Math.min(c.room, (c.scroll || 0) + 90); tick(); draw(); return }
    if (d < 0 && (c.sel || 0) === 0 && (c.scroll || 0) > 0) { c.scroll = Math.max(0, c.scroll - 90); tick(); draw(); return }
  }
  const s2 = Math.max(0, Math.min(n - 1, (c.sel || 0) + d)); if (s2 === (c.sel || 0)) { edge(); return } c.sel = s2; tick(); draw();
}
function xClick(c) {
  const r = (xSpec(c).rows || [])[c.sel || 0]; if (!r) { edge(); return }
  if (r.hc) { edge(); toast(r.hc.red ? "1.5초 눌러야 해요" : "길게 눌러야 해요"); return }
  if (r.act) r.act(); else edge();
}
// 길게 눌러 확정 (세션 칸 밖): 0.7 초 · 빨강 1.5 초, 막대는 세션 칸과 같은 모양
// 1.6.20 길게 줄이 목록이 아닌 화면도: 회의 녹음 끝내기 (빨강 1.5 초) · 사진 한 장을 보낼 세션 (0.7 초, 「더 보기」 · QR 글은 짧게 그대로)
function xhRow(c, i) {
  if (xHere(c)) return (xSpec(c).rows || [])[i];
  if (c.v === "meet" && meet) return { l: "meet", hc: { ms: HC_RED_MS, red: true, fn: () => { if (cur() === c) stack.pop(); meetStop() } } };
  const it = c.v === "gsend" && !c.qr && !c.sending && sessItems(c)[i];
  return it && it.sid && !sessAsks(it.sid) ? { l: it.sid, hc: { ms: HC_MS, fn: () => photoSendSess(c, it) } } : null;
}
function xhBar(o, c, i) {
  const h = XH.on; if (!h || h.c !== c || h.i !== i) return;
  const hb = el("div", "hvhb"); hb.style.animationDuration = h.ms + "ms"; hb.style.animationDelay = -(Date.now() - h.t0) + "ms"; o.appendChild(hb); o.classList.add("hc");
}
function xhStart(touch) {
  const c = cur(); if (sleeping || BOARD.shown || game || XH.on) return false;
  const r = xhRow(c, c.sel || 0); if (!r || !r.hc) return false;
  lastInput = Date.now(); XH.on = { c, i: c.sel || 0, l: r.l, t0: Date.now(), ms: r.hc.ms, red: !!r.hc.red, tm: setTimeout(xhDone, r.hc.ms) };
  if (touch) { const up = () => { removeEventListener("pointerup", up, true); removeEventListener("pointercancel", up, true); hcEnd() }; addEventListener("pointerup", up, true); addEventListener("pointercancel", up, true) }
  toastT = null; toastK = 0; hap("tick"); draw(); return true;
}
function xhEnd() { const h = XH.on; if (!h) return false; clearTimeout(h.tm); XH.on = null; edge(); toast(h.red ? "1.5초 눌러야 해요" : "길게 눌러야 해요"); draw(); return true }
function xhDone() {
  const h = XH.on; XH.on = null; if (!h || cur() !== h.c) { draw(); return }
  const r = xhRow(h.c, h.i); if (!r || !r.hc || r.l !== h.l) { edge(); toast("화면이 바뀌었어요"); draw(); return }
  hap("confirm", 1, "hold"); r.hc.fn();
}
// 넘기기 화면 (받은 말 · 녹음 · 사진 공통)
function handSess() { const A = all(); return A.filter(s => s.state !== "done").concat(A.filter(s => s.state === "done")) }
function handOpen(kind, ids, label, note) {
  ids = [...new Set(ids)].slice(0, 20); if (!ids.length) { edge(); toast("고른 것 없음"); return }
  const L = handSess(), here = stack.map(x => x.v === "read" ? x.id : null).filter(Boolean).pop() || (MUSE.here() ? tabNow().sid : null);
  stack.push({ v: "hand", kind, ids, label: label || ids.length + " 개", note: note || "", step: "sess", sid: null, sel: Math.max(0, L.findIndex(s => s.id === here)) });
  tick(); draw();
}
function handGo(c) {
  const s = find(c.sid); if (!s) { edge(); toast("세션이 목록에서 빠짐"); c.step = "sess"; draw(); return }
  if (c.kind === "gal") { galHand(c, s); return }
  const ids = c.ids.slice(), kind = c.kind, body = { ids, sid: s.id }; if (c.note) body.text = c.note;
  const path = kind === "msgs" ? "/api/msgs/hand" : "/api/recs/hand";
  const done = () => { if (kind === "msgs") ids.forEach(id => MSG.pick.delete(id)); else ids.forEach(id => RPICK.delete(id)); draw() };
  stack = [stack[0]];
  queueSend({ hand: { path, body, done }, sid: s.id, stay: true, now: true, msg: "넘김 · " + s.title });
}
// 사진: 먼저 뇌에 저장만 (/api/photo, sid 없음 → id) → /api/gal/hand. 옛 뇌 (sid 없으면 400) = 한 장씩 그 세션에
async function galHand(c, s) {
  const P = c.ids.map(galFind).filter(Boolean); if (!P.length) { edge(); toast("사진이 없어요"); return }
  c.busy = "사진 올리는 중 0/" + P.length; draw();
  try {
    for (let i = 0; i < P.length; i++) {
      const ph = P[i]; c.busy = "사진 올리는 중 " + (i + 1) + "/" + P.length; if (cur() === c) draw();
      if (ph.bid) continue;
      const r = await fetch("/api/photo", { method: "POST", headers: { "Content-Type": "image/jpeg" }, body: ph.blob, signal: AbortSignal.timeout(30000) });
      const j = await r.json().catch(() => ({}));
      if (r.status === 400 && i === 0 && !j.id) return galHandOld(c, s, P);
      if (!r.ok || !j.ok || !j.id) throw new Error(j.error || "못 올렸어요");
      ph.bid = String(j.id); galStore(ph);
    }
  } catch (e) { c.busy = ""; sendFail(); toast(photoErr(e)); draw(); return }
  c.busy = "";
  const body = { ids: P.map(ph => ph.bid), sid: s.id }; if (c.note) body.text = c.note;
  stack = [stack[0]]; galView(); const g = cur(); if (g.v === "gal") g.multi = null;
  queueSend({ hand: { path: "/api/gal/hand", body, done: () => P.forEach(ph => markSent(ph, s.title)) }, sid: s.id, stay: true, now: true, msg: "넘김 · 사진 " + P.length + " 장 → " + s.title });
}
async function galHandOld(c, s, P) {
  try {
    for (let i = 0; i < P.length; i++) {
      c.busy = "사진 보내는 중 " + (i + 1) + "/" + P.length; if (cur() === c) draw();
      await photoPost("sid=" + encodeURIComponent(s.id) + (i === 0 && c.note ? "&note=" + encodeURIComponent(c.note) : ""), P[i].blob); markSent(P[i], s.title);
    }
  } catch (e) { c.busy = ""; sendFail(); toast(photoErr(e)); draw(); return }
  c.busy = ""; stack = [stack[0]]; galView(); const g = cur(); if (g.v === "gal") g.multi = null;
  beep([880, 1175], 0.06, 0.14); hap("tick"); toast("넘김 · 사진 " + P.length + " 장 → " + s.title); setTimeout(poll, 300);
}
// 녹음 고르기 (같이 넘기기)
function recPicked() { return [...RPICK].filter(id => { const c = findRec(id); return c && c.status === "ready" }) }
function recPick(id) { id = String(id); if (RPICK.has(id)) { RPICK.delete(id); tick(); toast("뺌") } else { RPICK.add(id); tick(); toast("같이 넘기기 " + recPicked().length + " 개") } draw() }
// 보낼 준비 (답장): 보내기 = 1.5 초 빨간 막대 · 버리기 = 0.7 초. 실패 = 한 줄
function dOpen(id) { stack.push({ v: "dsend", id, sel: 0, err: "", scroll: 0 }); tick(); draw() }
const DS_ERR = { 403: "여기선 못 보내요", 404: "없는 답장이에요", 409: "연결이 꺼졌거나 보내는 중", 502: "보내기 실패" };
function recName(c) { return c.title || c.who || [kTime(c.at, "메일"), c.dur ? mmss(c.dur) : ""].filter(Boolean).join(" · ") || c.kind || "녹음" }
function dGone(id) { if (data && Array.isArray(data.drafts)) data.drafts = data.drafts.filter(x => x.id !== id) }
async function dPost(path, b) {
  const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b), signal: AbortSignal.timeout(20000) });
  const j = await r.json().catch(() => ({})); return { st: r.status, j };
}
async function dSend(c, d) {
  if (c.busy) return; c.busy = "보내는 중…"; c.err = ""; draw();
  const body = { id: d.id, cid: newId() };
  try {
    const { st, j } = await dPost("/api/drafts/send", body);
    c.busy = "";
    if (j.ok) { dGone(d.id); beep([880, 1175], 0.06, 0.14); hap("tick"); if (cur() === c) stack.pop(); toast("보냄 · " + String(d.to_label || "")); setTimeout(poll, 300); draw(); return }
    c.err = String(j.error || DS_ERR[st] || "못 보냈어요 (" + st + ")"); sendFail();
  } catch (e) { c.busy = ""; c.err = "PC 에 못 닿았어요 · 다시 길게"; sendFail() }
  draw();
}
async function dDrop(c, d) {
  if (c.busy) return; c.busy = "버리는 중…"; c.err = ""; draw();
  try {
    const { st, j } = await dPost("/api/drafts/drop", { id: d.id }); c.busy = "";
    if (j.ok) { dGone(d.id); tick(); if (cur() === c) stack.pop(); toast("버림"); setTimeout(poll, 300); draw(); return }
    c.err = st === 404 && !j.error ? "PC 판이 낮아 답장을 못 버려요" : String(j.error || "못 버렸어요 (" + st + ")"); edge();
  } catch (e) { c.busy = ""; c.err = "PC 에 못 닿았어요"; edge() }
  draw();
}
// poll 마다: 새 받은 말 = 진동 한 번 (여러 개라도) · 새 보낼 준비 = 그 세션 채널 진동
function msgTrack(d) {
  if (DEMO) return;
  const m = d.msgs, on = m && Array.isArray(m.on) ? m.on.filter(x => MSGT[x]) : [];
  const sum = on.reduce((a, k) => a + Math.max(0, +(m.new && m.new[k]) || 0), 0);
  if (MSG.sum != null && sum > MSG.sum && S.alerts !== "off") {
    const ks = on.filter(k => (+(m.new && m.new[k]) || 0) > 0).map(srcName).join(" · ");
    if (!quiet(null, ks, "새 말")) { hap("double", 1, "msg"); beep([660, 990], 0.07, 0.14); wakeScreen(); toast("새 말 · " + ks) }
  }
  MSG.sum = sum;
  if (m && m.v !== MSG.mv) { MSG.mv = m.v; on.forEach(k => { if (MSG.v[k] !== m.v && !MSG.busy[k] && (msgHere() && tabNow().k === k || (cur().v === "msg" && cur().k === k))) setTimeout(() => msgLoad(k), 0) }) }
  const L = Array.isArray(d.drafts) ? d.drafts.filter(x => x && x.id) : [];
  if (DRS.ids) {
    const nw = L.filter(x => !DRS.ids.has(x.id));
    if (nw.length && S.alerts !== "off") { const x = nw[0], s = (d.sessions || []).find(y => y.id === x.sid);
      if (!quiet(x.sid, s ? s.title : "보낼 준비", "보낼 준비")) { chHap(s, "ask", "draft"); wakeScreen(); toast("보낼 준비 · " + srcName(x.src) + " · " + String(x.to_label || "")) } }
  }
  DRS.ids = new Set(L.map(x => x.id));
  [...MSG.pick.keys()].forEach(id => { if (!on.includes(MSG.pick.get(id))) MSG.pick.delete(id) });
}
// 상태줄: 뇌 연결 (붙음 · 다시 붙는 중 · 끊김) · 와이파이 · 배터리. 10 초 넘게 끊기면 link_lost 한 번 · 다시 붙으면 link_back 톡
function brainLink() { if (LINK.ok) return "on"; return lastOk && Date.now() - lastOk >= 10000 ? "off" : "retry" }
function brainT(st) { return st === "on" ? "PC 붙음" : st === "off" ? "PC 끊김" : "다시 붙는 중" }
function linkOk(ok) {
  if (DEMO) return;
  if (ok) { if (LINK.lost) { LINK.lost = false; hap("link_back", 1, "link"); toast("PC 다시 붙음") } LINK.ok = true; sqFlush() }
  else LINK.ok = false;
}
setInterval(() => {
  if (DEMO || LINK.ok || LINK.lost || !lastOk || Date.now() - lastOk < 10000) return;
  LINK.lost = true; hap("link_lost", 1, "link"); if (cur().v !== "voice") draw();
}, 1000);
addEventListener("online", () => draw()); addEventListener("offline", () => draw());
if (!DEMO && navigator.getBattery) navigator.getBattery().then(b => {
  const upd = () => { LINK.bat = true; LINK.chg = !!b.charging; batSet(b.level * 100, false, LINK.chg) };
  upd(); b.addEventListener("levelchange", upd); b.addEventListener("chargingchange", upd);
}).catch(() => {});
