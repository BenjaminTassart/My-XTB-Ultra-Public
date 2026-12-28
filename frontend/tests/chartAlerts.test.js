import test from 'node:test'
import assert from 'node:assert/strict'
import { alertState, nativeThreshold, priceAlerts, thresholdRequest } from '../src/chartAlerts.js'

const alert = { id: 'a', threshold: 100, currency: 'USD', direction: 'above', recurring: true, daily: false }
const draft = { original: alert, value: '125.25', direction: 'above', recurring: true }

test('filtre les variations, les prix non valides et les autres devises', () => {
  const others = [{ daily: true }, { percent: 5 }, { basis: 10 }, { threshold: Infinity }, { currency: 'EUR' }]
  assert.deepEqual(priceAlerts([alert, ...others.map(a => ({ ...alert, ...a }))], 'USD'), [alert])
})

test('le pointeur convertit le cours affiché vers la devise native', () => {
  assert.equal(nativeThreshold(90, .9), 100)
  assert.equal(nativeThreshold(110.00000000001, 1.1), 100)
  for (const rate of [0, -1, null, NaN, Infinity]) assert.equal(nativeThreshold(90, rate), null)
  for (const value of [0, -1, null, Infinity, 1e14]) assert.equal(nativeThreshold(value, .9), null)
})

test('seule une alerte armée peut être déplacée et les changements de type sont refusés', () => {
  assert.equal(alertState(alert), 'armed')
  for (const [props, state] of [[{ triggered_at: 123 }, 'triggered'], [{ triggered_at: 123, recurring: false }, 'spent'], [{ enabled: false }, 'disabled']]) {
    const original = { ...alert, ...props }
    assert.equal(alertState(original), state)
    assert.equal(thresholdRequest('TEST', 'USD', { ...draft, original }), null)
  }
  for (const change of [{ value: '100' }, { value: '' }, { value: '-1' }, { recurring: false }, { direction: 'below' }])
    assert.equal(thresholdRequest('TEST', 'USD', { ...draft, ...change }), null)
})

test('création ou déplacement avec seuil précédent et condition inchangée', () => {
  const body = { symbol: 'TEST', currency: 'USD', direction: 'above', recurring: true, threshold: 125.25, daily: false }
  assert.deepEqual(thresholdRequest('TEST', 'USD', draft), {
    path: '/alerts/a/threshold', method: 'PATCH', body: { ...body, previous: 100 },
  })
  assert.deepEqual(thresholdRequest('TEST', 'USD', { ...draft, original: null }), { path: '/alerts', method: 'POST', body })
})
