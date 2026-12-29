type Amount = number | undefined | null
const nf = (d: number) => new Intl.NumberFormat('fr-FR', { minimumFractionDigits: d, maximumFractionDigits: d })

export const num = (v: Amount, d = 2) => (v == null || !Number.isFinite(v) ? '—' : nf(d).format(v))
export const pct = (fraction: Amount, d = 2) => (fraction == null || !Number.isFinite(fraction * 100) ? '—' : nf(d).format(fraction * 100) + ' %')
export const signedPct = (v: Amount) => (v == null || !Number.isFinite(v) ? '—' : (v > 0 ? '+' : '') + nf(2).format(v) + ' %')
export const compact = (v: Amount) =>
  v == null || !Number.isFinite(v) ? '—' : new Intl.NumberFormat('fr-FR', { notation: 'compact', maximumFractionDigits: 2 }).format(v)

export const quantity = (v: Amount) => v == null || !Number.isFinite(v) ? '—' : new Intl.NumberFormat('fr-FR', { maximumSignificantDigits: 15 }).format(v)

export function compactMoney(v: Amount, currency?: string | null) {
  if (v == null || !Number.isFinite(v)) return '—'
  if (!currency) return compact(v)
  return new Intl.NumberFormat('fr-FR', { notation: 'compact', style: 'currency', currency, maximumFractionDigits: 2 }).format(v)
}

export function money(v: Amount, currency?: string | null, maximumFractionDigits?: number) {
  if (v == null || !Number.isFinite(v)) return '—'
  if (!currency) return num(v)
  try {
    return new Intl.NumberFormat('fr-FR', { style: 'currency', currency, maximumFractionDigits }).format(v)
  } catch {
    return num(v)
  }
}

export const trend = (v: Amount) => (v == null || !Number.isFinite(v) || v === 0 ? 'flat' : v > 0 ? 'up' : 'down')

export function indicatorValue(ind: {value: Amount, kind?: string}) {
  if (ind.value == null) return '—'
  if (ind.kind === 'percent') return pct(ind.value)
  return num(ind.value)
}

export function timeAgo(ts: Amount) {
  if (!ts) return ''
  const m = Math.round((Date.now() / 1000 - ts) / 60)
  if (m < 60) return `il y a ${Math.max(m, 1)} min`
  const h = Math.round(m / 60)
  return h < 24 ? `il y a ${h} h` : `il y a ${Math.round(h / 24)} j`
}
