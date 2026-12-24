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

// Les anciennes écritures sans portefeuille restent exclusivement dans le bilan global.
export function portfolioNames(data) {
  const names = new Set((data?.items || []).map(accountOf))
  for (const entry of data?.cash || []) if (entry.portfolio_name) names.add(entry.portfolio_name)
  for (const name of data?.history_names || []) names.add(name)
  return [...names].sort((a, b) => a.localeCompare(b, 'fr'))
}

export function portfolioView(data, selected) {
  if (!data || !selected) return data
  const titles = portfolioHoldings(data, selected)
  const account = data.accounts?.find(a => a.portfolio_name === selected)
  const cash = data.cash.filter(e => e.portfolio_name === selected)
  const subtotal = titles.items.reduce((sum, p) => sum + (p.value ?? 0), 0)
  return { ...titles, today: data.today, subtotal, balances: {}, cash_total: cash.length ? null : 0,
    net_value: cash.length ? null : titles.total, ...account, cash }
}

export function missingBalances(data) {
  const openings = data.cash.filter(e => e.kind === 'OPEN')
  const missing = new Set()
  for (const item of data.items) {
    const unit = item.currency === 'GBX' ? 'GBP' : item.currency
    if (!openings.some(e => e.currency === unit && (!e.portfolio_name || e.portfolio_name === accountOf(item))))
      missing.add(accountOf(item) + ' · ' + unit)
  }
  return [...missing]
}
