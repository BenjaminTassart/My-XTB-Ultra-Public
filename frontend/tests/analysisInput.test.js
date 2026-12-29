import test from 'node:test'
import assert from 'node:assert/strict'
import { technicalInput } from '../src/analysisInput.js'
import { analyzeQuantitative } from '../src/quantitative.ts'

const points = Array.from({ length: 250 }, (_, i) =>
  [new Date(Date.UTC(2025, 0, i + 1)).toISOString().slice(0, 10), 1, 1, 1, 100 + i, 50])
const history = { source: 'fmp', points }

test('transmet les indicateurs existants sans cours complets ni données privées', () => {
  const q = analyzeQuantitative(points)
  const data = technicalInput({ ...history, alerts: [123], lots: ['privé'], favorite: true })
  assert.deepEqual(data, { source: 'fmp', date: q.date, close: 349, rsi14: q.rsi14, return21: q.returns[21],
    drawdown63: q.drawdown[63], volatility20: q.volatility[20], distance50: q.distance50,
    distance200: q.distance200, trend: q.trend })
})

test('ignore les séries périmées, trouées, trop courtes ou sans fournisseur reconnu', () => {
  for (const change of [{ stale: true }, { points: points.slice(0, 14) }, { source: 'autre' },
    { points: points.slice(0, 30).concat(points.slice(60)) }]) {
    assert.equal(technicalInput({ ...history, ...change }), null)
  }
  assert.equal(technicalInput(null), null)
})
