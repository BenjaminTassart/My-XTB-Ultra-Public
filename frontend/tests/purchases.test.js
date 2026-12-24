import test from 'node:test'
import assert from 'node:assert/strict'
import { purchasesHeader, previewPurchases } from '../src/purchases.js'
import { portfolioHoldings, allocation } from '../src/dashboard.js'

const buy = '2025-01-03;MC.PA;2;500,50;EUR;1'
const read = rows => previewPurchases(purchasesHeader + '\r\n' + rows.join('\r\n'), '2026-01-01')

test('aperçu CSV avant envoi et doublons équivalents sans arrondir les fractions', () => {
  const result = read([buy, '2025-01-03;mc.pa;2.0;500.5;eur;1.00', '2025-01-03;MSFT;0,000003;2;USD;0'])
  assert.deepEqual(result.duplicates, [null, 2, null])
  assert.equal(result.unique, 2)
  assert.equal(result.rows[2].quantity, '0.000003')
  assert.equal(result.rows[0].entry_price, '500.50')
})

test('contrôles CSV locaux et numéros de ligne', () => {
  for (const invalid of ['2025-02-29;A;1;2;EUR;0', '2026-03-01;A;2;3;USD;1', '2024-01-01;A;0;1;EUR;2',
    '2024-01-01;A;1;1;EUR;-2', '2024-01-01;A;0xa;1;EUR;0', '2024-01-01;A;1;1;AAA;0'])
    assert.throws(() => read([buy, invalid]), /ligne 3/)
  assert.throws(() => read(Array(51).fill(buy)))
})

test('les montants et la fraîcheur se limitent aux lots du portefeuille sélectionné', () => {
  const all = { complete: false, cash_total: 200, stale: true, currency: 'EUR', items: [
    { symbol: 'A', value: 30, portfolio_name: 'PEA' }, { symbol: 'A', value: 60, portfolio_name: 'PEA' },
    { symbol: 'B', value: 10, portfolio_name: 'PEA' }, { symbol: 'C', value: null, stale: true },
  ] }
  assert.equal(portfolioHoldings(all, ''), all)
  const pea = portfolioHoldings(all, 'PEA')
  assert.equal(pea.total, 100)
  assert.equal(pea.stale, false)
  assert.equal(pea.cash_total, undefined)
  assert.equal(allocation(pea)[0].weight, .9)
  assert.equal(portfolioHoldings(all, 'Principal').total, null)
})
