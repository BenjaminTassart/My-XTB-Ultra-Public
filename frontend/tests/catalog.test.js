import assert from 'node:assert/strict'
import test from 'node:test'
import { search, resolve, relativePrices, combineListings, filterListings, groupArchives } from '../src/catalog.ts'

const items = [
  { symbol: 'OR.PA', name: 'L’Oréal', kind: 'Action', place: 'Paris' },
  { symbol: 'WPEA.PA', name: 'MSCI World', kind: 'ETF', place: 'Paris', isin: 'IE0002XZSHO1' },
  { symbol: 'CW8.PA', name: 'Amundi MSCI World', kind: 'ETF', place: 'Paris' },
  { symbol: 'ORCL', name: 'Oracle', kind: 'Action', place: 'États-Unis' },
]
test('accents, apostrophes, suffixes et identifiants', () => {
  for (const [q, symbol] of [['loreal', 'OR.PA'], ['WPEA', 'WPEA.PA'], ['ie00 02xz sho1', 'WPEA.PA']]) {
    assert.equal(resolve(search(items, q), q), symbol)
  }
})
test('ambiguïté, ISIN absent et symbole libre', () => {
  assert.equal(resolve(search(items, 'world'), 'world'), null)
  assert.equal(resolve([], 'FR0000000000'), null)
  assert.equal(resolve([], 'new.to'), 'NEW.TO')
})
test('filtres cumulés et priorité au symbole', () => {
  assert.deepEqual(search(items, '', 'ETF', 'Paris').map(r => r.symbol), ['CW8.PA', 'WPEA.PA'])
  assert.equal(search(items, 'or')[0].symbol, 'OR.PA')
  assert.equal(search(items, 'or', 'Action', 'États-Unis')[0].symbol, 'ORCL')
})

test('un ticker court ne remonte pas tous les ISIN du même pays', () => {
  const catalog = [
    { symbol: 'FR.PA', name: 'Valeo', isin: 'FR0013176526' },
    { symbol: 'MERY.PA', name: 'Mercialys', isin: 'FR0010241638' },
    { symbol: 'ABCA.PA', name: 'ABC Arbitrage', isin: 'FR0004040608' },
  ]
  assert.deepEqual(search(catalog, 'FR').map(item => item.symbol), ['FR.PA'])
  assert.equal(search(catalog, 'FR00').length, 3)
  assert.equal(resolve(search(catalog, 'FR00 1024 1638'), 'FR00 1024 1638'), 'MERY.PA')
})

test('saisie directe du ticker, de la classe ou du nom complet parmi de nombreux résultats', () => {
  const catalog = [
    { symbol: 'SAN', name: 'Banco Santander' }, { symbol: 'SAN.PA', name: 'Sanofi' },
    { symbol: 'BRK-B', name: 'Berkshire Hathaway B' }, { symbol: 'CA.PA', name: 'Carrefour' },
    { symbol: 'CAT', name: 'Caterpillar' }, { symbol: 'SAP.DE', name: 'SAP' },
    { symbol: 'MRK', name: 'Merck' }, { symbol: 'MRK.DE', name: 'Merck KGaA' },
  ]
  const pick = q => resolve(search(catalog, q), q)
  assert.equal(pick('san'), 'SAN')
  assert.equal(pick('san.pa'), 'SAN.PA')
  assert.equal(pick('brk.b'), 'BRK-B')
  assert.equal(pick('ca'), 'CA.PA')
  assert.equal(pick('merck'), 'MRK')
  assert.equal(pick('sa'), null)
})

test('base 100 calculée sur les mêmes dates, sans extrapolation', () => {
  const point = (day, close) => ['2026-01-0' + day, 0, 0, 0, close]
  const a = { symbol: 'A', points: [point(1, 1), point(2, 10), point(3, 5), point(4, 12)] }
  const b = { symbol: 'B', points: [point(2, 50), point(3, 0), point(4, 45), point(5, 75)] }
  const res = relativePrices([a, b], 21)
  assert.deepEqual(res.dates, ['2026-01-02', '2026-01-04'])
  assert.deepEqual(res.series.map(s => s.change), [20, -10])
  assert.equal(relativePrices([a, { ...b, points: [point(4, 10)] }], 21), null)
})

test('fusion sans doublons, conservation des ISIN et du classement par capitalisation', () => {
  const saved = [{ symbol: 'ORCL', marketCap: 20, logo: 'oracle' }, { symbol: 'AAPL', name: 'Apple', marketCap: 10 }]
  const combined = combineListings(items, saved, false)
  assert.equal(combined.length, 5)
  assert.equal(combined[0].name, 'Oracle')
  assert.equal(combined[0].logo, 'oracle')
  assert.equal(search(combined, 'IE0002XZSHO1')[0].symbol, 'WPEA.PA')
  assert.equal(combined[1].place, 'États-Unis')
  assert.deepEqual(combineListings(items, saved, true).map(i => i.symbol), ['ORCL', 'AAPL'])
  assert.deepEqual(combineListings(items, [], true), [])
})

test('secteurs locaux, pays et filtres financiers avec couverture partielle', () => {
  const rows = combineListings([
    { symbol: 'ORCL', catalog_sector: 'Technology' },
    { symbol: 'SAP.DE', catalog_sector: 'Technology', place: 'XETRA' },
    { symbol: 'WPEA.PA', kind: 'ETF' },
  ], [
    { symbol: 'ORCL', country: 'US', sector: 'Other', presets: ['margin'], outdated: false },
    { symbol: 'ABC', country: 'CA', sector: 'Technology', presets: ['margin'], outdated: true },
    { symbol: 'DEF', country: 'US', sector: 'Energy', outdated: false, refresh_error: 'KO' },
  ], false)
  const codes = filter => filterListings(rows, filter).map(i => i.symbol)
  assert.deepEqual(codes({ sector: 'Technology' }), ['ORCL', 'ABC', 'SAP.DE'])
  assert.deepEqual(codes({ region: 'other' }), ['ABC'])
  assert.deepEqual(codes({ sector: 'Technology', preset: 'margin' }), ['ORCL', 'ABC'])
  assert.deepEqual(codes({ fresh: true }), ['ORCL'])
  assert.deepEqual(codes({ region: 'US', fresh: true, preset: 'margin' }), ['ORCL'])
  assert.deepEqual(codes({ preset: 'growth' }), [])
})

test('cotations datées, ordre de classement et signes des variations', () => {
  const details = {
    'OR.PA': { quote: { changePercent: -1.5, freshness: 'old' } },
    'WPEA.PA': { quote: { changePercent: 0 } },
    ORCL: { quote: { changePercent: 4.2 } },
    'CW8.PA': { quote: { changePercent: null } },
  }
  const combined = combineListings([...items, { symbol: 'XYZ' }], [{ symbol: 'ORCL', marketCap: 20 }], false, details)
  const codes = price => filterListings(combined, { price }).map(r => r.symbol)
  assert.equal(codes('all').length, 5)
  assert.equal(codes('dated').length, 4)
  assert.deepEqual(codes('up'), ['ORCL'])
  assert.deepEqual(codes('down'), ['OR.PA'])
  assert.equal(combined[0].marketCap, 20)
  assert.equal(combined[0].quote.changePercent, 4.2)
  assert.equal(items[0].quote, undefined)
})

test('ratios hors classement, marges annuelles et fraîcheur indépendante de la cotation', () => {
  const rows = [
    { symbol: 'MC.PA', ratios: { netMargin: .12 }, presets: ['margin'], fiscal_end: '2025-12-31', ratios_fresh: false },
    { symbol: 'ASML', ratios: { per: 10, pb: 1.5 }, presets: ['value'], ratios_fresh: true },
    { symbol: 'ORCL', ratios: { per: 30 }, presets: [], ratios_fresh: false, outdated: false },
    { symbol: 'ETF', quote: { changePercent: 3 } },
  ]
  const codes = filter => filterListings(rows, filter).map(r => r.symbol)
  assert.deepEqual(codes({ preset: 'margin' }), ['MC.PA'])
  assert.deepEqual(codes({ preset: 'available' }), ['MC.PA', 'ASML', 'ORCL'])
  assert.deepEqual(codes({ preset: 'margin', fresh: true }), [])
  assert.deepEqual(codes({ fresh: true }), ['ASML'])
  assert.deepEqual(codes({ price: 'up', preset: 'available' }), [])
})

test('les archives peuvent être filtrées sans cours, ou cumulées avec les filtres financiers', () => {
  const rows = [
    { ...items[0], annual_archive: true, ratios: { netMargin: .14 }, ratios_fresh: false, presets: ['margin'] },
    items[1],
    { ...items[3], has_archive: true, ratios_fresh: true },
  ]
  const codes = filter => filterListings(rows, { ...filter, archives: true }).map(r => r.symbol)
  assert.deepEqual(codes({}), ['OR.PA', 'ORCL'])
  assert.deepEqual(codes({ fresh: true }), ['ORCL'])
  assert.deepEqual(codes({ preset: 'margin' }), ['OR.PA'])
  assert.deepEqual(codes({ price: 'dated' }), [])
})

test('les notes complètes sont triées sans confondre un zéro, une note partielle et une absence de données', () => {
  const reports = [
    { symbol: 'Y', annual_rating: { total: null, coverage: 3 } },
    { symbol: 'B', annual_rating: { total: 0, coverage: 4 } },
    { symbol: 'C', annual_rating: { total: 91, coverage: 4 } },
    { symbol: 'A', annual_rating: { total: 91, coverage: 4 } },
    { symbol: 'D', annual_rating: { total: null, coverage: 0 } },
    { symbol: 'X' },
  ]
  const groups = groupArchives(reports)
  const order = mode => groups[mode].map(r => r.symbol)
  assert.deepEqual(order('rated'), ['A', 'C', 'B'])
  assert.deepEqual(order('partial'), ['Y', 'D'])
  assert.deepEqual(order('all'), ['Y', 'B', 'C', 'A', 'D', 'X'])
})
