type Holdings = {
  stale: boolean, complete: boolean, total: number,
  items: Array<{ symbol: string, value: number, currency: string, purchase_date?: string,
    stale?: boolean, fx_stale?: boolean, quote_stale?: boolean, error?: string }>
}

import { allocation, missingBalances } from './dashboard.js'

export function concentration(data: Holdings) {
  if (data.stale || !data.complete || !Number.isFinite(data.total) || data.total <= 0 ||
      data.items.some(p => !Number.isFinite(p.value) || p.value < 0 || p.stale || p.quote_stale || p.fx_stale || p.error)) return null
  const rows = allocation(data)
  if (!rows.length || Math.abs(rows.reduce((sum, r) => sum + r.weight, 0) - 1) > 1e-8) return null
  const units = new Map()
  for (const p of data.items) {
    if (!p.value) continue
    const unit = p.currency === 'GBX' ? 'GBP' : p.currency || 'Inconnue'
    units.set(unit, (units.get(unit) || 0) + p.value / data.total)
  }
  return {
    rows, largest: rows[0], count: rows.length,
    topThree: rows.slice(0, 3).reduce((sum, row) => sum + row.weight, 0),
    effective: 1 / rows.reduce((sum, row) => sum + row.weight ** 2, 0),
    currencies: [...units].sort((a, b) => b[1] - a[1])
  }
}

// Une simulation reste possible sur les seuls titres si le suivi des
// liquidités est incomplet. Ne jamais en déduire alors un total net.
export function simulateDrop(data: Holdings & { cash: unknown[], cash_stale: boolean, cash_total: number, net_value: number }, info: ReturnType<typeof concentration>, symbol: string | null, drop: number) {
  if (!info || !Number.isFinite(drop) || drop < 0 || drop > 1) return null
  const holding = symbol ? info.rows.find(row => row.symbol === symbol) : { value: data.total }
  if (!holding) return null
  const loss = holding.value * drop
  const withCash = data.cash.length > 0 && !data.cash_stale && Number.isFinite(data.cash_total)
    && Number.isFinite(data.net_value) && !missingBalances(data).length && data.items.every(p => p.purchase_date)
  const total = withCash ? data.net_value : data.total
  return { loss, withCash, impact: total > 0 ? loss / total : null, remaining: total - loss }
}

const DAY = 86400000
export const MIN_DAYS = 30
const daysBetween = (start: string, end: string) => (Date.parse(end) - Date.parse(start)) / DAY
// Des rapports successifs peuvent rendre 119,99999999999999 au lieu de 120.
const reached = (value: number, peak: number) => value >= peak * (1 - 1e-12)

// Courbe TWR chronologique. Les baisses utilisent tous les relevés observés.
// Pour les statistiques journalières, seule la dernière série sans trou est valide.
export function historicalRisk(curve: { day: string, value: number }[], annualRate = 0) {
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
    if (start && !recovery && reached(current.value, start.value)) recovery = current.day
    if (reached(current.value, peak.value)) peak = current
    const depth = current.value / peak.value - 1
    depths.push(depth)
    if (depth < worst) {
      worst = depth
      start = peak
      trough = current.day
      recovery = null
    }
  }
  const last = curve.at(-1)!
  const rebound = peak.value / last.value - 1
  const result = {
    worst, start: start?.day, trough, recovery, depths, current: depths.at(-1),
    recoveryDays: recovery ? daysBetween(trough!, recovery) : null,
    belowDays: daysBetween(peak.day, last.day),
    rebound: Number.isFinite(rebound) ? rebound : null,
    missingDays: daysBetween(curve[0].day, last.day) + 1 - curve.length,
    days: daily.length, since: curve[curve.length - daily.length - 1].day,
    volatility: null as number | null, sharpe: null as number | null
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
