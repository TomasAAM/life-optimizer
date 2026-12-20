// Cache only the static Pages application. Never intercept authentication or writes.
const prefix = 'split-' + self.registration.scope
const cacheId = prefix + '-v1'
const assets = []
self.addEventListener('install', e => e.waitUntil(
  caches.open(cacheId).then(c => c.addAll(['./', './mark.svg', './training.json', ...assets])).then(() => self.skipWaiting())
))
self.addEventListener('activate', e => e.waitUntil((async () => {
  for (const name of await caches.keys()) {
    if (name.startsWith(prefix + '-') && name !== cacheId) await caches.delete(name)
  }
  await self.clients.claim()
})()))
self.addEventListener('fetch', e => {
  const r = e.request
  if (r.method !== 'GET' || !r.url.startsWith(self.registration.scope) || new URL(r.url).search) return
  e.respondWith((async () => {
    const cache = await caches.open(cacheId)
    try {
      const result = await fetch(r)
      if (result.ok && !result.redirected) await cache.put(r, result.clone())
      return result
    } catch {
      return (await cache.match(r)) || Response.error()
    }
  })())
})
