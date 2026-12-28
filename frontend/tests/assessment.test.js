import test from 'node:test'
import assert from 'node:assert/strict'
import { assessmentPeriods, performance } from '../src/performance.js'
import { concentration, historicalRisk, simulateDrop } from '../src/risk.js'
import { portfolioView } from '../src/dashboard.js'

const near = (a, b) => assert.ok(Number.isFinite(a) && Math.abs(a - b) < 1e-9, a + ' ≠ ' + b)
const day = i => new Date(Date.UTC(2025, 0, i + 1)).toISOString().slice(0, 10)
const row = (i, net_value) => ({ day: day(i), net_value, verified: true })
const entry = (i, kind, amount) => ({ currency: 'EUR', day: day(i), kind, amount })
const account = { currency: 'EUR', items: [], cash: [entry(0, 'OPEN', '100')] }
const values = Array.from({ length: 401 }, (_, i) => row(i, 100 + i))

test('périodes calculées depuis le dernier relevé, sans muter les données', () => {
  const rows = [...values].reverse()
  assert.deepEqual(assessmentPeriods(rows, account).map(([id]) => id), [7, 30, 90, 365, 0])
  for (const days of [7, 30, 90, 365, 0]) {
    const n = days || 400
    const r = performance(rows, account, {}, days)
    assert.equal(r.start, day(400 - n))
    assert.equal(r.end, day(400))
    near(r.gain, n)
    near(r.twr, 500 / (500 - n) - 1)
    near(r.xirr, (500 / (500 - n)) ** (365 / n) - 1)
    assert.equal(r.curve[0].value, 100)
    assert.equal(historicalRisk(r.curve).worst, 0)
  }
  assert.equal(rows[0].day, day(400))
})

test('apports au début et pendant la fenêtre, retrait, taux hors période et sommet antérieur', () => {
  const data = { ...account, cash: [...account.cash, { ...entry(2, 'DEPOSIT', 5), currency: 'USD' },
    entry(3, 'DEPOSIT', 50), entry(4, 'DEPOSIT', 100), entry(5, 'WITHDRAW', 50)] }
  const rows = [row(0, 500), row(2, 50), row(3, 100), row(4, 240), row(5, 130), row(10, 143)]
  assert.equal(performance(rows, data).missing, 'USD:' + day(2))
  const r = performance(rows, data, {}, 7)
  const risk = historicalRisk(r.curve)
  near(r.twr, -.01)
  near(r.gain, -7)
  near(risk.worst, -.25)
  near(risk.current, -.175)
  assert.equal(risk.start, day(4))
  assert.equal(risk.missingDays, 4)
  assert.equal(risk.days, 0)
  assert.equal(risk.volatility, null)
})

test('corrections, jours absents et dernière ouverture limitent les choix', () => {
  const rows = [...values, { ...row(401, 200), verified: false }, row(402, 100), row(403, 103)]
  assert.deepEqual(assessmentPeriods(rows, account), [[0, 'Tout']])
  assert.equal(performance(rows, account).corrected, true)
  near(performance(rows, account).twr, .03)
  const withOpening = { ...account, cash: [...account.cash, { ...entry(390, 'OPEN', 0), currency: 'USD' }] }
  assert.deepEqual(assessmentPeriods(values, withOpening).map(([id]) => id), [7, 0])
  assert.deepEqual(assessmentPeriods([row(0, 50), row(399, 55), row(400, 56)], account).map(([id]) => id), [7, 0])
  assert.deepEqual(assessmentPeriods([], account), [[0, 'Tout']])
})

test('pas de chiffres sur des dates ou des flux incohérents', () => {
  for (const invalid of [row(0, 120), { ...row(3, 140), day: '2025-02-29' }, { day: 'date' }])
    assert.ok(performance([row(0, 100), invalid], account).reason)
  for (const e of [entry(1, 'WITHDRAW', 10), entry(2, 'DEPOSIT', 'abc'), entry(2, 'DEPOSIT', -10)]) {
    const r = performance([row(0, 100), row(2, 90)], { ...account, cash: [...account.cash, e] })
    assert.ok(r.reason && !r.curve)
  }
})

test('un compte ouvert à zéro commence au premier financement et conserve une perte totale', () => {
  const data = { ...account, cash: [entry(0, 'OPEN', 0), entry(2, 'DEPOSIT', 100)] }
  const rows = [row(0, 0), row(1, 0), row(2, 100)]
  assert.equal(performance(rows, data).twr, undefined)
  const funded = performance([...rows, row(3, 110)], data)
  assert.equal(funded.start, day(2))
  near(funded.twr, .1)
  const lost = performance([...rows, row(3, 0)], data)
  assert.equal(lost.twr, -1)
  assert.equal(historicalRisk(lost.curve).worst, -1)
})

test('récupération du creux, écart au sommet suivant et perte totale', () => {
  const curve = [100, 120, 90, 100, 119.99999999999999, 96].map((value, i) => ({ day: day(i), value }))
  const r = historicalRisk(curve)
  near(r.worst, -.25)
  assert.equal(r.recovery, day(4))
  assert.equal(r.recoveryDays, 2)
  near(r.current, -.2)
  assert.equal(r.belowDays, 1)
  near(r.rebound, .25)
  const full = historicalRisk([...curve, { day: day(10), value: 0 }])
  assert.equal(full.worst, -1)
  assert.equal(full.rebound, null)
  assert.equal(full.recoveryDays, null)
  assert.equal(full.belowDays, 6)
})

const data = { ...account, complete: true, total: 400, net_value: 500, cash_total: 100,
  cash: [{ ...account.cash[0], portfolio_name: 'PEA' }],
  items: ['AAA', 'AAA', 'BBB'].map((symbol, i) => ({
    symbol, value: [200, 100, 100][i], currency: 'EUR', portfolio_name: 'PEA', purchase_date: day(0)
  })) }

test('stress par symbole, tous les titres, avec ou sans liquidités', () => {
  const info = concentration(data)
  assert.deepEqual(simulateDrop(data, info, 'AAA', .1), { loss: 30, remaining: 470, impact: .06, withCash: true })
  assert.equal(simulateDrop(data, info, 'BBB', .1).loss, 10)
  assert.equal(simulateDrop(data, info, '', 1).remaining, 100)
  assert.equal(simulateDrop(data, info, 'absent', .1), null)
  for (const bad of [NaN, -1, 1.1]) assert.equal(simulateDrop(data, info, '', bad), null)
  for (const patch of [{ cash_stale: true }, { cash: [] }, { cash_total: null }, { net_value: null }]) {
    assert.deepEqual(simulateDrop({ ...data, ...patch }, info, '', .2),
      { loss: 80, remaining: 320, impact: .2, withCash: false })
  }
  assert.equal(simulateDrop({ ...data, cash_total: -400, net_value: 0 }, info, '', .1).impact, null)
})

test('les cours périmés et les autres portefeuilles ne contaminent pas le bilan individuel', () => {
  const other = { ...data.items[0], portfolio_name: 'CTO', fx_stale: true }
  const all = { ...data, items: [...data.items, other], total: 600 }
  assert.equal(concentration(all), null)
  const selected = portfolioView(all, 'PEA')
  near(concentration(selected).largest.weight, .75)
  assert.equal(concentration(portfolioView(all, 'CTO')), null)
  assert.ok(performance(values, all).reason)
  near(performance(values, selected).twr, 4)
})

test('décompose la valeur au début et à la fin de la fenêtre, mouvements au taux historique', () => {
  const rows = [row(0, 100), row(3, 125), row(4, 225), row(10, 180)]
  const data = { ...account, cash: [...account.cash, entry(3, 'DEPOSIT', 25),
    { ...entry(4, 'DEPOSIT', 100), currency: 'USD' }, entry(10, 'WITHDRAW', 50), entry(11, 'DEPOSIT', 200)] }
  const rates = { ['USD:' + day(4)]: { rate: 0.9 } }
  const r = performance(rows, data, rates, 7)
  assert.deepEqual([r.startValue, r.deposits, r.withdrawals, r.gain, r.endValue], [125, 90, 50, 15, 180])
  near(r.twr, 230 / 215 - 1)
  const all = performance(rows, data, rates)
  assert.equal(all.deposits, 115)
  assert.equal(all.startValue + all.deposits - all.withdrawals + all.gain, all.endValue)
  assert.equal(all.gain, r.gain)
})

test('reprise après le dernier flux sans relevé, sans extrapolation ni change inutile', () => {
  const data = { ...account, cash: [...account.cash, entry(6, 'WITHDRAW', 50),
    { ...entry(2, 'DEPOSIT', 25), currency: 'USD' }, entry(7, 'DEPOSIT', 10),
    entry(8, 'DEPOSIT', 50), entry(20, 'WITHDRAW', 123)] }
  const rows = [row(0, 1000), row(3, 900), row(7, 100), row(8, 150), row(12, 135), row(16, 150)]
  const r = performance(rows, data)
  assert.equal(r.gap, day(6))
  assert.equal(r.start, day(7))
  assert.equal(r.deposits, 50)
  assert.equal(r.withdrawals, 0)
  assert.equal(r.gain, 0)
  near(r.twr, 0)
  near(r.xirr, 0)
  near(historicalRisk(r.curve).worst, -.1)
  assert.deepEqual(assessmentPeriods(rows, data).map(([id]) => id), [7, 0])
  const week = performance(rows, data, {}, 7)
  assert.equal(week.gap, undefined)
  assert.equal(week.start, day(12))
  near(week.twr, 150 / 135 - 1)
  const pending = performance(rows.slice(0, 3), data)
  assert.match(pending.reason, /07\/01\/2025.*deux relevés/)
  assert.equal(pending.curve, undefined)
})

test('après un flux sans relevé, les corrections du journal et le change restent contrôlés', () => {
  const data = { ...account, cash: [...account.cash, entry(1, 'DEPOSIT', 20),
    { ...entry(5, 'WITHDRAW', 10), currency: 'USD' }] }
  const rows = [row(0, 100), row(2, 120), { ...row(3, 150), verified: false }, row(4, 150), row(5, 141)]
  assert.equal(performance(rows, data).missing, 'USD:' + day(5))
  const r = performance(rows, data, { ['USD:' + day(5)]: { rate: .9 } })
  assert.equal(r.start, day(4))
  assert.equal(r.corrected, true)
  assert.equal(r.gap, undefined)
  near(r.twr, 0)
})
