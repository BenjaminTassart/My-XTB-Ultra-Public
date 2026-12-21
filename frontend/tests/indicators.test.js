import assert from 'node:assert/strict'
import test from 'node:test'
import { rsi } from '../src/indicators.js'

test('RSI neutre après 14 variations nulles', () => {
  const values = rsi(Array(20).fill(10))
  assert.deepEqual(values.slice(0, 14), Array(14).fill(null))
  assert.deepEqual(values.slice(14), Array(6).fill(50))
})

test('RSI en hausse et en baisse continues', () => {
  const values = Array.from({ length: 20 }, (_, i) => i)
  assert.equal(rsi(values).at(-1), 100)
  assert.equal(rsi(values.reverse()).at(-1), 0)
})
