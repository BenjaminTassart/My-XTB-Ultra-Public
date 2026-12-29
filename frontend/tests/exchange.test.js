import test from 'node:test'
import assert from 'node:assert/strict'
import { readRate } from '../src/exchange.ts'

test('Le change conserve la date et le signal de péremption', () => {
  const rate = { date: '2024-02-29', rate: 1.12, stale: true }
  assert.deepEqual(readRate({ ...rate, from: 'EUR', to: 'USD' }, 'EUR', 'USD'), rate)
})

test('Un taux aberrant, mal daté ou inversé ne doit pas alimenter le cache', () => {
  for (const patch of [{ rate: 0 }, { rate: -1 }, { rate: Infinity }, { rate: '1' },
    { date: '2025-02-29' }, { date: '2999-01-01' }, { from: 'GBP' }, { to: 'EUR' }, { stale: 'false' }]) {
    assert.throws(() => readRate({ rate: 1, date: '2024-01-01', ...patch }, 'EUR', 'USD'))
  }
})
