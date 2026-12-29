import type { ValuePoint } from './marketTypes.ts'
import { historicalRisk } from './risk.ts'

export function readIndex(text: string, currency: string): [string, number][] {
  const [header, ...lines] = text.trim().split(/\r?\n/)
  if (header !== 'date;close;currency' || !lines.length)
    throw new Error('En-tête attendu : date;close;currency')
  const seen = new Set()
  return lines.map((line, i) => {
    const [day, raw, unit, ...extra] = line.split(';').map(v => v.trim())
    const close = Number(raw?.replace(',', '.'))
    if (extra.length || !/^\d{4}-\d{2}-\d{2}$/.test(day) || !Number.isFinite(Date.parse(day))
      || new Date(day).toISOString().slice(0, 10) !== day || seen.has(day)
      || !/^\d+([.,]\d+)?$/.test(raw) || !Number.isFinite(close) || close <= 0 || unit !== currency)
      throw new Error(`Ligne ${i + 2} invalide. Vérifie la date, les doublons, le cours et la devise ${currency}.`)
    seen.add(day)
    return [day, close]
  })
}

// Enchaîner les flux avant de sélectionner les dates communes préserve les jours sans cotation.
export function compare(curve: ValuePoint[], closes: [string, number][],  days = 0) {
  const prices = new Map(closes.filter(([, n]) => Number.isFinite(n) && n > 0))
  const common = curve.filter(p => prices.has(p.day))
  if (common.length < 2) return null
  const cutoff = Date.parse(common.at(-1)!.day) - days * 86400000
  const rows = days ? common.filter(p => Date.parse(p.day) >= cutoff) : common
  const start = rows[0]
  if (rows.length < 2 || start.value <= 0) return null
  const points = rows.map(({ day, value }) => ({
    day, portfolio: 100 * (value / start.value), reference: 100 * (prices.get(day)! / prices.get(start.day)!)
  }))
  return points.every(p => Number.isFinite(p.portfolio) && Number.isFinite(p.reference)) ? points : null
}

// Même calendrier pour les deux baisses, sans utiliser les cours postérieurs
// à la date lue sur le graphique. Chaque série conserve ses propres sommets.
export function compareDrawdowns(points: NonNullable<ReturnType<typeof compare>>, day: string) {
  const end = points.findIndex(p => p.day === day)
  if (end < 1) return null
  const rows = points.slice(0, end + 1)
  const risk = (key: 'portfolio' | 'reference') => historicalRisk(rows.map(p => ({ day: p.day, value: p[key] })))
  const portfolio = risk('portfolio'), reference = risk('reference')
  if (!portfolio || !reference) return null
  return { portfolio, reference, gap: portfolio.worst - reference.worst }
}
