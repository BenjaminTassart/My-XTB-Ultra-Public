import type { Holdings, Valuation } from './marketTypes.ts'
const DAY = 86400000
const stamp = (date: string) => Date.parse(date + 'T00:00:00Z')
const iso = (ms: number) => new Date(ms).toISOString().slice(0, 10)

export const previousDay = (today: string) => iso(stamp(today) - DAY)

export function coverage(data: Holdings, items: Valuation[] | null, days: number, end: string) {
  if (!items || !end || !Number.isFinite(stamp(end))) return null
  if (data.items.some(p => !p.purchase_date)) return { undated: true }
  const first = [...data.items.map(p => p.purchase_date), ...data.cash.map(e => e.day)].sort()[0]
  if (!first || first > end) return { empty: true }
  const start = iso(Math.max(stamp(first), stamp(end) - (days - 1) * DAY))
  const total = 1 + (stamp(end) - stamp(start)) / DAY
  const known = items.filter(i => i.day >= start && i.day <= end)
  const revised = known.filter(i => i.source === 'reconstructed' && i.verified === false).length
  const invalid = known.filter(i => i.verified === false || i.verified === null).length
  return { start, total, revised, missing: total - known.length, covered: known.length - invalid,
    protectedCount: invalid - revised }
}
