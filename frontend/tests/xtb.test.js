import test from 'node:test'
import assert from 'node:assert/strict'
import { preview } from '../src/xtb.js'

const cols = ['Position', 'Symbol', 'Type', 'Volume', 'Open time', 'Open price', 'Commission', 'Close time', 'Close price']
const row = [127, 'TTE.FR', 'Buy', '1,5', new Date('2025-01-02T23:10:00Z'), '55,125', -1, '04.02.2025 09:00', 60]
const sheet = (name, ...rows) => ({ sheet: name, data: [['XTB'], cols, ...rows] })
test('positions ouvertes et clôturées, en-tête décalé, précision et frais', () => {
  const { lots } = preview([sheet('CLOSED POSITIONS HISTORY', row), sheet('OPEN POSITION', [128, 'AAPL.US', 'Buy', 2, '2025-02-12', 30, 0])], 'EUR')
  assert.deepEqual(lots[0], { reference: '127', symbol: 'TTE.PA', quantity: 1.5, fees: 1, entry_price: 55.125, purchase_date: '2025-01-02', close_date: '2025-02-04', close_price: 60 })
  assert.equal(lots[1].symbol, 'AAPL')
  assert.equal(lots[1].close_date, undefined)
})
test('exclusion des ventes partielles et données ambiguës', () => {
  const result = preview([sheet('Closed positions', row, row, [1, 'AAPL.US', 'Sell', 1, '2025-01-01', 1, 0])], 'EUR')
  assert.equal(result.lots.length, 0)
  assert.equal(result.ignored.length, 2)
  assert.equal(preview([sheet('Positions fermées', row)], 'USD').lots.length, 0)
})
test('le journal de trésorerie ne génère pas un achat supplémentaire', () => {
  const result = preview([{ sheet: 'CASH OPERATION HISTORY', data: [['Type', 'Time', 'Amount', 'Symbol'],
    ['Dividend', '2025-01-02', '3,25', 'TTE.FR'], ['Stock purchase', '2025-01-03', -10, 'TTE.FR']] }], 'EUR')
  assert.equal(result.lots.length, 0)
  assert.equal(result.cash[0].amount, 3.25)
  assert.equal(result.cash.length, 2)
})
