import test from 'node:test'
import assert from 'node:assert/strict'
import { onAlertRecovery, recoveryKey } from '../src/alertRecovery.js'

const tick = () => new Promise(resolve => setImmediate(resolve))

test('aucune relance sans consentement ni en arrière-plan, arrêt à la déconnexion', async () => {
  const page = Object.assign(new EventTarget(), { visibilityState: 'visible' })
  const values = new Map()
  const storage = { getItem: key => values.get(key) }
  let calls = 0, refreshed = 0, now = 0
  const visit = async () => {
    page.dispatchEvent(new Event('visibilitychange'))
    await tick()
  }
  const stop = onAlertRecovery(page, storage, async () => {
    calls++
    return { recovery_skipped: calls === 1 }
  }, () => refreshed++, () => now)
  await visit()
  assert.equal(calls, 0)
  values.set(recoveryKey, '1')
  page.visibilityState = 'hidden'
  await visit()
  assert.equal(calls, 0)
  page.visibilityState = 'visible'
  await visit()
  assert.equal(calls, 1)
  await visit()
  assert.equal(calls, 1)
  assert.equal(refreshed, 0)
  now += 360000
  await visit()
  assert.equal(refreshed, 1)
  stop()
  now += 360000
  await visit()
  assert.equal(calls, 2)
})

test('une réponse tardive ne modifie pas une nouvelle session', async () => {
  const page = Object.assign(new EventTarget(), { visibilityState: 'visible' })
  let finish, refreshed = false
  const stop = onAlertRecovery(page, { getItem: () => '1' },
    () => new Promise(resolve => { finish = resolve }), () => { refreshed = true })
  stop()
  finish({ triggered: 1 })
  await tick()
  assert.equal(refreshed, false)
})
