import test from 'node:test'
import assert from 'node:assert/strict'
import { attribution, performance } from '../src/performance.js'

const first = '2025-01-01', end = '2026-01-01'
const entry = (kind, day, amount, currency = 'EUR') => ({ kind, day, amount, currency })
const data = (...events) => ({ currency: 'EUR', items: [], cash: [entry('OPEN', first, 1000), ...events] })
const rows = value => [{ day: end, net_value: value }, { day: first, net_value: 1000 }]
const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-9)

test('un dépôt seul ne crée aucun gain', () => {
  const r = performance(rows(1500), data(entry('DEPOSIT', end, 500)))
  assert.equal(r.gain, 0)
  assert.equal(r.twr, 0)
  assert.equal(r.xirr, 0)
})
test('retrait, rendement négatif et dates inversées', () => {
  const r = performance(rows(700), data(entry('WITHDRAW', end, 200)))
  near(r.twr, -0.1)
  near(r.xirr, -0.1)
  assert.equal(r.gain, -100)
})
test('capitalisation et dates irrégulières', () => {
  const day = '2025-04-04'
  const r = performance([...rows(1320), { day, net_value: 1200 }], data(entry('DEPOSIT', day, 100)))
  near(r.twr, 0.2)
  near(1000 * (1 + r.xirr) + 100 * (1 + r.xirr) ** (272 / 365), 1320)
})
test('aucun taux inventé si les données manquent', () => {
  for (const d of [data(entry('DEPOSIT', end, 500, 'USD')), data(entry('DEPOSIT', '2025-02-01', 10)),
    { ...data(), cash: [] }, { ...data(), items: [{ currency: 'EUR', purchase_date: null }] }])
    assert.ok(performance(rows(1200), d).reason)
  assert.ok(performance(rows(null), data()).reason)
})
test('guider le premier et le deuxième relevé sans afficher de rendement prématuré', () => {
  const account = { ...data(), today: end }
  const [last, older] = rows(1100)
  assert.match(performance([], account).reason, /deux relevés avec liquidités/)
  assert.match(performance([], { ...account, cash: [] }).reason, /solde initial/)
  const today = performance([last], account)
  assert.match(today.reason, /01\/01\/2026.*remplacera/)
  assert.equal(today.twr, undefined)
  assert.match(performance([older], account).reason, /deuxième relevé/)
  assert.match(performance([last, { ...older, verified: false }], account).reason, /remplacera/)
  assert.match(performance([{ ...last, verified: null }], account).reason, /correction/)
  assert.match(performance([{ ...last, net_value: null }], account).reason, /ne contient pas/)
  assert.match(performance([{ ...last, net_value: 0 }], account).reason, /positif/)
  near(performance([older, last], account).twr, .1)
})
test('le change et le mouvement du titre se compensent', () => {
  const p = { value: 180, quantity: 2, price: 110, remaining_cost: 200 }
  near(attribution(p, 0.9).market, 18)
  near(attribution(p, 0.9).exchange, -18)
  near(attribution(p, 0.9).total, 0)
  assert.equal(attribution(p, 0), null)
  assert.equal(attribution({ ...p, stale: true }, 0.9), null)
})
test('conversion des apports et retraits étrangers sans créer de gain', () => {
  const d = data(entry('DEPOSIT', end, 100, 'USD'), entry('WITHDRAW', end, 20, 'USD'))
  const key = 'USD:' + end
  assert.equal(performance(rows(1072), d).missing, key)
  const r = performance(rows(1072), d, { [key]: { rate: 0.9 } })
  near(r.twr, 0)
  near(r.xirr, 0)
  near(r.gain, 0)
})
test('une correction du journal coupe la période sans fausser les relevés suivants', () => {
  const values = rows(1100)
  values[1].verified = false
  assert.ok(performance(values, data()).reason)
  values.push({ day: '2027-01-01', net_value: 1210, verified: true })
  const r = performance(values, data())
  assert.equal(r.start, end)
  near(r.twr, 0.1)
})
