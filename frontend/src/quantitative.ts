import type { ClosePoint } from './marketTypes.ts'
// Analyse descriptive des clôtures en devise de cotation, sans appels réseau.
// Toutes les durées sont des nombres de variations entre clôtures observées.
import { rsi, sma } from './indicators.ts'

const DAY = 86400000
const TRADING_DAYS = 252
const finite = (value: number | null | undefined) => typeof value === "number" && Number.isFinite(value) ? value : null

export function validSeries(points: unknown): points is ClosePoint[] {
  if (!Array.isArray(points) || !points.length) return false
  let previous = ''
  for (const point of points) {
    if (!Array.isArray(point)) return false
    const [date, , , , close] = point
    if (typeof date !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(date) ||
        !Number.isFinite(Date.parse(date)) || new Date(date).toISOString().slice(0, 10) !== date ||
        date <= previous || !Number.isFinite(close) || close <= 0) return false
    previous = date
  }
  return true
}

function windowReturn(closes: number[], n: number) {
  return closes.length > n ? finite(closes.at(-1)! / closes.at(-n - 1)! - 1) : null
}

// Une rupture de plus de 7 jours ne permet pas de traiter le rendement
// correspondant comme une variation quotidienne. Les autres trous ne sont pas
// détectables sans calendrier complet de la place.
export function hasGap(points: ClosePoint[], n: number) {
  const start = Math.max(1, points.length - n)
  for (let i = start; i < points.length; i++) {
    if (Date.parse(points[i][0]) - Date.parse(points[i - 1][0]) > 7 * DAY) return true
  }
  return false
}

function volatility(closes: number[], points: ClosePoint[], n: number) {
  if (closes.length <= n || hasGap(points, n)) return null
  const returns = []
  for (let i = closes.length - n; i < closes.length; i++) {
    returns.push(closes[i] / closes[i - 1] - 1)
  }
  const mean = returns.reduce((a, b) => a + b, 0) / n
  return finite(Math.sqrt(returns.reduce((sum, r) => sum + (r - mean) ** 2, 0) / (n - 1)) * Math.sqrt(TRADING_DAYS))
}

function drawdown(closes: number[], n: number) {
  if (closes.length <= n) return null
  let peak = 0, worst = 0
  for (const close of closes.slice(-n - 1)) {
    peak = Math.max(peak, close)
    worst = Math.min(worst, close / peak - 1)
  }
  return worst
}

export function analyzeQuantitative(points: unknown) {
  if (!validSeries(points)) return null
  const closes = points.map(p => p[4])
  const last = closes.at(-1)!
  const sma50 = finite(sma(closes, 50).at(-1))
  const sma200 = finite(sma(closes, 200).at(-1))
  const distance = (average: number | null) => average != null && average > 0 ? finite(last / average - 1) : null
  const trend = sma50 == null || sma200 == null ? null :
    last > sma50 && sma50 > sma200 ? 'haussière' :
    last < sma50 && sma50 < sma200 ? 'baissière' : 'mixte'
  return {
    date: points.at(-1)![0], firstDate: points[0][0], observations: closes.length,
    returns: { 5: windowReturn(closes, 5), 21: windowReturn(closes, 21),
      63: windowReturn(closes, 63), 252: windowReturn(closes, 252) },
    volatility: { 20: volatility(closes, points, 20), 252: volatility(closes, points, 252) },
    drawdown: { 63: drawdown(closes, 63), 252: drawdown(closes, 252) },
    rsi14: finite(rsi(closes).at(-1)),
    distance50: distance(sma50), distance200: distance(sma200), trend,
    gap: hasGap(points, Math.min(252, closes.length - 1)),
  }
}
