import test from 'node:test'
import assert from 'node:assert/strict'
import { coverage, previousDay } from '../src/reconstruction.ts'
import { performance } from '../src/performance.ts'

const data = { items: [], currency: 'EUR', cash: [{ kind: 'OPEN', currency: 'EUR', day: '2024-02-28' }] }
const rows = [
  { day: '2024-02-28', net_value: 100, source: 'reconstructed', verified: true },
  { day: '2024-02-29', net_value: 90, source: 'reconstructed', verified: false },
  { day: '2024-03-01', net_value: 120, verified: true },
]

test('fenêtre UTC, année bissextile et corrections', () => {
  assert.equal(previousDay('2024-03-01'), '2024-02-29')
  assert.equal(previousDay('2025-01-01'), '2024-12-31')
  assert.deepEqual(coverage(data, rows, 365, '2024-03-02'),
    { start: '2024-02-28', total: 4, missing: 1, revised: 1, covered: 2, protectedCount: 0 })
  assert.equal(coverage(data, rows, 2, '2024-03-02').revised, 0)
  assert.ok(coverage(data, [], 90, '2024-01-01').empty)
  assert.ok(coverage({ ...data, items: [{}] }, [], 90, '2024-03-01').undated)
})

test('le bilan indique les reconstitutions utilisées et exclut le journal modifié', () => {
  assert.ok(performance(rows, data).reason)
  const result = performance(rows.map(r => ({ ...r, verified: true })), data)
  assert.equal(result.rebuilt, 2)
  assert.equal(result.gain, 20)
})

test('les relevés d’origine devenus invalides restent séparés des jours à remplir', () => {
  const plan = coverage(data, rows.map(i => ({ ...i, source: 'close' })), 90, '2024-03-01')
  assert.equal(plan.covered, 2)
  assert.equal(plan.protectedCount, 1)
  assert.equal(plan.missing + plan.revised, 0)
})
