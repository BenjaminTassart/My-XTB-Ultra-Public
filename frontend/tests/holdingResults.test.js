import test from 'node:test'
import assert from 'node:assert/strict'
import { holdingResults } from '../src/holdingResults.ts'
import { portfolioView } from '../src/dashboard.ts'

const lot = { portfolio_name: 'PEA', symbol: 'AAA', currency: 'EUR', quantity: 3, value: 250,
  unrealized: 7, realized: 3, dividends: 2 }

test('agrège le journal net par titre, y compris les ventes partielles et les lots clôturés', () => {
  const items = [lot, { ...lot, quantity: 0, unrealized: null, realized: -4, dividends: 1 },
    { ...lot, symbol: 'BBB', quantity: 0, realized: -32 }]
  const [eur] = holdingResults(items)
  assert.deepEqual(eur.rows, [
    { symbol: 'BBB', count: 1, closed: true, realized: -32, unrealized: 0, dividends: 2, total: -30 },
    { symbol: 'AAA', count: 2, closed: false, realized: -1, unrealized: 7, dividends: 3, total: 9 }
  ])
  assert.equal(eur.total, -21)
  assert.equal(eur.dividends, 5)
  assert.equal(items[0], lot)
  assert.deepEqual(holdingResults([]), [])
})

test('conserve les devises séparées et convertit les pence en livres une seule fois', () => {
  const items = [lot, { ...lot, currency: 'USD', value: 500, unrealized: -3 },
    { ...lot, currency: 'GBX', realized: 150, unrealized: -75, dividends: 25 },
    { ...lot, currency: 'GBP' }]
  const results = holdingResults(items)
  assert.deepEqual(results.map(g => [g.currency, g.total]), [['EUR', 12], ['GBP', 13], ['USD', 2]])
  assert.equal(results[1].rows[0].count, 2)
  assert.equal(results[1].unrealized, 6.25)
})

test('résultat par portefeuille, sans exiger de liquidités ni d’historique', () => {
  const data = { items: [lot, { ...lot, portfolio_name: 'CTO', realized: 100 }], cash: [] }
  assert.equal(holdingResults(data.items)[0].total, 121)
  assert.equal(holdingResults(portfolioView(data, 'PEA').items)[0].total, 12)
  assert.equal(holdingResults(portfolioView(data, 'CTO').items)[0].total, 109)
})

test('un cours périmé ou manquant masque le total, sans effacer les revenus connus', () => {
  for (const patch of [{ stale: true }, { quote_stale: true }, { unrealized: null },
    { error: 'Cours absent' }, { unrealized: NaN }, { unrealized: Infinity }]) {
    const [eur] = holdingResults([lot, { ...lot, ...patch }, { ...lot, symbol: 'BBB' }])
    assert.equal(eur.total, null)
    assert.equal(eur.unrealized, null)
    assert.equal(eur.realized, 9)
    assert.equal(eur.dividends, 6)
    assert.equal(eur.rows[0].total, 12)
    assert.equal(eur.rows[1].total, null)
  }
  assert.equal(holdingResults([{ ...lot, quote_stale: false, stale: true, fx_stale: true }])[0].total, 12)
  assert.equal(holdingResults([{ ...lot, dividends: undefined }])[0].total, null)
  assert.equal(holdingResults([{ ...lot, realized: null }])[0].total, null)
  assert.equal(holdingResults([{ ...lot, realized: -9 }])[0].total, 0)
})
