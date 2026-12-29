import test from 'node:test'
import assert from 'node:assert/strict'
import { compareQuotes } from '../src/quoteComparison.ts'

const now = Date.parse('2026-12-29T15:00:00Z')
const ago = seconds => new Date(now - seconds * 1000).toISOString()
const stock = { symbol: 'AAPL', price: 100, currency: 'USD', quote_source: 'fmp', market_time: ago(0) }
const peer = { symbol: 'AAPL', price: 101, currency: 'USD', source: 'twelvedata', market_time: ago(10) }
const compare = (other, base = {}) => compareQuotes({ ...stock, ...base }, { ...peer, ...other }, now)

test('écarts signés et seuil de 1 % des deux côtés', () => {
  for (const price of [99, 100, 100.5, 101]) {
    const result = compare({ price })
    assert.equal(result.gap, price - 100)
    assert.equal(result.warning, Math.abs(price - 100) >= 1)
  }
  assert.equal(compare({ price: 50.5 }, { price: 50 }).gap, 1)
})

test('interdire les cours périmés, décalés ou sans heure', () => {
  assert.ok(compare({ market_time: ago(300) }))
  for (const market_time of [ago(301), ago(-1), undefined, '2026-12-29', '2026-12-29T15:00:00']) {
    assert.equal(compare({ market_time }), null)
  }
  assert.equal(compare({}, { market_time: undefined }), null)
  assert.equal(compare({ market_time: ago(1801) }, { market_time: ago(1801) }), null)
  assert.equal(compare({}, { quote_stale: true }), null)
})

test('mêmes devise et titre, données valides et sources distinctes', () => {
  for (const bad of [{ symbol: 'NVDA' }, { price: NaN }, { price: -1 }, { price: 0 }, { price: true }, { currency: 'EUR' }]) {
    assert.equal(compare(bad), null)
    assert.equal(compare({}, bad), null)
  }
  assert.equal(compare({}, { quote_source: 'twelvedata' }), null)
  assert.ok(compare({ source: 'iex' }, { quote_source: 'twelvedata' }))
})

test('ne pas mélanger deux dates de marché à New York', () => {
  assert.equal(compareQuotes({ ...stock, market_time: '2026-12-29T04:59:59Z' },
    { ...peer, market_time: '2026-12-29T05:00:00Z' }, Date.parse('2026-12-29T05:00:01Z')), null)
})
