import test from 'node:test'
import assert from 'node:assert/strict'
import { compare, compareDrawdowns, readIndex } from '../src/benchmark.ts'
import { performance } from '../src/performance.ts'

const first = '2026-01-02', second = '2026-01-03', last = '2026-02-03'
const prices = [[first, 50], [last, 55]]
const data = { currency: 'EUR', items: [], cash: [
  { kind: 'OPEN', currency: 'EUR', day: first, amount: 100 },
  { kind: 'DEPOSIT', currency: 'EUR', day: second, amount: 100 }
] }
const { curve } = performance([first, second, last].map((day, i) => ({ day, net_value: [100, 200, 240][i], verified: true })), data)

test('dépôt pendant une fermeture de marché, sans fausse hausse', () => {
  const points = compare(curve, prices)
  assert.equal(points.length, 2)
  assert.equal(points[1].portfolio, 120)
  assert.ok(Math.abs(points[1].reference - 110) < 1e-8)
})
test('période et dates communes, base recalculée', () => {
  assert.equal(compare(curve, prices, 30), null)
  assert.equal(compare(curve, [[first, 0], [last, 100]]), null)
  assert.equal(compare(curve, [[second, 45], ...prices], 31)[0].portfolio, 100)
  assert.equal(compare([{ day: first, value: 0 }, { day: last, value: 1 }], prices), null)
})
test('import local en euros et rejet des doublons, dates, devises et prix invalides', () => {
  const parse = lines => readIndex('date;close;currency\n' + lines, 'EUR')
  assert.deepEqual(parse(first + ';50,00;EUR\r\n' + last + ';55;EUR'), prices)
  for (const bad of [first + ';10;USD', first + ';-1;EUR', '2026-02-30;1;EUR', first + ';1;EUR\n' + first + ';1;EUR'])
    assert.throws(() => parse(bad))
})

test('baisses maximales aux dates communes, sans utiliser un creux futur ou non partagé', () => {
  const dates = ['2025-12-01', '2025-12-02', '2025-12-03', '2025-12-04', '2025-12-05']
  const curve = [100, 120, 10, 90, 0].map((value, i) => ({ day: dates[i], value }))
  const closes = [[dates[0], 200], [dates[1], 180], [dates[3], 200], [dates[4], 150]]
  const points = compare(curve, closes)
  const r = compareDrawdowns(points, dates[3])
  assert.equal(r.portfolio.worst, -0.25)
  assert.equal(r.portfolio.start, dates[1])
  assert.equal(r.portfolio.trough, dates[3])
  assert.equal(r.reference.start, dates[0])
  assert.equal(r.reference.trough, dates[1])
  assert.ok(Math.abs(r.gap + 0.15) < 1e-10)
  assert.equal(compareDrawdowns(points, dates[4]).portfolio.worst, -1)
  assert.equal(compareDrawdowns(points, dates[0]), null)
  assert.equal(compareDrawdowns(points, dates[2]), null)
  assert.equal(compareDrawdowns(points, dates[1]).portfolio.start, undefined)
  assert.equal(compareDrawdowns(compare(curve, closes, 1), dates[4]).reference.worst, -0.25)
})

test('les apports restent neutralisés dans le drawdown comparé', () => {
  const r = compareDrawdowns(compare(curve, [[first, 100], [second, 85], [last, 100]]), last)
  assert.equal(r.portfolio.worst, 0)
  assert.ok(Math.abs(r.gap - .15) < 1e-10)
})
