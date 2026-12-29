import type { PriceHistory } from './marketTypes.ts'
export type Listing = {
  country?: string, ratios?: Record<string, number>, presets?: string[],
  quote?: { changePercent: number, currency: string, source: string, price: number },
  marketCap?: number, updated_at?: number, ratios_at?: number, income_basis?: string, fiscal_end?: string,
  ratios_fresh?: boolean, outdated?: boolean, refresh_error?: string
  symbol: string, name: string, place: string, kind: string, isin?: string,
  catalog_sector?: string, sector?: string, has_archive?: boolean, annual_archive?: boolean,
  annual_rating?: { total: number | null, coverage: number, year: number }
}
const byName = new Intl.Collator('fr', { sensitivity: 'base', numeric: true })

export function normalize(value: unknown) {
  return String(value || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '')
    .toLowerCase().replace(/[^a-z0-9]/g, '')
}

export function search(items: Listing[], query: string, kind?: string, place?: string) {
  const q = normalize(query)
  const ranked = []
  for (const item of items) {
    if ((kind && item.kind !== kind) || (place && item.place !== place)) continue
    if (!q) {
      ranked.push({ item, rank: 0 })
      continue
    }
    const symbol = normalize(item.symbol)
    const name = normalize(item.name)
    // Ignorer les fragments courts d’ISIN pour ne pas noyer un ticker dans les résultats.
    const isin = q.length >= 4 ? normalize(item.isin) : ''
    const rank = symbol === q || isin === q ? 0 : name === q ? 1 :
      normalize(item.symbol.split('.')[0]) === q ? 2 :
      name.startsWith(q) || symbol.startsWith(q) ? 3 :
      name.includes(q) || isin.includes(q) ? 4 : -1
    if (rank >= 0) ranked.push({ item, rank })
  }
  return ranked.sort((a, b) => a.rank - b.rank ||
    byName.compare(a.item.name || a.item.symbol, b.item.name || b.item.symbol)).map(r => r.item)
}

export function resolve(items: Listing[], query: string) {
  const raw = query.trim().toUpperCase()
  if (!raw) return null
  const exact = items.find(i => i.symbol === raw || (i.isin && i.isin === raw.replace(/\s/g, '')))
  if (exact) return exact.symbol
  const q = normalize(raw)
  if (q.length >= 2) {
    const matches = items.filter(i => normalize(i.symbol) === q || normalize(i.name) === q ||
      normalize(i.symbol.split('.')[0]) === q)
    if (matches.length === 1) return matches[0].symbol
    if (items.length === 1) return items[0].symbol
  }
  if (items.length || /^[A-Z]{2}[A-Z0-9]{9}\d$/.test(raw)) return null
  return /^[A-Z0-9.\-^=]{1,15}$/.test(raw) ? raw : null
}

// Dates ISO communes uniquement, sans prolonger une série quand un marché est fermé.
export function relativePrices(histories: PriceHistory[], sessions: number) {
  if (histories.length < 2) return null
  const maps = histories.map(h => new Map(h.points.filter(p => Number.isFinite(p[4]) && p[4] > 0)
    .map(p => [p[0], p[4]])))
  const dates = [...maps[0].keys()].filter(d => maps.every(m => m.has(d))).sort().slice(-sessions - 1)
  if (dates.length < 2) return null
  const series = maps.map((m, i) => {
    const values = dates.map(d => 100 * m.get(d)! / m.get(dates[0])!)
    return { symbol: histories[i].symbol, values, change: values.at(-1)! - 100 }
  })
  return { dates, series }
}

// Les filtres financiers ne s’appliquent qu’aux données enregistrées. Les
// autres recherches conservent aussi les ETF et les places internationales.
export function combineListings(catalog: Listing[], saved: (Partial<Listing> & {symbol: string})[], screened: boolean, details: Record<string, Partial<Listing>> = {}) {
  const local = new Map(catalog.map(item => [item.symbol, item]))
  const merged = new Map<string, Listing>()
  for (const row of saved) {
    const item = local.get(row.symbol)
    merged.set(row.symbol, {
      kind: 'Action', place: 'États-Unis', ...row, ...item,
      name: item?.name && item.name !== row.symbol ? item.name : row.name || row.symbol,
    })
  }
  if (!screened) {
    for (const item of search(catalog, '')) {
      if (!merged.has(item.symbol)) merged.set(item.symbol, item)
    }
  }
  return [...merged.values()].map(item => ({ ...item, ...details[item.symbol] }))
}

// Le secteur local reste utilisable quand les chiffres ne sont pas disponibles.
// Les critères financiers proviennent uniquement des règles calculées par l'API.
export function filterListings(rows: Listing[], { sector, region = 'all', preset = 'all', fresh = false, price = 'all', archives = false }: {sector: string, region?: string, preset?: string, fresh?: boolean, price?: string, archives?: boolean }) {
  return rows.filter(row => {
    if (archives && !row.has_archive && !row.annual_archive) return false
    if (sector && (row.catalog_sector || row.sector) !== sector) return false
    if (region === 'US' && row.country !== 'US') return false
    if (region === 'other' && (!row.country || row.country === 'US')) return false
    if (preset === 'available' && !row.ratios) return false
    if (preset !== 'all' && preset !== 'available' && !row.presets?.includes(preset)) return false
    if (price !== 'all') {
      if (!row.quote) return false
      const change = row.quote.changePercent
      if (price === 'up' && !(Number.isFinite(change) && change > 0)) return false
      if (price === 'down' && !(Number.isFinite(change) && change < 0)) return false
    }
    const current = row.ratios_fresh ?? (row.outdated === false)
    return !fresh || (current && !row.refresh_error)
  })
}

// Classer uniquement les notes complètes. Le zéro est un rang valide.
export function groupArchives(reports: Listing[]) {
  const rated = reports.filter(item => Number.isFinite(item.annual_rating?.total))
  rated.sort((a, b) => b.annual_rating!.total! - a.annual_rating!.total! || byName.compare(a.symbol, b.symbol))
  const partial = reports.filter(item => item.annual_rating && item.annual_rating.total == null)
  return { all: reports, rated, partial }
}
