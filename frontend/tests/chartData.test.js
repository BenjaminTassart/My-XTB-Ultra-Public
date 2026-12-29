import test from 'node:test'
import assert from 'node:assert/strict'
import { candleData, groupEvents, lineData, zoomRange } from '../src/chartData.ts'
import { dailyIndicators, priceWindow } from '../src/historyWindow.ts'

const points = [
  ['2026-01-05', 9, 12, 8, 10, 0],
  ['2026-01-07', 10, 14, 9, 12, 45],
  ['2026-01-12', 12, 16, 11, 13, 30],
  ['2026-01-13', 13, 17, 12, 16, null],
]
const view = id => priceWindow(points, { id, start: 0 }, 2, dailyIndicators(points)).rows

test('mêmes prix et dates pour le SVG et la vue interactive, volume sans conversion', () => {
  const rows = view('Tout')
  assert.deepEqual(candleData(rows)[1], { time: '2026-01-07', open: 20, high: 28, low: 18, close: 24 })
  assert.deepEqual(lineData(rows, 'c').map(r => r.value), rows.map(r => r.c))
  assert.equal(lineData(rows, 'volume')[0].value, 0)
  assert.deepEqual(lineData(rows, 'volume')[3], { time: '2026-01-13' })
  assert.deepEqual(lineData(rows, 'rsi')[0], { time: '2026-01-05' })
})

test('volumes hebdomadaires incomplets et événements sans séance non déplacés', () => {
  const rows = view('5A')
  assert.deepEqual(rows.map(r => r.volume), [45, null])
  const buy = { day: '2026-01-05', kind: 'BUY' }
  const dividend = { day: '2026-01-07', kind: 'DIVIDEND' }
  const sale = { day: '2026-01-13', kind: 'SELL' }
  const missing = { day: '2026-01-06', kind: 'SELL' }
  assert.deepEqual(groupEvents(rows, points, [sale, missing, dividend, buy]), [[buy, dividend], [sale]])
  assert.deepEqual(groupEvents(rows.slice(1), points, [buy]), [[]])
})

test('zoom centré, borné aux observations sur les deux bords et les très petites séries', () => {
  assert.deepEqual(zoomRange({ from: 0, to: 20 }, 40, .5), { from: 5, to: 15 })
  assert.deepEqual(zoomRange({ from: -10, to: 12 }, 2, .5), { from: -.5, to: 1.5 })
  assert.deepEqual(zoomRange({ from: 10, to: 20 }, 20, 2), { from: -.5, to: 19.5 })
})
