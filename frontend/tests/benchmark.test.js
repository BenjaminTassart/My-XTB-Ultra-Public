import test from 'node:test'
import assert from 'node:assert/strict'
import { compare, readIndex } from '../src/benchmark.js'
import { performance } from '../src/performance.js'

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
