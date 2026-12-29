import test from 'node:test'
import assert from 'node:assert/strict'
import { coverage, probabilityCone, HORIZONS } from '../src/probabilityCone.ts'

function history(n, close = i => i % 2 ? 101 : 100) {
  return Array.from({ length: n }, (_, i) =>
    [new Date(Date.UTC(2023, 0, 1 + i)).toISOString().slice(0, 10), null, null, null, close(i)])
}

test('médiane ancrée à la dernière clôture, bornes ordonnées et dispersion croissante', () => {
  const points = history(100)
  const result = probabilityCone(points)
  assert.deepEqual(result, probabilityCone(points.slice(-64)))
  assert.equal(result.date, points.at(-1)[0])
  assert.deepEqual(result.curve[0], Array(5).fill(101))
  let width = 0
  for (const q of result.curve.slice(1)) {
    assert.equal(q[2], 101)
    assert.ok(q.every((v, i) => Number.isFinite(v) && v > 0 && (!i || v > q[i - 1])))
    assert.ok(q[4] - q[0] > width)
    width = q[4] - q[0]
  }
})

test('écart-type échantillonnal et quantiles lognormaux à 5, 21 et 63 séances', () => {
  // 62 rendements nuls et un rendement logarithmique de 0,1.
  const result = probabilityCone(history(64, i => i === 63 ? 100 * Math.exp(.1) : 100))
  assert.ok(Math.abs(result.sigma - .1 / Math.sqrt(63)) < 1e-14)
  for (const h of HORIZONS) {
    const q = result.curve[h]
    const z = q.map(v => Math.log(v / result.close) / (result.sigma * Math.sqrt(h)))
    assert.deepEqual(z.map(v => +v.toFixed(5)), [-1.64485, -.99446, 0, .99446, 1.64485])
  }
})

test('volatilité nulle pour des clôtures ou des taux constants', () => {
  for (const fn of [() => 45, i => 100 * 1.01 ** i]) {
    const result = probabilityCone(history(64, fn))
    assert.equal(result.sigma, 0)
    assert.ok(result.curve.flat().every(v => v === result.close))
  }
})

test('refus des trous, dates invalides, prix inexploités et valeurs extrêmes', () => {
  for (const p of [null, [], history(63), history(64, i => i % 2 ? 1e90 : 1e-90)]) {
    assert.ok(probabilityCone(p).error)
  }
  for (const bad of [0, -1, null, NaN, Infinity, '10']) {
    const points = history(64)
    points[2][4] = bad
    assert.ok(probabilityCone(points).error)
  }
  for (const date of ['2023-02-29', '2023-01-02', '2023-08-01']) {
    const points = history(64)
    points.at(-1)[0] = date
    assert.ok(probabilityCone(points).error)
  }
})

test('couverture hors échantillon sans cours futurs ni horizon partiel', () => {
  const p = history(74, i => i <= 63 ? 100 : 200)
  assert.equal(coverage(p.slice(0, 68), 5).total, 0)
  assert.deepEqual(coverage(p.slice(0, 69), 5), { total: 1, inner: 0, outer: 0, skipped: 0 })
  assert.deepEqual(coverage(p, 5), { total: 2, inner: 1, outer: 1, skipped: 0 })
  assert.equal(coverage(p, 63).total, 0)
  assert.equal(coverage(p, 0), null)
  p.at(-1)[0] = '2023-07-01'
  assert.deepEqual(coverage(p, 5), { total: 1, inner: 0, outer: 0, skipped: 1 })
})
