import test from 'node:test'
import assert from 'node:assert/strict'
import { portfolioView, portfolioNames, missingBalances } from '../src/dashboard.js'
import { performance } from '../src/performance.js'
import { assignCash, cashUnits, remainingText } from '../src/cash.js'

const day = '2025-01-03'
const lot = { portfolio_name: 'PEA', currency: 'EUR', purchase_date: day, value: 500 }
const opening = { kind: 'OPEN', currency: 'EUR', day, amount: '100.1000', portfolio_name: 'Titres' }
const common = { ...opening, currency: 'GBP', portfolio_name: null }
const data = {
  currency: 'EUR', items: [lot], total: 500, complete: true, today: day,
  cash: [opening, common], balances: { EUR: 100.1, GBP: 100.1 },
  accounts: [
    { portfolio_name: 'Titres', cash_total: 100.1, net_value: 100.1, balances: { EUR: 100.1 } },
    { portfolio_name: 'PEA', cash_total: 0, net_value: 500, balances: {} },
  ],
}

test('le sélecteur inclut les comptes avec uniquement des liquidités, sans attribuer les anciennes écritures', () => {
  assert.deepEqual(portfolioNames(data), ['PEA', 'Titres'])
  assert.equal(portfolioView(data, ''), data)
  assert.deepEqual(portfolioNames({ ...data, history_names: ['Ancien', 'PEA'] }), ['Ancien', 'PEA', 'Titres'])
  const cash = portfolioView(data, 'Titres')
  assert.deepEqual(cash.cash, [opening])
  assert.equal(cash.net_value, 100.1)
  assert.equal(cash.total, 0)
  assert.equal(cash.items.length, 0)
  const pea = portfolioView(data, 'PEA')
  assert.deepEqual(pea.cash, [])
  assert.equal(pea.net_value, 500)
  assert.equal(pea.today, day)
})

test('le rendement global exige une ouverture pour chaque couple portefeuille et devise', () => {
  assert.deepEqual(missingBalances(data), ['PEA · EUR'])
  assert.ok(performance([], data).reason.includes('chaque portefeuille'))
  assert.deepEqual(missingBalances({ ...data, items: [{ ...lot, currency: 'GBX' }] }), [])
  assert.deepEqual(missingBalances({ ...data, cash: [{ ...opening, portfolio_name: 'PEA' }] }), [])
})

test('les dépôts d’un autre portefeuille sont absents du rendement et du gain sélectionnés', () => {
  const deposit = { ...opening, kind: 'DEPOSIT', day: '2025-01-05', amount: '800' }
  const portfolio = { ...data, cash: [opening, { ...opening, portfolio_name: 'PEA' }, deposit] }
  const points = [{ day, net_value: 500, verified: true }, { day: '2025-01-05', net_value: 505, verified: true }]
  const result = performance(points, portfolioView(portfolio, 'PEA'))
  assert.equal(result.gain, 5)
  assert.ok(Math.abs(result.twr - 0.01) < 1e-10)
  assert.equal(performance(points, portfolioView(portfolio, 'Titres')).gain, -795)
})

test('les parts sont exactes à quatre décimales même au-delà des entiers sûrs de Number', () => {
  assert.equal(cashUnits('999999999999,9999'), 9999999999999999n)
  assert.equal(remainingText(-1n), '−0,0001')
  for (const bad of ['', '1,00001', '-1', 'NaN', '1e10']) assert.equal(cashUnits(bad), null)
  const names = ['A', 'B', 'C']
  const required = new Set(['A', 'B'])
  const amounts = new Map([['A', '0,1']])
  assert.equal(assignCash(opening, names, required, amounts), null)
  amounts.set('B', '100.0001')
  assert.equal(assignCash(opening, names, required, amounts).remaining, -1n)
  amounts.set('B', '100')
  assert.deepEqual(assignCash(opening, names, required, amounts), {
    shares: [{ name: 'A', amount: '0.1' }, { name: 'B', amount: '100' }], remaining: 0n,
  })
})
