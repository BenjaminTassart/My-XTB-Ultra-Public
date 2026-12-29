import type { ClosePoint } from './marketTypes.ts'
import { hasGap, validSeries } from './quantitative.ts'

export const HORIZONS = [5, 21, 63]
export const WINDOW = 63
export const QUANTILES = [5, 16, 50, 84, 95]
// Inverses de la fonction de répartition normale standard, sans approximation à ±1 sigma.
const Z = [-1.6448536269514722, -0.994457883209753, 0, 0.994457883209753, 1.6448536269514722]

function estimate(sample: ClosePoint[]) {
  if (hasGap(sample, WINDOW)) return null
  const changes = []
  for (let i = 1; i <= WINDOW; i++) {
    changes.push(Math.log(sample[i][4] / sample[i - 1][4]))
  }
  const mean = changes.reduce((a, b) => a + b, 0) / WINDOW
  const variance = changes.reduce((s, r) => s + (r - mean) ** 2, 0) / (WINDOW - 1)
  const sigma = Math.sqrt(variance)
  // Les erreurs d'arrondi des séries à taux constant ne représentent pas une dispersion.
  return Number.isFinite(sigma) ? (sigma < 1e-14 ? 0 : sigma) : null
}

function bounds(close: number, sigma: number, horizon: number) {
  const scale = sigma * Math.sqrt(horizon)
  const values = Z.map(z => close * Math.exp(z * scale))
  return values.every(v => Number.isFinite(v) && v > 0) ? values : null
}

export function probabilityCone(points: unknown) {
  if (!validSeries(points)) return { error: 'Dates ou clôtures incohérentes.' }
  if (points.length <= WINDOW) return { error: 'Historique insuffisant. Il faut au moins 64 clôtures quotidiennes.' }
  const sample = points.slice(-WINDOW - 1)
  const sigma = estimate(sample)
  if (sigma == null) return { error: 'Volatilité inexploitable ou interruption de plus de 7 jours.' }
  const [date, , , , close] = sample.at(-1)!
  const curve = Array.from({ length: 64 }, (_, h) => bounds(close, sigma, h))
  if (!curve.every((values): values is number[] => values != null)) return { error: 'Dispersion trop importante pour un calcul fiable.' }
  return { date, close, start: sample[0][0], sigma, curve }
}

// Contrôle rétrospectif à règle fixe. Les périodes évaluées ne se chevauchent
// pas pour un même horizon. Les origines restent fixes si des cours sont ajoutés.
export function coverage(points: unknown, horizon: number) {
  if (!HORIZONS.includes(horizon) || !validSeries(points)) return null
  let total = 0, inner = 0, outer = 0, skipped = 0
  for (let i = WINDOW; i + horizon < points.length; i += horizon) {
    const sigma = estimate(points.slice(i - WINDOW, i + 1))
    const limits = sigma == null ? null : bounds(points[i][4], sigma, horizon)
    if (!limits || hasGap(points.slice(i, i + horizon + 1), horizon)) {
      skipped++
      continue
    }
    const observed = points[i + horizon][4]
    total++
    if (limits[1] <= observed && observed <= limits[3]) inner++
    if (limits[0] <= observed && observed <= limits[4]) outer++
  }
  return { total, inner, outer, skipped }
}
