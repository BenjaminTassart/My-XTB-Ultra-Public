import test from 'node:test'
import assert from 'node:assert/strict'
import { money } from '../src/format.ts'
import { netMargin, marginChange, series } from '../src/statements.ts'

const row = { currency: 'EUR', date: '2026-09-30', revenue: 200, netIncome: 25, period: 'Q3' }
const former = { ...row, date: '2026-06-30', netIncome: -10, period: 'Q2' }

test('marge nette, résultat nul, perte et base inutilisable', () => {
  assert.equal(netMargin(row), 12.5)
  assert.equal(netMargin(former), -5)
  assert.equal(netMargin({ ...row, netIncome: 0 }), 0)
  for (const change of [{ revenue: 0 }, { revenue: null }, { revenue: -2 }, { netIncome: null },
    { netIncome: Infinity }, { revenue: Number.MIN_VALUE }]) assert.equal(netMargin({ ...row, ...change }), null)
})

test('variation en points sur un an en priorité, sinon sur le trimestre voisin', () => {
  const prior = { ...row, netIncome: 20, date: '2025-09-30' }
  const last = { ...row, yearAgoDate: prior.date }
  assert.deepEqual(marginChange([last, former, prior], 0, 'quarter'), { points: 2.5, annual: true })
  assert.deepEqual(marginChange([row, former], 0, 'quarter'), { points: 17.5, annual: false })
  assert.deepEqual(marginChange([row, prior], 0, 'annual'), { points: 2.5, annual: true })
  for (const bad of [{ ...former, currency: 'USD' }, { ...former, date: '2025-03-31' }, { ...former, revenue: 0 }])
    assert.equal(marginChange([row, bad], 0, 'quarter'), null)
  assert.equal(marginChange([row], 0, 'quarter'), null)
})

test('échelle commune incluant zéro, séquence chronologique et valeurs absentes distinctes du zéro', () => {
  const blank = { ...former, date: '2026-03-31', netIncome: null }
  const data = [row, former, blank]
  const bars = series(data, 'netIncome')
  const [missing, loss, gain] = bars.points
  assert.equal(missing.value, null)
  assert.equal(missing.height, undefined)
  assert.equal(loss.top, bars.zero)
  assert.ok(Math.abs(gain.top) < 1e-10)
  assert.ok(Math.abs(loss.height + gain.height - 100) < 1e-10)
  assert.equal(data[0].date, row.date)
  for (const v of [0, -10, 10]) {
    const { points, zero } = series(data.map(r => ({ ...r, netIncome: v })), 'netIncome')
    assert.ok(Number.isFinite(zero) && points.every(p => p.height >= 0 && p.top + p.height <= 100))
  }
})

test('aucun rapprochement de montants dans des devises différentes ni appel si série absente', () => {
  const usd = { ...former, currency: 'USD' }
  assert.equal(series([row, usd], 'revenue'), null)
  assert.equal(series([row, former], 'eps'), null)
  assert.equal(series([{ ...row, currency: null }, former], 'revenue'), null)
  const prior = { ...row, date: '2025-09-30' }
  assert.deepEqual(series([row, usd, prior], 'revenue').points.map(r => r.value), [200, null, 200])
  assert.deepEqual(series([row, usd], 'margin').points.map(r => r.value), [-5, 12.5])
})


test('le bénéfice par action conserve les décimales publiées et le prix garde son format', () => {
  assert.match(money(-0.0165, 'EUR', 4), /-0,0165/)
  assert.match(money(1.388, 'GBP', 4), /1,388/)
  assert.match(money(1.388, 'GBP'), /1,39/)
})
