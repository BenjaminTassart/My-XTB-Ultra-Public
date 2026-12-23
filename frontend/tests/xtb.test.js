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
test('ventes partielles et reliquat regroupés sans compter deux achats', () => {
  const sold = [...row], remaining = [...row]
  sold[6] = remaining[6] = 0
  sold[3] = 0.1
  remaining[3] = 0.2
  const { lots } = preview([sheet('Closed positions', sold), sheet('Open positions', remaining)], 'EUR')
  assert.equal(lots.length, 1)
  assert.equal(lots[0].quantity, 0.3)
  assert.deepEqual(lots[0].sales, [{ day: '2025-02-04', price: 60, quantity: 0.1 }])
  remaining[5] = 999
  assert.equal(preview([sheet('Closed positions', sold), sheet('Open positions', remaining)], 'EUR').lots.length, 0)
})

const treasury = (...rows) => ({ sheet: 'Cash operation history', data: [
  ['ID', 'Time', 'Type', 'Amount', 'Symbol'], ...rows.map(([id, kind, value]) => [id, '2025-01-05', kind, value, 'TTE.FR'])
] })
test('dépôt, retrait et retenue rapprochée sans doublon de transaction', () => {
  const { flows } = preview([treasury([1, 'Deposit', 100], [2, 'Withdrawal', -10],
    [3, 'Dividende', 12], [4, 'Withholding tax', -3], [5, 'Stock purchase', -20])], 'EUR')
  assert.deepEqual(flows.map(f => f.kind), ['DEPOSIT', 'WITHDRAW', 'DIVIDEND'])
  assert.equal(flows[1].amount, 10)
  assert.equal(flows[2].tax, 3)
  assert.equal(flows[2].symbol, 'TTE.PA')
})
test('exclusion des références répétées, mauvaises devises et retenues ambiguës', () => {
  const sheet = treasury([1, 'Deposit', 5], [1, 'Deposit', 5], [2, 'Withdrawal', 10],
    [3, 'Dividend', 12], [4, 'Withholding tax', -3], [5, 'Withholding tax', -2])
  assert.deepEqual(preview([sheet], 'EUR').flows, [])
  assert.deepEqual(preview([treasury([3, 'Dividend', 12])], 'USD').flows, [])
})
test('une retenue illisible ne produit pas un faux dividende net', () => {
  const result = preview([treasury([1, 'Deposit', 15], [2, 'Dividend', 12], [3, 'Withholding tax', '?'])], 'EUR')
  assert.deepEqual(result.flows.map(f => f.kind), ['DEPOSIT'])
})
