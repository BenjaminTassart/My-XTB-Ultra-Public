import type { Lot } from './marketTypes.ts'
type Gains = { realized: number | null, unrealized: number | null, dividends: number | null }
// Le journal fournit ces trois montants après frais, dans la devise du titre.
// La valeur de marché convertie dans la devise du compte ne sert pas ici.
function sum(values: (number | null)[]) {
  if (!values.every((v): v is number => v != null && Number.isFinite(v))) return null
  const total = values.reduce((a, b) => a + b, 0)
  return Number.isFinite(total) ? total : null
}

function combine(rows: Gains[]) {
  const realized = sum(rows.map(r => r.realized))
  const unrealized = sum(rows.map(r => r.unrealized))
  const dividends = sum(rows.map(r => r.dividends))
  return { realized, unrealized, dividends, total: sum([realized, unrealized, dividends]) }
}

export function holdingResults(items: Lot[]) {
  const groups = new Map<string, Map<string, (Gains & {closed: boolean})[]>>()
  for (const p of items) {
    const unit = p.currency === 'GBX' ? 'GBP' : p.currency
    const amount = (n: number | null) => n != null && Number.isFinite(n) ? n / (p.currency === 'GBX' ? 100 : 1) : null
    if (!groups.has(unit)) groups.set(unit, new Map())
    const symbols = groups.get(unit)!
    if (!symbols.has(p.symbol)) symbols.set(p.symbol, [])
    // Un taux de change périmé n'invalide pas un cours explicitement à jour.
    const unavailable = p.error || p.quote_stale || (p.stale && p.quote_stale !== false)
    symbols.get(p.symbol)!.push({
      closed: p.quantity === 0,
      realized: amount(p.realized),
      unrealized: p.quantity === 0 ? 0 : unavailable ? null : amount(p.unrealized),
      dividends: amount(p.dividends)
    })
  }
  return Array.from(groups, ([currency, symbols]) => {
    const rows = Array.from(symbols, ([symbol, lots]) => ({
      symbol, count: lots.length, closed: lots.every(l => l.closed), ...combine(lots)
    })).sort((a, b) => Number(a.total == null) - Number(b.total == null)
      || Math.abs(b.total ?? 0) - Math.abs(a.total ?? 0) || a.symbol.localeCompare(b.symbol))
    return { currency, rows, ...combine(rows) }
  }).sort((a, b) => a.currency.localeCompare(b.currency))
}
