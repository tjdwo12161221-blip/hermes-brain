// 폰 알림 (1.4.12): 뇌가 보낸 웹 푸시 (hermes/webpush.py, 글 = {t, b, sid}) 를 폰 알림으로.
// 같은 세션 알림은 하나로 바꿔 끼움 (tag). 누르면 열린 가상 기기 화면으로, 없으면 새로 엶.
// 1.6.12: 같은 세션의 새 글도 다시 울림 (renotify) · 누르면 그 세션으로 (열린 화면엔 글로, 없으면 /device?sid=).
// 1.4.27: 로그인 알림 (u = /open?k=<숫자 8>&to=device) 은 누르면 그 주소로 → 홈 화면 앱이 바로 들어감.
self.addEventListener("install", () => self.skipWaiting())
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()))
self.addEventListener("push", e => {
  let d = {}
  try { d = e.data ? e.data.json() : {} } catch (x) { d = { b: e.data ? e.data.text() : "" } }
  e.waitUntil(self.registration.showNotification(String(d.t || "Collo"), {
    body: String(d.b || ""), tag: String(d.sid || "hermes"), renotify: true, data: { sid: String(d.sid || ""), u: String(d.u || "") },
    icon: "/web/icon-180.png", badge: "/web/icon-180.png",
  }))
})
self.addEventListener("notificationclick", e => {
  e.notification.close()
  e.waitUntil((async () => {
    const all = await self.clients.matchAll({ type: "window", includeUncontrolled: true })
    const u = String((e.notification.data || {}).u || ""), go = /^\/open\?k=[0-9]{8}&to=device$/.test(u) ? u : ""
    if (go) {
      for (const c of all) if ("navigate" in c) { try { const w = await c.navigate(go); if (w) return w.focus() } catch (x) { /* 다음 창 */ } }
      if (self.clients.openWindow) return self.clients.openWindow(go)
    }
    const sid = String((e.notification.data || {}).sid || ""), ses = sid.includes(":") && !sid.endsWith(":_") ? sid : ""   // 「어댑터:_」 = 로그인 · 한도 줄 (세션 아님)
    for (const c of all) if ("focus" in c && new URL(c.url).pathname === "/device") { if (ses) c.postMessage({ open: ses }); return c.focus() }
    if (self.clients.openWindow) return self.clients.openWindow("/device" + (ses ? "?sid=" + encodeURIComponent(ses) : ""))
  })())
})
