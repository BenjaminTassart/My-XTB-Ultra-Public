import assert from 'node:assert/strict'
import test from 'node:test'
import { dailyIndicators, monthsBefore, priceWindow, windows } from '../src/historyWindow.js'

const point = (day, close) => [day, close - 1, close + 2, close - 3, close, 1000]

test('périodes calendaires, mois courts et années bissextiles', () => {
  assert.equal(monthsBefore('2024-03-31', 1), '2024-02-29')
  assert.equal(monthsBefore('2024-02-29', 12), '2023-02-28')
  assert.equal(monthsBefore('2026-01-31', 3), '2025-10-31')
  assert.deepEqual(windows([point('2026-02-01', 10), point('2026-02-02', 20)]), [{ id: 'Tout', start: 0 }])
  assert.deepEqual(windows([]), [])
})

test('éviter les boutons qui représentent la même série ou une période incomplète', () => {
  const points = ['2025-12-19', '2026-01-07', '2026-01-10', '2026-02-10'].map(d => point(d, 99))
  assert.deepEqual(windows(points), [{ id: '1M', start: 2 }, { id: 'Tout', start: 0 }])
  assert.deepEqual(windows(points.slice(2)), [{ id: '1M', start: 0 }])
})

test('semaines civiles, changement d’année et première clôture réelle', () => {
  const points = [point('2020-12-24', 88), point('2021-01-01', 100), point('2021-01-04', 82),
    point('2025-12-29', 115), point('2025-12-30', 112), point('2026-01-01', 120)]
  const w = windows(points).find(r => r.id === '5A')
  const view = priceWindow(points, w, 2, dailyIndicators(points))
  assert.deepEqual(view.rows.map(r => [r.begin, r.date]), [
    ['2021-01-01', '2021-01-01'], ['2021-01-04', '2021-01-04'], ['2025-12-29', '2026-01-01'],
  ])
  assert.equal(view.count, 5)
  assert.deepEqual([view.low, view.high, view.first, view.last], [158, 244, 200, 240])
  const final = view.rows.at(-1)
  assert.deepEqual([final.o, final.h, final.l, final.c], [228, 244, 218, 240])
})

test('la première semaine ne décale pas la base de variation et les moyennes restent journalières', () => {
  const points = [point('2021-01-04', 100), point('2021-01-05', 200), point('2026-01-04', 75)]
  const v = priceWindow(points, { id: '5A', start: 0 }, 1, dailyIndicators(points))
  assert.equal(v.rows[0].c, 200)
  assert.equal(v.first, 100)
  assert.equal((v.last / v.first - 1) * 100, -25)
  const history = Array.from({ length: 60 }, (_, i) =>
    point(new Date(Date.UTC(2026, 0, i + 1)).toISOString().slice(0, 10), 10 + i))
  const end = priceWindow(history, { id: '1M', start: 48 }, 1, dailyIndicators(history))
  assert.equal(end.rows[0].s50, null)
  assert.equal(end.rows[1].s50, 34.5)
  assert.equal(end.rows[1].rsi, 100)
})
