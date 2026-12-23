import test from 'node:test'
import assert from 'node:assert/strict'
import { dividendForecast } from '../src/dividendForecast.js'

const today = '2026-12-23'
const paid = (day, price = 12, fees = 2) => ({ kind: 'DIVIDEND', day, price, fees })
const sale = (day, quantity) => ({ kind: 'SELL', day, quantity })
const lot = { symbol: 'ABC', currency: 'EUR', purchase_date: '2022-01-01', initial_quantity: 10,
  quantity: 10, remaining_cost: 200, movements: [paid('2026-01-10')] }
const run = (...items) => dividendForecast(items, today)

test('12 mois suivants, frais déduits, sans fuite de date future', () => {
  const [g] = run({ ...lot, movements: [paid('2025-12-31'), paid('2026-01-01'), paid(today), paid('2026-12-24')] })
  assert.equal(g.monthly.length, 12)
  assert.equal(g.monthly[0].month, '2027-01')
  assert.equal(g.monthly[11].month, '2027-12')
  assert.equal(g.annual, 20)
  assert.equal(g.positions[0].yieldOnCost, 0.1)
  assert.equal(g.covered, 1)
})
test('ventes partielles avant et après le versement et vente le même jour', () => {
  const [g] = run({ ...lot, quantity: 4, remaining_cost: 80, movements: [
    sale('2026-01-02', 2), paid('2026-02-01'), sale('2026-03-01', 4), paid('2026-03-01'), paid('2026-04-01')] })
  assert.equal(g.annual, 15)
  assert.equal(g.excluded, 1)
  assert.equal(g.positions[0].cost, 80)
})
test('lots sans paiement, achat non daté et position clôturée exclus des projections', () => {
  const [g] = run({ ...lot, quantity: 0 }, { ...lot, movements: [] }, { ...lot, purchase_date: null })
  assert.equal(g.active, 2)
  assert.equal(g.covered, 0)
  assert.equal(g.positions.length, 0)
})
test('agrégation par symbole et séparation des devises', () => {
  const [eur, usd] = run(lot, lot, { ...lot, currency: 'USD', remaining_cost: 0 })
  assert.equal(eur.monthly[0].entries.get('ABC'), 20)
  assert.equal(eur.positions[0].yieldOnCost, 0.05)
  assert.equal(usd.annual, 10)
  assert.equal(usd.positions[0].yieldOnCost, null)
})
test('années closes, trous dans le journal et base nulle', () => {
  const [g] = run({ ...lot, quantity: 0, movements: [paid('2022-02-01', 2), paid('2023-02-01'),
    paid('2024-02-01', 17), paid('2025-02-01', 32), paid(today)] })
  assert.deepEqual(g.years.map(y => y.change), [1, 0.5, null, null])
  const [gap] = run({ ...lot, movements: [paid('2023-01-01'), paid('2025-01-01')] })
  assert.equal(gap.years[0].change, null)
})
test('février bissextile et correspondance des mois', () => {
  const [g] = dividendForecast([{ ...lot, movements: [paid('2024-02-29')] }], '2024-04-20')
  assert.equal(g.monthly.find(m => m.month === '2025-02').total, 10)
  assert.equal(g.monthly[0].month, '2024-05')
})
