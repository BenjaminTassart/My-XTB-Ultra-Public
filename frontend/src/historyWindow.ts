import type { Candle, ChartRow } from './marketTypes.ts'
type Selection = { id: string, start: number }
import { rsi, sma } from './indicators.ts'

const periods: [string, number][] = [['1M', 1], ['3M', 3], ['6M', 6], ['1A', 12], ['5A', 60]]

// Reculer d'un nombre de mois calendaires en bornant au dernier jour du mois cible.
export function monthsBefore(iso: string, months: number) {
  const [year, month, day] = iso.split('-').map(Number)
  const target = month - 1 - months
  const last = new Date(Date.UTC(year, target + 1, 0)).getUTCDate()
  return new Date(Date.UTC(year, target, Math.min(day, last))).toISOString().slice(0, 10)
}

export function windows(points: Candle[]) {
  const choices: Selection[] = []
  if (points.length < 2) return choices
  for (const [id, months] of periods) {
    const cutoff = monthsBefore(points.at(-1)![0], months)
    if (points[0][0] > cutoff) break
    const start = points.findIndex(p => p[0] >= cutoff)
    if (start >= points.length - 1 || choices.at(-1)?.start === start) continue
    choices.push({ id, start })
  }
  if (choices.at(-1)?.start !== 0 && choices.at(-1)?.id !== '5A') choices.push({ id: 'Tout', start: 0 })
  return choices
}

export function dailyIndicators(points: Candle[]) {
  const closes = points.map(p => p[4])
  return { s50: sma(closes, 50), s200: sma(closes, 200), rsi: rsi(closes, 14) }
}

function week(date: string) {
  // Le 1er janvier 1970 était un jeudi. Les semaines commencent le lundi en UTC.
  return Math.floor((Date.parse(date) / 86400000 + 3) / 7)
}

export function priceWindow(points: Candle[], { id, start }: Selection, factor: number, indicators: ReturnType<typeof dailyIndicators>) {
  const rows: ChartRow[] = []
  const weekly = id === '5A' || (id === 'Tout' && points.length - start > 300)
  const convert = (value: number) => value * factor
  const average = (value: number | null) => value == null ? null : convert(value)
  let low = Infinity, high = -Infinity
  for (let i = start; i < points.length; i++) {
    const [date, open, max, min, close, volume] = points[i]
    low = Math.min(low, min)
    high = Math.max(high, max)
    const previous = rows.at(-1)
    const sameWeek = weekly && previous && week(previous.date) === week(date)
    const row = {
      date, begin: sameWeek ? previous.begin : date,
      volume: volume != null && Number.isFinite(volume) && volume >= 0 && (!sameWeek || previous.volume != null)
        ? volume + (sameWeek ? previous.volume! : 0) : null,
      o: sameWeek ? previous.o : convert(open), c: convert(close),
      h: sameWeek ? Math.max(previous.h, convert(max)) : convert(max),
      l: sameWeek ? Math.min(previous.l, convert(min)) : convert(min),
      s50: average(indicators.s50[i]), s200: average(indicators.s200[i]), rsi: indicators.rsi[i],
    }
    if (sameWeek) rows[rows.length - 1] = row
    else rows.push(row)
  }
  return {
    rows, weekly, count: points.length - start, low: convert(low), high: convert(high),
    first: convert(points[start][4]), last: rows.at(-1)!.c, firstDate: points[start][0],
  }
}
