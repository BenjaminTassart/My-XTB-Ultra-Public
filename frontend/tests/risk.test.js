import test from 'node:test'
import assert from 'node:assert/strict'
import { concentration, historicalRisk } from '../src/risk.js'
import { performance } from '../src/performance.js'

const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, String(a) + ' ≠ ' + b)
const date = i => new Date(Date.UTC(2026, 0, i + 1)).toISOString().slice(0, 10)
const series = values => values.map((value, i) => ({ day: date(i), value }))
const data = { total: 100, complete: true, items: [
  { symbol: 'A', currency: 'GBX', value: 30 }, { symbol: 'A', currency: 'GBX', value: 20 },
  { symbol: 'B', currency: 'EUR', value: 25 }, { symbol: 'C', currency: 'GBP', value: 25 }
] }

test('lots regroupés par symbole et pence rattachés à la livre', () => {
  const stat = concentration(data)
  assert.equal(stat.largest.weight, 0.5)
  near(stat.effective, 8 / 3)
  assert.deepEqual(stat.currencies, [['GBP', 0.75], ['EUR', 0.25]])
})
test('valorisation partielle ou périmée exclue', () => {
  for (const patch of [{ stale: true }, { complete: false }, { total: 105 }, { total: 0 }])
    assert.equal(concentration({ ...data, ...patch }), null)
})
test('sommet, creux et date de retour au sommet', () => {
  const r = historicalRisk(series([100, 120, 90, 110, 120, 114]))
  near(r.worst, -0.25)
  near(r.current, -0.05)
  assert.deepEqual([r.start, r.trough, r.recovery], [date(1), date(2), date(4)])
  assert.equal(r.sharpe, null)
  const deeper = historicalRisk(series([100, 90, 100, 110, 55]))
  assert.equal(deeper.recovery, null)
  near(deeper.worst, -0.5)
})
test('aucune baisse artificielle lors d’un retrait', () => {
  const { curve } = performance([100, 50].map((net_value, i) => ({ day: date(i), net_value, verified: true })),
    { items: [], currency: 'EUR', cash: [
      { day: date(0), currency: 'EUR', kind: 'OPEN', amount: 100 },
      { day: date(1), currency: 'EUR', kind: 'WITHDRAW', amount: 50 }
    ] })
  near(historicalRisk(curve).worst, 0)
})
test('volatilité échantillon et Sharpe avec taux annuel effectif', () => {
  const values = [100]
  for (let i = 0; i < 30; i++) values.push(values.at(-1) * (i % 2 ? 0.99 : 1.03))
  const r = historicalRisk(series(values), 0.04)
  const sd = 0.02 * Math.sqrt(30 / 29)
  near(r.volatility, sd * Math.sqrt(365))
  near(r.sharpe, (0.01 - (1.04 ** (1 / 365) - 1)) * Math.sqrt(365) / sd)
  assert.equal(historicalRisk(series(values), null).sharpe, null)
})
test('historique court, irrégulier ou constant', () => {
  const points = series(Array(32).fill(100))
  assert.equal(historicalRisk(points).volatility, 0)
  assert.equal(historicalRisk(points).sharpe, null)
  points.splice(15, 1)
  assert.equal(historicalRisk(points).days, 15)
  assert.equal(historicalRisk(points).volatility, null)
  assert.equal(historicalRisk(points.reverse()), null)
  assert.equal(historicalRisk([]), null)
})
