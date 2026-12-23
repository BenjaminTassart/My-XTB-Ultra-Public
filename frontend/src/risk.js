import { allocation } from './dashboard.js'

export function concentration(data) {
  if (data.stale || !data.complete || !Number.isFinite(data.total) || data.total <= 0 ||
      data.items.some(p => !Number.isFinite(p.value) || p.value < 0 || p.stale)) return null
  const rows = allocation(data)
  if (!rows.length || Math.abs(rows.reduce((sum, r) => sum + r.weight, 0) - 1) > 1e-8) return null
  const units = new Map()
  for (const p of data.items) {
    if (!p.value) continue
    const unit = p.currency === 'GBX' ? 'GBP' : p.currency || 'Inconnue'
    units.set(unit, (units.get(unit) || 0) + p.value / data.total)
  }
  return {
    largest: rows[0], count: rows.length,
    topThree: rows.slice(0, 3).reduce((sum, row) => sum + row.weight, 0),
    effective: 1 / rows.reduce((sum, row) => sum + row.weight ** 2, 0),
    currencies: [...units].sort((a, b) => b[1] - a[1])
  }
}

const DAY = 86400000
export const MIN_DAYS = 30

// Courbe TWR chronologique. Les baisses utilisent tous les relevés observés.
// Pour les statistiques journalières, seule la dernière série sans trou est valide.
export function historicalRisk(curve, annualRate = 0) {
  if (curve.length < 2 || !(curve[0].value > 0) ||
      curve.some(p => !Number.isFinite(p.value) || p.value < 0 || !Number.isFinite(Date.parse(p.day)))) return null
  let peak = curve[0], worst = 0, start = null, trough = null, recovery = null
  const daily = []
  const depths = [0]
  for (let i = 1; i < curve.length; i++) {
    const current = curve[i], previous = curve[i - 1]
    const elapsed = Date.parse(current.day) - Date.parse(previous.day)
    if (elapsed <= 0) return null
    if (elapsed !== DAY || previous.value === 0) daily.length = 0
    else daily.push(current.value / previous.value - 1)
    if (start && !recovery && current.value >= start.value) recovery = current.day
    if (current.value >= peak.value) peak = current
    const depth = current.value / peak.value - 1
    depths.push(depth)
    if (depth < worst) {
      worst = depth
      start = peak
      trough = current.day
      recovery = null
    }
  }
  const result = {
    worst, start: start?.day, trough, recovery, depths, current: depths.at(-1),
    days: daily.length, since: curve[curve.length - daily.length - 1].day,
    volatility: null, sharpe: null
  }
  if (daily.length < MIN_DAYS) return result
  const mean = daily.reduce((s, r) => s + r, 0) / daily.length
  const deviation = Math.sqrt(daily.reduce((s, r) => s + (r - mean) ** 2, 0) / (daily.length - 1))
  const volatility = deviation * Math.sqrt(365)
  if (!Number.isFinite(volatility)) return result
  result.volatility = deviation < 1e-12 ? 0 : volatility
  if (result.volatility && Number.isFinite(annualRate) && annualRate > -1) {
    const dailyRate = Math.expm1(Math.log1p(annualRate) / 365)
    result.sharpe = Math.sqrt(365) * (mean - dailyRate) / deviation
  }
  return result
}
