"use strict";
// Hermes 뇌 웹앱. 서버 글은 textContent 로만 넣음 (innerHTML 안 씀). 상태는 5 초마다 다시 읽음.
// 짝 QR 은 그림 (data: URI) 으로만 띄우고 시간이 지나면 DOM 에서 지움 + 비밀번호 칸 비움.
// 401 (웹 키 쿠키 없음 · 틀림) = 화면 전체를 안내 한 줄로 바꾸고 읽기를 멈춤.
(() => {
  const POLL_MS = 5000, SES_MS = 30000, ARM_MS = 4000, FLASH_MS = 5000, SES_FEW = 10;
  const WORD = {ready: "준비됨", missing: "없음", logged_out: "로그인 풀림", limit: "한도", off: "꺼짐"};
  const DOWN = "뇌에 연결이 안 돼요";
  const LOCKED = "터미널에서 hermes open 으로 여세요";
  let S = null, down = false;                 // 마지막 /api/web/state · 연결 끊김
  let ses = null, sesErr = false;             // 세션 목록
  let flashMsg = "", flashEnd = 0;
  let locked = false;
  const timers = [];
  const ui = {gemAsk: false, allowAsk: false, armed: null, armEnd: 0, adding: false, qr: null, sesAll: false};

  const $ = (id) => document.getElementById(id);

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }

  async function api(path, body) {
    const opt = {headers: {"X-Hermes-Web": "1"}, cache: "no-store"};
    if (body !== undefined) {
      opt.method = "POST";
      opt.headers["Content-Type"] = "application/json";
      opt.body = JSON.stringify(body);
    }
    let r;
    try {
      r = await fetch("/api/web/" + path, opt);
    } catch (e) {
      throw new Error(DOWN);
    }
    let d = {};
    try { d = await r.json(); } catch (e) { /* 빈 몸통 */ }
    if (r.status === 401) lock(d.error || LOCKED);
    if (!r.ok) throw new Error(d.error || "요청이 안 됐어요 (" + r.status + ")");
    return d;
  }

  function lock(msg) {
    if (locked) return;
    locked = true;
    timers.forEach(clearInterval);
    if (ui.qr) endQr("", false);              // QR 그림도 DOM 에서 지움
    $("lock").textContent = msg;
    $("lock").hidden = false;
    document.querySelector("main").hidden = true;
  }

  // ---- 글 모양 ----

  function showErr() {
    const msg = Date.now() < flashEnd ? flashMsg : (down ? DOWN : "");
    $("err").textContent = msg;
    $("err").hidden = !msg;
  }

  function flash(msg) {
    flashMsg = msg;
    flashEnd = Date.now() + FLASH_MS;
    showErr();
    setTimeout(showErr, FLASH_MS + 50);
  }

  function ago(t) {
    if (!t) return "";
    if (t > 1e12) t /= 1000;                  // 밀리초로 와도
    const s = Math.max(0, Date.now() / 1000 - t);
    if (s < 3600) return Math.max(1, Math.floor(s / 60)) + "분 전";
    if (s < 86400) return Math.floor(s / 3600) + "시간 전";
    return Math.floor(s / 86400) + "일 전";
  }

  function size(n) {
    if (!n) return "";
    return n >= 1048576 ? (n / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(n / 1024)) + " KB";
  }

  function folder(p) {
    const parts = String(p || "").split(/[\\/]+/).filter(Boolean);
    return parts.length ? parts[parts.length - 1] : "";
  }

  // ---- 줄 ----

  function row(title, sub, right, lead) {
    const r = el("div", "row");
    if (lead) r.append(lead);
    const m = el("div", "main");
    m.append(el("div", "t", title));
    if (sub) m.append(el("div", "s", sub));
    r.append(m);
    if (right != null) r.append(typeof right === "string" ? el("div", "v", right) : right);
    return r;
  }

  function quiet(text) {
    const r = el("div", "row");
    r.append(el("div", "line muted", text));
    return r;
  }

  function dot(cls) {
    return el("span", "dot " + (cls || ""));
  }

  function sw(on, label, change) {
    const i = el("input", "sw");
    i.type = "checkbox";
    i.checked = !!on;
    i.setAttribute("role", "switch");
    i.setAttribute("aria-label", label);
    i.addEventListener("change", () => change(i.checked, i));
    return i;
  }

  function button(cls, text, click) {
    const b = el("button", cls, text);
    b.type = "button";
    b.addEventListener("click", click);
    return b;
  }

  function linkRow(text, click, disabled) {
    const b = button("row link", text, click);
    b.disabled = !!disabled;
    return b;
  }

  function askRows(text, yesText, yesCls, no, yes) {
    const w = el("div", "row");
    w.append(el("div", "warn", text));
    const b = el("div", "row btns");
    const y = button("fill " + yesCls, yesText, async () => {
      y.disabled = true;
      try {
        await yes();
      } catch (e) {
        flash(e.message);
        y.disabled = false;
      }
    });
    b.append(button("plain", "취소", no), y);
    return [w, b];
  }

  // ---- 묶음 ----

  function renderState() {
    const on = el("div", "v");
    on.append(dot(down ? "bad" : "ok"), down ? "연결 안 됨" : "켜짐");
    const kids = [row("뇌", null, on)];
    if (S) {
      const g = S.gate || {};
      const url = g.host ? "https://" + g.host + ":" + g.port : "";
      const name = g.mdns ? (g.mdns.includes(".") ? g.mdns : g.mdns + ".local") : null;
      kids.push(row("기기 문", name, url || "모름"));
    }
    $("c-state").replaceChildren(...kids);
    $("c-virt").hidden = down || !(S && S.device === true);   // 가상 기기 (/device) 는 뇌가 켜 둔 때만 · 연결 끊기면 숨김
    const d = (S && S.doctor) || {};
    const doc = [];
    for (const [ok, text] of d.lines || []) {
      const r = el("div", "row");
      r.append(el("span", "tag " + (ok ? "ok" : "bad"), ok ? "OK" : "!!"), el("div", "line", text));
      doc.push(r);
    }
    if (!d.lines) doc.push(quiet("확인 중…"));
    doc.push(linkRow(d.busy ? "확인 중…" : "다시 확인", recheck, d.busy || !S));
    $("c-doc").replaceChildren(...doc);
  }

  function renderAI() {
    const kids = [];
    for (const a of S.agents) {
      const gem = a.key === "gemini";
      if (!a.on && !gem) continue;
      let st = a.status, fix = a.fix;
      if (gem && S.gemini.consent && st === "off" && a.on) {
        st = "";
        fix = "확인 중…";                    // 동의 직후: 뇌가 다음 확인 때 바꿈
      }
      const cls = st === "ready" ? "ok" : (st === "off" || !st ? "" : "bad");
      const word = WORD[st] || st || "";
      if (!gem) {
        kids.push(row(a.label, fix || null, word, dot(cls)));
        continue;
      }
      const sub = !a.on ? "설정에서 꺼 둠" : (fix || word);
      kids.push(row(a.label, sub, sw(S.gemini.consent || ui.gemAsk, "제미나이 묻지 않고 실행", onGem), dot(cls)));
      if (ui.gemAsk) {
        kids.push(...askRows(S.gemini.warning, "동의하고 켜기", "blue", () => {
          ui.gemAsk = false;
          renderAI();
        }, async () => {
          await api("gemini", {on: true, agree: true});
          ui.gemAsk = false;
          await load();
        }));
      }
    }
    $("c-ai").replaceChildren(...kids);
  }

  async function onGem(on) {
    if (on) {
      ui.gemAsk = true;
      return renderAI();
    }
    ui.gemAsk = false;
    try {
      await api("gemini", {on: false});
    } catch (e) {
      flash(e.message);
    }
    await load();
  }

  function renderDev() {
    if (ui.armed && Date.now() > ui.armEnd) ui.armed = null;
    const kids = [];
    if (S.devices_error) {                    // gate.json 이 깨짐 = 그 한 줄만 (더하기도 숨김)
      $("c-dev").replaceChildren(quiet(S.devices_error));
      return;
    }
    for (const d of S.devices) {
      const armed = ui.armed === d.name;
      const b = button("del" + (armed ? " armed" : ""), armed ? "끊기 확인" : "끊기", () => onUnpair(d.name));
      kids.push(row(d.name, d.seen ? "마지막 연결 " + ago(d.seen) : "아직 연결 안 됨", b));
    }
    if (!S.devices.length) kids.push(quiet("짝 맞춘 기기 없음"));
    if (!ui.adding && !ui.qr) kids.push(linkRow("＋ 기기 더하기", openAdd));
    $("c-dev").replaceChildren(...kids);
  }

  async function onUnpair(name) {
    if (ui.armed !== name) {                  // 한 번 더 눌러야 끊김
      ui.armed = name;
      ui.armEnd = Date.now() + ARM_MS;
      renderDev();
      setTimeout(() => S && renderDev(), ARM_MS + 50);
      return;
    }
    ui.armed = null;
    try {
      await api("unpair", {name});
    } catch (e) {
      flash(e.message);
    }
    await load();
  }

  function renderSes() {
    const kids = [];
    if (ses === null) kids.push(quiet(sesErr ? "세션 목록을 못 읽어요" : "읽는 중…"));
    else if (!ses.length) kids.push(quiet("PC 클로드 세션이 없어요"));
    const all = ses || [];                   // 처음엔 새것 10 개 + 고른 것만 (나머지는 「더 보기」)
    const shown = ui.sesAll ? all : all.filter((s, i) => i < SES_FEW || s.picked);
    for (const s of shown) {
      const bits = [folder(s.cwd), ago(s.mtime)].filter(Boolean);
      if (s.state === "working") bits.push("일하는 중");
      const r = row(s.title || s.id, bits.join(" · "), sw(s.picked, "기기에 보이기", (on, i) => onPick(s, on, i)));
      r.querySelector(".t").classList.add("clip");
      r.title = s.title || "";
      kids.push(r);
    }
    if (shown.length < all.length || ui.sesAll && all.length > SES_FEW) {
      kids.push(linkRow(ui.sesAll ? "접기" : "더 보기 (" + (all.length - shown.length) + " 개)", () => {
        ui.sesAll = !ui.sesAll;
        renderSes();
      }));
    }
    $("c-ses").replaceChildren(...kids);
  }

  async function onPick(s, on, i) {
    i.disabled = true;
    try {
      await api("pick", {id: s.id, on});
      s.picked = on;
    } catch (e) {
      i.checked = !on;
      flash(e.message);
    }
    i.disabled = false;
    loadSes();
  }

  function renderAllow() {
    const kids = [row("다 허용", null, sw(S.allow_all || ui.allowAsk, "다 허용", onAllow))];
    if (ui.allowAsk) {
      kids.push(...askRows("기기에 묻지 않고 실행해요. 켤까요?", "켜기", "red", () => {
        ui.allowAsk = false;
        renderAllow();
      }, async () => {
        await api("allow_all", {on: true});
        ui.allowAsk = false;
        await load();
      }));
    }
    $("c-allow").replaceChildren(...kids);
  }

  async function onAllow(on) {
    if (on) {                                 // 켤 때 한 번 더 확인
      ui.allowAsk = true;
      return renderAllow();
    }
    ui.allowAsk = false;
    try {
      await api("allow_all", {on: false});
    } catch (e) {
      flash(e.message);
    }
    await load();
  }

  function renderFw() {
    const fw = S.fw || {};
    const kids = [];
    for (const k of ["v3", "v1"]) {
      const f = fw[k];
      kids.push(row(k, null, f ? [f.ver, size(f.size)].filter(Boolean).join(" · ") : "없음"));
    }
    kids.push(row("고장 기록", null, (S.crash_count || 0) + " 개"));
    $("c-fw").replaceChildren(...kids);
  }

  function renderVer() {
    const u = S.update || {};
    const kids = [row("지금 판", null, u.current || S.version || "")];
    if (u.newer && u.latest) kids.push(row("새 판", null, el("div", "v blue", u.latest)));
    $("c-ver").replaceChildren(...kids);
    $("f-ver").hidden = !(u.newer && u.latest);
  }

  function renderAll() {
    renderState();
    if (!S) return;
    renderAI();
    renderDev();
    renderAllow();
    renderFw();
    renderVer();
  }

  // ---- 기기 더하기 · QR ----

  function openAdd() {
    ui.adding = true;
    $("a-name").value = "";
    $("c-add").hidden = false;
    $("a-name").focus();
    renderDev();
  }

  function closeAdd() {
    ui.adding = false;
    $("a-pw").value = "";
    $("c-add").hidden = true;
    renderDev();
  }

  async function sendPair() {
    const name = $("a-name").value.trim();
    if (!name) {
      flash("기기 이름을 적으세요");
      return $("a-name").focus();
    }
    $("a-go").disabled = true;
    try {
      const d = await api("pair", {name, ssid: $("a-ssid").value, pw: $("a-pw").value});
      $("a-pw").value = "";
      ui.adding = false;
      $("c-add").hidden = true;
      openQr(d);
      await load();
    } catch (e) {
      flash(e.message);
    } finally {
      $("a-go").disabled = false;
    }
  }

  function openQr(d) {
    const img = el("img");
    img.alt = "짝 맞추기 QR";
    img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(d.svg);
    $("q-box").replaceChildren(img);
    $("q-box").hidden = false;
    $("q-msg").textContent = "기기에서 짝 맞추기로 찍으세요";
    $("q-msg").className = "qmsg";
    $("q-bar").hidden = false;
    $("q-left").hidden = false;
    $("c-qr").hidden = false;
    const total = (d.expires_s || 60) * 1000;
    ui.qr = {name: d.name, total, end: Date.now() + total, timer: setInterval(tickQr, 200)};
    tickQr();
    renderDev();
  }

  function tickQr() {
    const q = ui.qr;
    if (!q) return;
    const left = q.end - Date.now();
    if (left <= 0) return endQr("시간이 지나 QR 을 지웠어요 · 이미 찍었으면 10 분 안에 연결돼요", false);
    $("q-fill").style.width = (100 * left / q.total).toFixed(2) + "%";
    $("q-left").textContent = Math.ceil(left / 1000) + " 초";
  }

  function endQr(msg, ok) {
    if (ui.qr) clearInterval(ui.qr.timer);
    ui.qr = null;
    $("q-box").replaceChildren();             // QR 그림을 DOM 에서 지움
    $("q-box").hidden = true;
    $("a-pw").value = "";
    $("q-bar").hidden = true;
    $("q-left").hidden = true;
    $("q-msg").textContent = msg;
    $("q-msg").className = ok ? "qmsg ok" : "qmsg";
    if (S) renderDev();
  }

  function closeQr() {
    if (ui.qr) endQr("", false);
    $("c-qr").hidden = true;
  }

  // ---- 읽기 ----

  async function recheck() {
    try {
      await api("recheck", {});
    } catch (e) {
      flash(e.message);
    }
    await load();
  }

  async function load() {
    try {
      S = await api("state");
      down = false;
    } catch (e) {
      down = true;
    }
    if (locked) return;
    showErr();
    renderAll();
    const q = ui.qr;
    if (q && S && S.devices.some((d) => d.name === q.name && d.seen)) endQr("연결됨 ✓", true);
  }

  async function loadSes() {
    try {
      ses = (await api("sessions")).sessions || [];
      sesErr = false;
    } catch (e) {
      sesErr = true;
    }
    if (locked) return;
    renderSes();
  }

  $("a-cancel").addEventListener("click", closeAdd);
  $("a-go").addEventListener("click", sendPair);
  $("q-close").addEventListener("click", closeQr);
  for (const id of ["a-name", "a-ssid", "a-pw"]) {
    $(id).addEventListener("keydown", (e) => {
      if (e.key === "Enter") sendPair();
      if (e.key === "Escape") closeAdd();
    });
  }
  load();
  loadSes();
  timers.push(setInterval(load, POLL_MS), setInterval(loadSes, SES_MS));
})();
