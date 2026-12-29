import type { FinancialStatement } from './marketTypes.ts'
export function netMargin(row: FinancialStatement) {
  if (row?.revenue == null || row.netIncome == null || !Number.isFinite(row.revenue) || row.revenue <= 0 || !Number.isFinite(row.netIncome)) return null
  const value = row.netIncome / row.revenue * 100
  return Number.isFinite(value) ? value : null
}

// Comparer une seule période de même devise, en gardant le rythme fiscal du fournisseur.
export function marginChange(rows: FinancialStatement[], index: number, period: string) {
  const row = rows[index]
  const current = netMargin(row)
  if (current == null || !row.currency) return null
  const lastYear = period === 'quarter' && row.yearAgoDate
  const previous = lastYear ? rows.find(r => r.date === row.yearAgoDate) : rows[index + 1]
  if (!previous || row.currency !== previous.currency) return null
  const gap = (Date.parse(row.date) - Date.parse(previous.date)) / 86400000
  const [min, max] = lastYear ? [340, 390] : period === 'annual' ? [270, 460] : [60, 120]
  const base = netMargin(previous)
  if (base == null || !(gap >= min && gap <= max) || (lastYear && row.period !== previous.period)) return null
  return { points: current - base, annual: Boolean(lastYear || period === 'annual') }
}

export function series(rows: FinancialStatement[], key: 'margin' | 'eps' | 'revenue' | 'netIncome') {
  if (!rows.length) return null
  const currency = rows[0].currency
  const points: {date: string, value: number | null, top?: number, height?: number}[] = rows.slice(0, 8).reverse().map(row => {
    const value = key === 'margin' ? netMargin(row) :
      currency && row.currency === currency && Number.isFinite(row[key]) ? row[key] : null
    return { date: row.date, value }
  })
  const values = points.map(p => p.value).filter((v): v is number => v != null && Number.isFinite(v))
  if (values.length < 2) return null
  const min = Math.min(0, ...values)
  const max = Math.max(0, ...values)
  const span = max - min
  if (!Number.isFinite(span)) return null
  const zero = span ? 100 * (max / span) : 50
  for (const point of points) {
    if (point.value == null) continue
    const height = span ? 100 * (Math.abs(point.value) / span) : 0
    point.height = height
    point.top = point.value > 0 ? Math.max(0, zero - height) : zero
  }
  return { points, zero, currency }
}
