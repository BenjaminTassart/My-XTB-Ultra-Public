export const orderKey = 'xtb_fav_order'

export const accountOf = lot => lot.portfolio_name || 'Principal'

// Le périmètre des titres ne doit pas embarquer le solde ou le rendement global.
export function portfolioHoldings(data, filter) {
  if (!filter) return data
  const items = data.items.filter(p => accountOf(p) === filter)
  const complete = items.every(p => Number.isFinite(p.value) && !p.error)
  return {
    items, currency: data.currency, complete,
    total: complete ? items.reduce((sum, p) => sum + p.value, 0) : null,
    stale: items.some(p => p.stale || p.fx_stale || p.quote_stale),
  }
}

export function allocation(data) {
  if (!data.complete || !(data.total > 0)) return []
  const amounts = new Map()
  for (const { symbol, value } of data.items) {
    if (value > 0) amounts.set(symbol, (amounts.get(symbol) || 0) + value)
  }
  return Array.from(amounts, ([symbol, value]) => ({ symbol, value, weight: value / data.total }))
    .sort((a, b) => b.value - a.value)
}

export function dividends(items, month) {
  const events = items.flatMap(p => p.movements
    .filter(m => m.kind === 'DIVIDEND' && m.day.startsWith(month + '-'))
    .map(m => ({ day: m.day, symbol: p.symbol, currency: p.currency, net: m.price - m.fees })))
    .sort((a, b) => a.day.localeCompare(b.day))
  const totals = new Map()
  for (const e of events) totals.set(e.currency, (totals.get(e.currency) || 0) + e.net)
  return { events, totals }
}

export function timeline(items) {
  const points = [...items].sort((a, b) => a.day.localeCompare(b.day))
  if (!points.length) return []
  const values = points.map(p => p.value)
  const min = Math.min(...values)
  const range = Math.max(...values) - min
  const start = Date.parse(points[0].day)
  const span = Date.parse(points.at(-1).day) - start
  return points.map(p => ({
    ...p, x: span ? 500 * (Date.parse(p.day) - start) / span : 250,
    y: range ? 114 - 108 * (p.value - min) / range : 60,
  }))
}
