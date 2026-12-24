import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'

const code = readFileSync(new URL('../public/sw.js', import.meta.url), 'utf8')
const origin = 'https://test.invalid'
async function check(path, status = 200, headers = {}) {
  const handlers = {}
  let handled = false, stored = false
  const waits = []
  runInNewContext(code, {
    URL, location: { origin }, self: { addEventListener: (key, fn) => { handlers[key] = fn } },
    fetch: async () => new Response('body', { status, headers }),
    caches: { open: async () => ({ put: async () => { stored = true } }) },
  })
  handlers.fetch({
    request: new Request(new URL(path, origin)),
    respondWith(p) { handled = true; waits.push(p) },
    waitUntil(p) { waits.push(p) },
  })
  for (const p of waits) await p
  return { handled, stored }
}

test('Le service worker ignore les données privées et les URL inconnues', async () => {
  for (const path of ['/api/data/export', '/login', '/assets/test.js?secret=1', 'https://other.invalid/']) {
    assert.equal((await check(path)).handled, false)
  }
})
test('Seules les ressources publiques valides sont conservées', async () => {
  assert.equal((await check('/assets/app-abc.js')).stored, true)
  assert.equal((await check('/', 503)).stored, false)
  assert.equal((await check('/', 200, { 'Cache-Control': 'no-store' })).stored, false)
})

test('La première visite ne prépare que les scripts et styles publics de la page', async () => {
  const handlers = {}, saved = [], downloaded = []
  const page = '<script src="/assets/app-abc12345.js"></script><link href="/assets/base-12345678.css">' +
    '<a href="/api/data/export">Export</a><script src="/assets/fichier.js?secret=1"></script>'
  let refuse = false
  runInNewContext(code, {
    self: { addEventListener: (key, fn) => { handlers[key] = fn }, skipWaiting: async () => {} },
    fetch: async (path, options) => {
      assert.equal(options.credentials, 'omit')
      downloaded.push(path)
      if (path === '/') return new Response(page, { headers: { 'Content-Type': 'text/html' } })
      return new Response('asset', { headers: { 'Cache-Control': refuse ? 'private' : 'public' } })
    },
    caches: { open: async () => ({ put: async key => saved.push(key) }) },
  })
  let ready
  handlers.install({ waitUntil(p) { ready = p } })
  await ready
  assert.deepEqual(downloaded, ['/', '/assets/app-abc12345.js', '/assets/base-12345678.css'])
  assert.deepEqual(saved, ['/assets/app-abc12345.js', '/assets/base-12345678.css', '/'])
  saved.length = 0
  refuse = true
  handlers.install({ waitUntil(p) { ready = p } })
  await ready
  assert.deepEqual(saved, [])
})

test('Un réveil lent affiche la copie publique puis actualise le cache pour la prochaine visite', async () => {
  const handlers = {}, pending = [], writes = []
  let resume, expire, response
  runInNewContext(code, {
    URL, Response, location: { origin }, self: { addEventListener: (key, fn) => { handlers[key] = fn } },
    fetch: () => new Promise(resolve => { resume = resolve }),
    setTimeout: fn => { expire = fn; return 1 }, clearTimeout: () => {},
    caches: {
      match: async path => path === '/' ? new Response('interface') : null,
      open: async () => ({ put: async (_, copy) => writes.push(await copy.text()) }),
    },
  })
  function navigate() {
    handlers.fetch({
      request: { url: origin + '/', method: 'GET', mode: 'navigate' },
      respondWith(p) { response = p }, waitUntil(p) { pending.push(p) },
    })
  }
  navigate()
  expire()
  assert.equal(await (await response).text(), 'interface')
  assert.deepEqual(writes, [])
  resume(new Response('mise à jour'))
  await Promise.all(pending)
  assert.deepEqual(writes, ['mise à jour'])
  navigate()
  resume(new Response('serveur disponible'))
  assert.equal(await (await response).text(), 'serveur disponible')
  await Promise.all(pending)
  assert.deepEqual(writes, ['mise à jour', 'serveur disponible'])
})

test('Un script versionné disponible localement ne dépend pas du réveil du serveur', async () => {
  const handlers = {}
  let response
  runInNewContext(code, {
    URL, location: { origin }, self: { addEventListener: (key, fn) => { handlers[key] = fn } },
    caches: { match: async () => new Response('script') },
    fetch: () => assert.fail('Le navigateur dispose déjà de ce script'),
  })
  handlers.fetch({
    request: new Request(origin + '/assets/app-abc12345.js'),
    respondWith(p) { response = p },
  })
  assert.equal(await (await response).text(), 'script')
})
