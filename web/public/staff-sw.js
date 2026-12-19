// Service worker of the staff app: only push notifications (new chat messages). It caches nothing and does not touch
// page loads, so the management pages always come fresh from the server.

self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', (event) => event.waitUntil(self.clients.claim()))

self.addEventListener('push', (event) => {
  let data = {}
  try { data = event.data ? event.data.json() : {} } catch { data = { body: event.data && event.data.text() } }
  const url = data.url || '/#/chat'
  event.waitUntil((async () => {
    // Someone already looking at this conversation does not need a pop-up.
    const windows = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
    const hash = new URL(url, self.location.origin).hash
    const watching = windows.some((w) => w.visibilityState === 'visible' && w.focused && new URL(w.url).hash === hash)
    if (watching && data.kind === 'chat') return
    await self.registration.showNotification(data.title || 'Danama', {
      body: data.body || '',
      tag: data.tag || undefined,
      renotify: Boolean(data.tag),
      icon: '/app-icon-192.png',
      badge: '/app-icon-192.png',
      data: { url },
    })
  })())
})

self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  const url = new URL(event.notification.data?.url || '/#/chat', self.location.origin).href
  event.waitUntil((async () => {
    const windows = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
    const staff = windows.find((w) => new URL(w.url).pathname !== '/app.html')
    if (staff) {
      await staff.focus()
      return staff.navigate(url).catch(() => staff.postMessage({ type: 'open', url }))
    }
    return self.clients.openWindow(url)
  })())
})
