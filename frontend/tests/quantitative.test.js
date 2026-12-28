import assert from 'node:assert/strict'
import test from 'node:test'
import { analyzeQuantitative } from '../src/quantitative.js'

const series = closes => closes.map((c, i) => [
  new Date(Date.UTC(2025, 0, 1 + i)).toISOString().slice(0, 10), c, c, c, c, 100,
])
const near = (actual, expected) => assert.ok(Math.abs(actual - expected) < 1e-10, `${actual} != ${expected}`)

test('flat series gives zero price return, risk and drawdown, neutral RSI', () => {
  const a = analyzeQuantitative(series(Array(253).fill(100)))
  assert.deepEqual(Object.values(a.returns), [0, 0, 0, 0])
  assert.deepEqual(Object.values(a.volatility), [0, 0])
  assert.deepEqual(Object.values(a.drawdown), [0, 0])
  assert.equal(a.rsi14, 50)
  assert.equal(a.trend, 'mixte')
})

test('increasing and decreasing series describe price trend without a trading signal', () => {
  const closes = Array.from({ length: 253 }, (_, i) => 100 + i)
  const a = analyzeQuantitative(series(closes))
  near(a.returns[21], 352 / 331 - 1)
  assert.equal(a.rsi14, 100)
  assert.equal(a.trend, 'haussière')
  assert.ok(a.distance50 > 0 && a.distance200 > 0)
  const b = analyzeQuantitative(series(closes.reverse()))
  assert.equal(b.rsi14, 0)
  assert.equal(b.trend, 'baissière')
  near(b.drawdown[252], 100 / 352 - 1)
})

test('risk uses chronological peaks, not the extrema in arbitrary order', () => {
  const a = analyzeQuantitative(series([...Array(61).fill(80), 100, 75, 110]))
  near(a.drawdown[63], -0.25)
  assert.equal(a.drawdown[252], null)
})

test('volatility uses sample variance and 252 sessions', () => {
  const values = [100]
  for (let i = 0; i < 20; i++) values.push(values.at(-1) * (i % 2 ? .99 : 1.01))
  const a = analyzeQuantitative(series(values))
  near(a.volatility[20], Math.sqrt(20 * .01 ** 2 / 19 * 252))
  assert.equal(a.volatility[252], null)
})

test('does not extrapolate unavailable history or invent values', () => {
  const a = analyzeQuantitative(series([10, 11]))
  assert.equal(a.observations, 2)
  assert.equal(a.rsi14, null)
  assert.equal(a.trend, null)
  assert.ok(Object.values(a.returns).every(v => v === null))
  assert.ok(Object.values(a.volatility).every(v => v === null))
  assert.ok(Object.values(a.drawdown).every(v => v === null))
  assert.equal(analyzeQuantitative([]), null)
})

test('rejects invalid closes, invalid dates, duplicate and reversed dates', () => {
  for (const c of [0, -1, NaN, Infinity, null, '10']) assert.equal(analyzeQuantitative(series([1, c])), null)
  const points = series([1, 2])
  assert.equal(analyzeQuantitative(points.slice().reverse()), null)
  assert.equal(analyzeQuantitative([points[0], points[0]]), null)
  assert.equal(analyzeQuantitative([['2025-02-30', 1, 1, 1, 1]]), null)
})

test('large chronological gap blocks annualized volatility, not observed price return', () => {
  const points = series(Array(21).fill(100))
  points[0][0] = '2024-12-01'
  const a = analyzeQuantitative(points)
  assert.equal(a.gap, true)
  assert.equal(a.volatility[20], null)
  assert.equal(a.returns[5], 0)
})
