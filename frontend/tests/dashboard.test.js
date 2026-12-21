import test from 'node:test'
import assert from 'node:assert/strict'
import { allocation, dividends, timeline } from '../src/dashboard.js'

test('répartition par titre hors lots clôturés, sans poids sur un total partiel', () => {
  const data = { total: 100, complete: true, items: [
    { symbol: 'A', value: 30 }, { symbol: 'B', value: 40 },
    { symbol: 'A', value: 30 }, { symbol: 'C', value: 0 },
  ] }
  assert.deepEqual(allocation(data), [
    { symbol: 'A', value: 60, weight: 0.6 }, { symbol: 'B', value: 40, weight: 0.4 },
  ])
  assert.deepEqual(allocation({ ...data, complete: false }), [])
  assert.deepEqual(allocation({ ...data, total: 0 }), [])
})

test('dividendes mensuels par devise et nets des frais, ventes exclues', () => {
  const event = { kind: 'DIVIDEND', price: 20, fees: 1, day: '2026-01-03' }
  const { totals, events } = dividends([
    { symbol: 'A', currency: 'EUR', movements: [event, { ...event, kind: 'SELL' }, { ...event, day: '2025-12-31' }] },
    { symbol: 'B', currency: 'USD', movements: [{ ...event, day: '2026-01-01' }] },
    { symbol: 'C', currency: 'EUR', movements: [event] },
  ], '2026-01')
  assert.deepEqual([...totals], [['USD', 19], ['EUR', 38]])
  assert.equal(events[0].symbol, 'B')
})

test('espacement des relevés selon les jours écoulés, y compris valeurs constantes', () => {
  const items = ['05', '02', '01'].map(day => ({ day: '2026-01-' + day, value: 42 }))
  assert.deepEqual(timeline(items).map(p => [p.x, p.y]), [[0, 60], [125, 60], [500, 60]])
  assert.equal(timeline(items.slice(0, 1))[0].x, 250)
  assert.deepEqual(timeline([]), [])
})
