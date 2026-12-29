import type { Lot } from './marketTypes.ts'
type Forecast = {
  currency: string, active: number, covered: number, excluded: number, annual: number,
  monthly: {month: string, entries: Map<string, number>, total: number}[],
  positions: Map<string, {symbol: string, amount: number, cost: number}>, years: Map<number, number>
}
// Le journal contient le montant total du lot. On le ramène à sa quantité
// actuelle sans appliquer le dividende d'un lot aux autres achats du titre.
function monthAfter(day: string, offset: number) {
  const d = new Date(day.slice(0, 7) + '-01T00:00:00Z')
  d.setUTCMonth(d.getUTCMonth() + offset)
  return d.toISOString().slice(0, 7)
}

function basisAtPayment(lot: Lot, day: string) {
  if (!lot.purchase_date || lot.purchase_date > day) return null
  let shares = lot.initial_quantity
  for (const sale of lot.movements) {
    if (sale.kind !== 'SELL') continue
    if (sale.day === day) return null
    if (sale.day < day) shares -= sale.quantity
  }
  if (!Number.isFinite(shares) || shares <= 0 || lot.quantity > shares + 1e-9) return null
  return shares
}

export function dividendForecast(items: Lot[], today: string) {
  const months = Array.from({ length: 12 }, (_, i) => monthAfter(today, i + 1))
  const sources = new Map(months.map((month, i) => [monthAfter(today, i - 11), month]))
  const currencies = new Map<string, Forecast>()
  for (const lot of items) {
    const { currency, symbol, quantity } = lot
    if (!currencies.has(currency)) currencies.set(currency, {
      currency, active: 0, covered: 0, excluded: 0, annual: 0,
      monthly: months.map(month => ({ month, entries: new Map(), total: 0 })),
      positions: new Map(), years: new Map()
    })
    const group = currencies.get(currency)!
    const active = Number.isFinite(quantity) && quantity > 0
    if (active) group.active++
    let covered = false
    for (const m of lot.movements || []) {
      if (m.kind !== 'DIVIDEND' || m.day > today) continue
      const net = m.price - m.fees
      if (!Number.isFinite(net) || net < 0) continue
      const year = Number(m.day.slice(0, 4))
      if (year < Number(today.slice(0, 4))) group.years.set(year, (group.years.get(year) || 0) + net)
      const target = sources.get(m.day.slice(0, 7))
      if (!active || !target) continue
      const shares = basisAtPayment(lot, m.day)
      if (!shares) { group.excluded++; continue }
      const amount = net * Math.min(1, quantity / shares)
      const month = group.monthly.find(row => row.month === target)!
      month.entries.set(symbol, (month.entries.get(symbol) || 0) + amount)
      month.total += amount
      group.annual += amount
      if (!group.positions.has(symbol)) group.positions.set(symbol, { symbol, amount: 0, cost: 0 })
      const position = group.positions.get(symbol)!
      position.amount += amount
      if (!covered) {
        group.covered++
        position.cost += lot.remaining_cost
        covered = true
      }
    }
  }
  return [...currencies.values()].map(group => ({
    ...group,
    positions: [...group.positions.values()].map(p => ({
      ...p, yieldOnCost: Number.isFinite(p.cost) && p.cost > 0 ? p.amount / p.cost : null
    })).sort((a, b) => b.amount - a.amount),
    years: [...group.years].sort(([a], [b]) => b - a).map(([year, net]) => {
      const prior = group.years.get(year - 1)
      return { year, net, change: prior != null && prior > 0 ? net / prior - 1 : null }
    })
  })).filter(group => group.active || group.years.length)
}
