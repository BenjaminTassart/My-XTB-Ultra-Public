import test from 'node:test'
import assert from 'node:assert/strict'
import { fairValue, initialAssumptions } from '../src/fairValue.js'

const row = { period: 'FY', currency: 'EUR', eps: 5, netIncome: 5000 }
const quote = { currency: 'EUR', price: 80, expires: 130 }
const model = { multiples: [10, 20, 25], quote, asOf: 100 }
const defaults = initialAssumptions(model.multiples)
const run = (inputs = {}, changes = {}, now = 120000) =>
  fairValue(row, { ...model, ...changes }, { ...defaults, ...inputs }, now)

test('trois scénarios ordonnés et décote rapportée à la valeur, y compris les primes', () => {
  const result = run()
  assert.equal(result.simulated, false)
  assert.equal(result.custom, false)
  assert.deepEqual(result.scenarios, [
    { multiple: 10, value: 50, threshold: 40, margin: -.6 },
    { multiple: 20, value: 100, threshold: 80, margin: .2 },
    { multiple: 25, value: 125, threshold: 100, margin: .36 },
  ])
})

test('prix simulé et marge souhaitée restent indépendants des PER et de la valeur', () => {
  const base = run().scenarios
  const simulated = run({ price: '100,00', discount: '12,5' })
  assert.equal(simulated.simulated, true)
  assert.equal(simulated.scenarios[1].margin, 0)
  assert.equal(simulated.scenarios[1].threshold, 87.5)
  assert.deepEqual(simulated.scenarios.map(s => s.value), base.map(s => s.value))
  assert.deepEqual(run({ discount: '0' }).scenarios.map(s => s.threshold), base.map(s => s.value))
  assert.equal(run({ price: '  ' }).price, quote.price)
  assert.deepEqual(initialAssumptions(model.multiples), defaults)
})

test('sans cours récent dans la bonne devise, seuls les seuils et valeurs subsistent', () => {
  for (const q of [null, { ...quote, currency: 'USD' }, { ...quote, expires: NaN },
    ...[0, -1, null, '32', Infinity, NaN].map(price => ({ ...quote, price }))]) {
    const value = run({}, { quote: q })
    assert.equal(value.price, null)
    assert.ok(value.scenarios.every(s => s.threshold > 0 && s.margin === null))
    assert.equal(run({ price: '90' }, { quote: q }).scenarios[1].margin, .1)
  }
  assert.equal(run({}, {}, 129999).price, 80)
  assert.equal(run({}, {}, 130000).price, null)
  assert.equal(run({}, {}, 99999).price, null)
})

test('PER d’exemple, personnalisation et décimales françaises', () => {
  const sample = initialAssumptions(null)
  assert.deepEqual(sample.pe, ['10', '15', '20'])
  assert.equal(run(sample, { multiples: null }).custom, false)
  assert.equal(run({ pe: ['9.5', '12,4', '15'] }).custom, true)
  assert.equal(run({ pe: ['9.5', '12,4', '15'] }).scenarios[1].value, 62)
  assert.deepEqual(initialAssumptions([5, 6.25, 30]).pe, ['5', '6,25', '30'])
})

test('saisies ambiguës, paramètres hors limites et valeurs non finies refusés', () => {
  for (const s of ['', ' ', '-3', '0x10', '3.2,0', 'NaN', 'Infinity', '1e2', '12a']) {
    assert.ok(run({ discount: s }).error)
    assert.ok(run({ pe: [s, '15', '25'] }).error)
    if (s.trim()) assert.ok(run({ price: s }).error)
  }
  for (const pe of [['1', '1', '3'], ['1', '3', '2'], ['1', '2'], ['0', '1', '2'], ['1', '2', '1001']])
    assert.ok(run({ pe }).error)
  assert.ok(run({ price: '0' }).error)
  assert.ok(run({ discount: '100' }).error)
  assert.ok(run({}, { blocked: 'unit' }).error)
  for (const change of [{ period: 'Q4' }, { currency: null }, { netIncome: 0 },
    ...[null, -1, 0, '10', NaN, Infinity, Number.MAX_VALUE].map(eps => ({ eps }))])
    assert.ok(fairValue({ ...row, ...change }, model, defaults, 120000).error)
})
