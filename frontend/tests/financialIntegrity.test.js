import test from 'node:test'
import assert from 'node:assert/strict'
import { historicalRate } from '../src/exchange.ts'
import { readHistory, readStock } from '../src/marketValidation.ts'
import { money, signedPct, pct, quantity } from '../src/format.ts'
import { performance } from '../src/performance.ts'

const row = ['2025-01-03', 10, 20, 5, 11, null]
const history = { symbol: 'AAPL', source: 'fmp', points: [row], stale: true }

test('historique daté, unique, ordonné et cohérent', () => {
  assert.deepEqual(readHistory(history, 'AAPL'), history)
  assert.throws(() => readHistory(history, 'NVDA'))
  for (const points of [[], [row, row], [row, ['2025-01-01', ...row.slice(1)]],
    [['2025-02-29', ...row.slice(1)]], [['2999-01-01', ...row.slice(1)]],
    [[row[0], 10, 20, 5, 21, null]], [[...row.slice(0, 5), -1]]]) {
    assert.throws(() => readHistory({ ...history, points }, 'AAPL'))
  }
})

test('contrôler le titre, le cours, la devise et la variation', () => {
  const stock = { symbol: 'AAPL', price: 42, currency: 'USD', changePercent: 0 }
  assert.equal(readStock(stock, 'AAPL').changePercent, 0)
  for (const bad of [{ symbol: 'NVDA' }, { price: true }, { price: 0 }, { price: Infinity },
    { changePercent: -100 }, { currency: 'US' }, { volume: -1 }]) {
    assert.throws(() => readStock({ ...stock, ...bad }, 'AAPL'))
  }
})

test('limiter le report des taux historiques à sept jours, sans anticipation', () => {
  const fx = { from: 'USD', to: 'EUR', rate: 0.9, date: '2025-01-01' }
  const read = data => historicalRate(data, 'USD', 'EUR', '2025-01-08')
  assert.equal(read(fx).rate, 0.9)
  for (const bad of [{ date: '2024-12-31' }, { date: '2025-01-09' }, { stale: true },
    { from: 'GBP' }, { to: 'USD' }, { rate: 0 }]) assert.throws(() => read({ ...fx, ...bad }))
  assert.throws(() => read({ rate: 1, date: fx.date }))
})

test('les montants invalides restent distincts de zéro', () => {
  for (const format of [money, signedPct, pct, quantity]) {
    assert.notEqual(format(0), '—')
    for (const bad of [Infinity, NaN, -Infinity, null]) assert.equal(format(bad), '—')
  }
})

test('un montant booléen ne peut pas créer un dépôt de 1 euro', () => {
  const rows = [{ day: '2025-01-01', net_value: 100 }, { day: '2025-01-02', net_value: 101 }]
  const run = amount => performance(rows, { currency: 'EUR', items: [], cash: [
    { day: rows[0].day, currency: 'EUR', amount: 100, kind: 'OPEN' },
    { day: rows[1].day, currency: 'EUR', amount, kind: 'DEPOSIT' }] })
  assert.ok(run(true).reason)
  assert.equal(run('1').gain, 0)
})
