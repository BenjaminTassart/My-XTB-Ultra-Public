import test from 'node:test'
import assert from 'node:assert/strict'
import { alertPrice, percentageAlert } from '../src/percentageAlert.js'

test('Seuil fixe dans la devise du lot', () => {
  assert.equal(percentageAlert(600, '10', 'below'), 540)
  assert.equal(percentageAlert(25.5, '2.5', 'above'), 26.1375)
  assert.equal(percentageAlert(10, 125, 'above'), 22.5)
})
test('Rejet des variations impossibles ou perdues à l’arrondi', () => {
  for (const n of ['', 'abc', -1, 0, 100, 120, Infinity])
    assert.equal(percentageAlert(60, n, 'below'), null)
  for (const n of [null, 0, -4, NaN, 1e12, 0.00000001])
    assert.equal(percentageAlert(n, 5, 'above'), null)
})

test('Précision du prix affiché après enregistrement', () => {
  assert.equal(alertPrice(26.1375, 'USD'), '26,1375 USD')
  assert.equal(alertPrice(1e-8, 'GBX'), '0,00000001 GBX')
})
