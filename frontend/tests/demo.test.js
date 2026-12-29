import test from 'node:test'
import assert from 'node:assert/strict'
import { market, crossings } from '../src/demo.ts'
import { backtest } from '../src/backtest.ts'

test('marché reproductible, scénarios distincts et positions cohérentes', () => {
  const rows = market('up')
  assert.deepEqual(rows, market('up'))
  assert.ok(rows.every(r => r.value === r.last * r.units && r.last > r.points[0][4]))
  assert.ok(market('down').every(r => r.last < r.points[0][4]))
  assert.ok(backtest(market('volatile')[0].points).selected)
  assert.ok(backtest(market('gap')[0].points).error)
  assert.deepEqual(market('outage'), [])
})

test('franchissements locaux, sans répétition au-dessus du seuil', () => {
  const points = [1, 2, 3, 1, 3].map((v, i) => [i, v, v, v, v])
  assert.deepEqual(crossings(points, 2), [1, 4])
  assert.equal(crossings(points, 0), null)
})
