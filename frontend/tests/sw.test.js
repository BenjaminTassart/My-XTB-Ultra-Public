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
