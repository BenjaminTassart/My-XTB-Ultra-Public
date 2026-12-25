// Seule la partie publique de l’interface peut servir pendant le réveil de Render.
// Les requêtes API et les URL avec paramètres ne sont jamais mises en cache.
const CACHE = 'xtb-shell-v4'
const asset = /^\/assets\/[\w.-]+\.(js|css)$/
const shell = ['/', '/index.html', '/manifest.webmanifest', '/icon.svg', '/icon-192.png', '/icon-512.png']

function cacheable(response) {
  return response.status === 200 && !response.redirected &&
    !/no-store|private/i.test(response.headers.get('Cache-Control') || '')
}

async function prepareShell() {
  // La première visite n’est pas encore contrôlée par le service worker.
  const page = await fetch('/', { credentials: 'omit' })
  if (!cacheable(page) || !page.headers.get('Content-Type')?.includes('text/html')) return
  const html = await page.clone().text()
  const files = [...html.matchAll(/(?:src|href)="(\/assets\/[^"]+)"/g)].map(m => m[1]).filter(path => asset.test(path))
  if (!files.some(path => path.endsWith('.js'))) return
  const cache = await caches.open(CACHE)
  for (const path of files) {
    const response = await fetch(path, { credentials: 'omit' })
    if (!cacheable(response)) return
    await cache.put(path, response)
  }
  await cache.put('/', page)
}

self.addEventListener('install', e => {
  e.waitUntil(Promise.all([self.skipWaiting(), prepareShell().catch(() => {})]))
})
self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys().then(keys => Promise.all(keys.filter(k => k.startsWith('xtb-shell-') && k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  )
})

async function serve(event, path) {
  const { request } = event
  const cached = key => caches.match(key, { cacheName: CACHE }).catch(() => null)
  // Les noms de fichiers générés par Vite incluent l’empreinte du contenu.
  if (/^\/assets\/[\w.-]+-[\w-]{8,}\.(js|css)$/.test(path)) {
    const file = await cached(request)
    if (file) return file
  }
  const network = fetch(request)
  event.waitUntil(network.then(response => {
    if (!cacheable(response)) return
    const copy = response.clone()
    return caches.open(CACHE).then(cache => cache.put(request, copy))
  }).catch(() => {}))

  const navigation = request.mode === 'navigate' && (path === '/' || path === '/index.html')
  let timer
  try {
    if (!navigation) return await network
    // Le serveur continue de démarrer et d’actualiser la page en arrière-plan.
    const slow = new Promise(resolve => { timer = setTimeout(() => resolve(null), 1500) })
    const response = await Promise.race([network, slow])
    return response || await cached('/') || await network
  } catch {
    return await cached(navigation ? '/' : request) || Response.error()
  } finally {
    if (timer != null) clearTimeout(timer)
  }
}

self.addEventListener('fetch', e => {
  const url = new URL(e.request.url)
  if (e.request.method !== 'GET' || url.origin !== location.origin || url.search) return
  if (shell.includes(url.pathname) || asset.test(url.pathname)) e.respondWith(serve(e, url.pathname))
})

self.addEventListener('push', (event) => {
  let data = {}
  try { data = event.data?.json() || {} } catch { /* notification générique */ }
  const test = data.tag === 'xtb-notification-test' && typeof data.testId === 'string' && data.testId.length === 36
  const notification = self.registration.showNotification(data.title || 'My XTB Ultra', {
    body: data.body || 'Un seuil de prix a été atteint.', icon: '/icon-192.png',
    tag: data.tag || 'xtb-alert', data: { test },
  })
  event.waitUntil(notification.then(async () => {
    if (!test) return
    const windows = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
    for (const page of windows) page.postMessage({ type: 'xtb-notification-received', testId: data.testId })
  }))
})
self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  const url = event.notification.data?.test ? '/?tab=settings' : '/?tab=portfolio&view=alerts'
  event.waitUntil(self.clients.openWindow(url))
})
