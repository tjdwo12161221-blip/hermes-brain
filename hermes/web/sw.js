// 폰 알림 (1.4.12): 뇌가 보낸 웹 푸시 (hermes/webpush.py, 글 = {t, b, sid}) 를 폰 알림으로.
// 같은 세션 알림은 하나로 바꿔 끼움 (tag). 누르면 열린 가상 기기 화면으로, 없으면 새로 엶.
self.addEventListener("install", () => self.skipWaiting())
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()))
self.addEventListener("push", e => {
  let d = {}
  try { d = e.data ? e.data.json() : {} } catch (x) { d = { b: e.data ? e.data.text() : "" } }
  e.waitUntil(self.registration.showNotification(String(d.t || "Hermes"), {
    body: String(d.b || ""), tag: String(d.sid || "hermes"), data: { sid: String(d.sid || "") },
    icon: "/web/icon-180.png", badge: "/web/icon-180.png",
  }))
})
self.addEventListener("notificationclick", e => {
  e.notification.close()
  e.waitUntil((async () => {
    const all = await self.clients.matchAll({ type: "window", includeUncontrolled: true })
    for (const c of all) if ("focus" in c) return c.focus()
    if (self.clients.openWindow) return self.clients.openWindow("/device")
  })())
})
