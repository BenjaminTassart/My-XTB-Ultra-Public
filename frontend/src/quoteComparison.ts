import type { Stock } from './contracts.ts'

type Reference = Pick<Stock, 'symbol' | 'price' | 'currency' | 'market_time' | 'quote_source' | 'quote_stale'>
export type Peer = {
  source: 'twelvedata' | 'iex', symbol: string, currency: 'USD', price: number, market_time: string
}
const tradingDate = new Intl.DateTimeFormat('fr-CA', { timeZone: 'America/New_York' })
const stamp = (value?: string) => typeof value === 'string' && /T.*(?:Z|[+-]\d\d:\d\d)$/.test(value)
  ? Date.parse(value) : NaN

export function compareQuotes(stock: Reference, peer: Peer, now = Date.now()) {
  const primary = stamp(stock.market_time), secondary = stamp(peer.market_time)
  if (stock.quote_stale || !['fmp', 'twelvedata'].includes(stock.quote_source) ||
      !['iex', 'twelvedata'].includes(peer.source) || stock.quote_source === peer.source ||
      stock.currency !== 'USD' || peer.currency !== 'USD' || stock.symbol !== peer.symbol ||
      ![stock.price, peer.price].every(n => Number.isFinite(n) && n > 0) ||
      ![primary, secondary].every(t => t <= now && now - t <= 1800000) ||
      Math.abs(primary - secondary) > 300000 || tradingDate.format(primary) !== tradingDate.format(secondary)) return null
  const gap = (peer.price - stock.price) / stock.price * 100
  if (!Number.isFinite(gap)) return null
  return { gap, warning: Math.abs(gap) >= 1 - 1e-12, primary, secondary }
}
