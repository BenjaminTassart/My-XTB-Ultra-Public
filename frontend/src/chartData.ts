import type { Marker, ChartRow, Candle } from './marketTypes.ts'
// Le temps affiché est la dernière séance du groupe, le journal garde la date exacte.
export function groupEvents(rows: ChartRow[], points: Candle[], markers: Marker[]) {
  const events: Marker[][] = rows.map(() => [])
  const dates = new Set(points.map(p => p[0]))
  let i = 0
  for (const marker of [...(markers || [])].sort((a, b) => a.day.localeCompare(b.day))) {
    if (!dates.has(marker.day)) continue
    while (i < rows.length && rows[i].date < marker.day) i++
    if (i < rows.length && marker.day >= rows[i].begin) events[i].push(marker)
  }
  return events
}

export function lineData(rows: ChartRow[], key: 'c' | 's50' | 's200' | 'rsi' | 'volume') {
  return rows.map(row => row[key] == null ? { time: row.date } : { time: row.date, value: row[key] })
}

export function candleData(rows: ChartRow[]) {
  return rows.map(({ date, o, h, l, c }) => ({ time: date, open: o, high: h, low: l, close: c }))
}

export function zoomRange(range: {from: number, to: number}, count: number, factor: number) {
  const width = Math.min(count, Math.max(Math.min(3, count), (range.to - range.from) * factor))
  const from = Math.max(-0.5, Math.min(count - 0.5 - width, (range.from + range.to - width) / 2))
  return { from, to: from + width }
}
