import type { OpenStock } from '../navigation.ts'

type Listing = {
  symbol: string, name: string, place: string, kind: string, isin?: string,
  catalog_sector?: string, sector?: string, has_archive?: boolean, annual_archive?: boolean,
  annual_rating?: { total: number | null, coverage: number, year: number }
}
type Sector = { id: string, label: string }
type Snapshot = {
  items: Listing[], sectors: Sector[], error?: string, details?: Record<string, Partial<Listing>>,
  session?: { open: boolean, closes_at: number, opens_at: number }
}
type Criteria = typeof defaults
type Mode = 'all' | 'rated' | 'partial'

import React, { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api.js'
import Logo from '../components/Logo.jsx'
import Results from '../components/Results.jsx'
import Comparison from '../components/Comparison.jsx'
import Ranking from '../components/Ranking.jsx'
import { combineListings, filterListings, groupArchives, resolve, search } from '../catalog.js'
import { Empty, InfoTip, ListRow, Sheet, Skeleton } from '../components/UI.tsx'
import Icon from '../components/Icon.jsx'
import MarketPanel, { MarketValue, MarketDetails } from '../components/MarketPanel.jsx'

const PAGE_SIZE = 20
const formatCount = new Intl.NumberFormat('fr-FR').format

function Pagination({ count, page, onChange, bottom = false }: { count: number, page: number, onChange: (page: number) => void, bottom?: boolean }) {
  const pages = Math.ceil(count / PAGE_SIZE)
  if (pages <= 1) return null
  const range = (index: number) => formatCount(index * PAGE_SIZE + 1) + ' – ' + formatCount(Math.min((index + 1) * PAGE_SIZE, count))
  return <div className="catalog-pages" role="group" aria-label={bottom ? 'Fin des résultats' : 'Pages de résultats'}>
    <button className="icon-btn" disabled={!page} aria-label="Page précédente" onClick={() => onChange(page - 1)}>
      <Icon name="arrow" />
    </button>
    {bottom ? <span className="muted">{range(page)} sur {formatCount(count)}</span> :
      <select aria-label="Plage de titres" value={page} onChange={e => onChange(Number(e.target.value))}>
        {Array.from({ length: pages }, (_, i) => <option key={i} value={i}>{range(i)} sur {formatCount(count)}</option>)}
      </select>}
    <button className="icon-btn" disabled={page === pages - 1} aria-label="Page suivante" onClick={() => onChange(page + 1)}>
      <Icon name="arrow" />
    </button>
  </div>
}

function ArchivePage({ reports, onOpen }: { reports: Listing[], onOpen: (item: Listing) => void }) {
  const [page, setPage] = useState(0)
  const [mode, setMode] = useState<Mode>('all')
  const groups: Record<Mode, Listing[]> = useMemo(() => groupArchives(reports), [reports])
  const selected = groups[mode].length ? mode : 'all'
  const ordered = groups[selected]
  const rated = groups.rated.length
  const partial = groups.partial.length
  const current = Math.min(page, Math.ceil(ordered.length / PAGE_SIZE) - 1)
  const start = current * PAGE_SIZE
  return <>
    {!!(rated + partial) && <label>Notes fondamentales
      <select value={selected} onChange={e => { setMode(e.target.value as Mode); setPage(0) }}>
        <option value="all">Ordre de la recherche</option>
        <option value="rated" disabled={!rated}>Notes décroissantes ({formatCount(rated)})</option>
        <option value="partial" disabled={!partial}>Notes incomplètes ({formatCount(partial)})</option>
      </select>
    </label>}
    {selected === 'rated' && <p className="muted">Chaque note situe le titre dans son propre secteur pour l’année indiquée. Utilise le filtre de secteur pour comparer des activités proches.</p>}
    <Pagination count={ordered.length} page={current} onChange={setPage} />
    <div className="chips">{ordered.slice(start, start + PAGE_SIZE).map(item => {
      const rating = item.annual_rating
      return <button key={item.symbol} className="chip" onClick={() => onOpen(item)}>
        <span>{item.name} <small className="muted">{item.symbol}</small></span>
        {rating && <span className="archive-rating">
          <strong>{rating.total == null ? rating.coverage + '/4 critères' : rating.total + '/100'}</strong>
          <small className="muted">{rating.year}</small>
        </span>}
      </button>
    })}</div>
  </>
}

const PRICES: Record<string, string> = { all: 'Tous les titres', dated: 'Avec cotation datée', up: 'Dernière variation positive', down: 'Dernière variation négative' }
const PRESETS = [ ['all', 'Tous'], ['available', 'Avec ratios'], ['value', 'Valorisation modérée'], ['growth', 'Profil croissance'], ['dividend', 'Dividendes'], ['margin', 'Marge nette'] ]
const DESCRIPTIONS: Record<string, string> = {
  all: 'Les titres avec capitalisation sont classés par taille, puis les autres par nom.',
  available: 'Au moins un des six ratios utilisés par les filtres est disponible.',
  value: 'PER entre 0 et 20, P/B entre 0 et 3. Les valeurs nulles ou négatives sont exclues.',
  growth: 'PEG entre 0 et 2 et ROE supérieur à 15 %, plafonné à 1 000 %. Ce profil ne mesure pas directement la croissance du chiffre d’affaires.',
  margin: 'Marge nette supérieure à 10 % et inférieure ou égale à 100 %. Pour les comptes archivés, l’exercice annuel est indiqué.',
  dividend: 'Rendement du dividende déclaré supérieur ou égal à 2 %. Les données manquantes sont exclues.',
}

const defaults = { kind: '', place: '', sector: '', region: 'all', price: 'all', preset: 'all', fresh: false, archives: false }
const sectorIcons: Record<string, string> = {
  Technology: 'chip', 'Communication Services': 'radio', 'Consumer Cyclical': 'bag',
  'Consumer Defensive': 'cart', Healthcare: 'health', 'Financial Services': 'bank',
  Industrials: 'factory', Energy: 'bolt', 'Basic Materials': 'cube', 'Real Estate': 'building', Utilities: 'plug',
}

function Filters({ filters, sectors, places, onApply, onClose }: { filters: Criteria, sectors: Sector[], places: string[], onApply: (value: Criteria) => void, onClose: () => void }) {
  const [values, set] = useState(filters)
  function field(key: Exclude<keyof Criteria, 'fresh' | 'archives'>) {
    return { value: values[key], onChange: (e: React.ChangeEvent<HTMLSelectElement>) => set({ ...values, [key]: e.target.value }) }
  }
  return <Sheet title="Filtrer" onClose={onClose}>
    <form className="portfolio-form" onSubmit={e => { e.preventDefault(); onApply(values) }}>
      <label>Type de titre<select className="input" {...field('kind')}>
        <option value="">Tous les titres</option><option value="Action">Actions</option><option>ETF</option>
      </select></label>
      <label>Place de cotation<select className="input" {...field('place')}>
        <option value="">Toutes les places</option>
        {places.map(place => <option key={place}>{place}</option>)}
      </select></label>
      <label>Secteur<select className="input" {...field('sector')}>
        <option value="">Tous les secteurs</option>
        {sectors.map(s => <option key={s.id} value={s.id}>{s.label}</option>)}
      </select></label>
      <label>Cotation et variation<select className="input" {...field('price')}>
        {Object.entries(PRICES).map(([id, name]) => <option value={id} key={id}>{name}</option>)}
      </select></label>
      {values.price !== 'all' && <small className="muted">Dernière cotation datée disponible, même ancienne. Les dates peuvent varier d’un titre à l’autre.</small>}
      <h3>Informations sur les entreprises</h3>
      <label>Pays du siège<select className="input" {...field('region')}>
        <option value="all">Toutes les zones</option><option value="US">États-Unis</option><option value="other">Hors États-Unis</option>
      </select></label>
      <label>Filtre financier<select className="input" {...field('preset')}>
        {PRESETS.map(([id, name]) => <option value={id} key={id}>{name}</option>)}
      </select></label>
      <small className="muted">{DESCRIPTIONS[values.preset]}</small>
      <label className="fresh-filter"><input type="checkbox" checked={values.archives}
        onChange={e => set({ ...values, archives: e.target.checked })} />Avec comptes annuels archivés</label>
      <label className="fresh-filter"><input type="checkbox" checked={values.fresh}
        onChange={e => set({ ...values, fresh: e.target.checked })} />Actualisés depuis moins de 24 h</label>
      <small className="muted">Ce délai concerne les ratios ou le classement en dollars. Chaque cours a sa propre date.</small>
      {values.sector && values.kind === 'ETF' &&
        <small className="warning">Les ETF ne sont pas classés par secteur.</small>}
      {(values.archives || values.fresh || values.region !== 'all' || values.preset !== 'all') && values.kind === 'ETF' &&
        <small className="warning">Pour les ETF, utilise le filtre de cotation et retire les critères d’entreprise.</small>}
      {values.region !== 'all' && values.place && values.place !== 'États-Unis' &&
        <small className="warning">Le pays du siège est disponible uniquement pour les actions classées en dollars.</small>}
      <div className="chips">
        <button className="btn primary">Appliquer</button>
        <button type="button" className="btn" onClick={() => set(defaults)}>Réinitialiser</button>
      </div>
    </form>
  </Sheet>
}

function useListings(filters: Criteria, revision: number, sheetOpen: boolean) {
  const [updates, setUpdates] = useState(0)
  const [catalog, setCatalog] = useState<Listing[] | null>(null)
  const [failure, setFailure] = useState('')
  const [saved, setSaved] = useState<Snapshot | null>(null)
  useEffect(() => {
    let active = true
    setFailure('')
    api.request('/catalog').then(d => { if (active) setCatalog(d.items) })
      .catch(e => { if (active) setFailure(e.message) })
    return () => { active = false }
  }, [revision])
  useEffect(() => {
    if (sheetOpen) return
    let active = true
    let timer: ReturnType<typeof setTimeout>
    async function read() {
      try {
        const d = await api.request('/screener?compact=true&full=true')
        if (!active) return
        setSaved(d)
        if (d.session) {
          const boundary = d.session.open ? d.session.closes_at : d.session.opens_at
          timer = setTimeout(read, Math.max(30000, boundary * 1000 - Date.now() + 1000))
        }
      } catch (e) {
        if (active) setSaved(previous => ({ sectors: [], items: [], ...previous, error: e instanceof Error ? e.message : String(e) }))
      }
    }
    read()
    return () => { active = false; clearTimeout(timer) }
  }, [revision, updates, sheetOpen])
  const all: Listing[] = useMemo(() => combineListings(catalog || [], saved?.items || [], false, saved?.details), [catalog, saved])
  const items: Listing[] = useMemo(() => filterListings(all, filters), [all, filters])
  const sectors = useMemo(() => (saved?.sectors || []).map(s => ({
    ...s, count: all.filter(r => (r.catalog_sector || r.sector) === s.id).length,
  })), [all, saved])
  return {
    items, sectors, meta: saved, refreshMarket: () => setUpdates(n => n + 1), loading: !saved || (!catalog && !failure),
    error: failure || saved?.error,
    places: [...new Set(catalog?.map(i => i.place) || [])].sort(),
  }
}

export default function Search({ onOpen, sheetOpen }: { onOpen: OpenStock, sheetOpen: boolean }) {
  const heading = useRef<HTMLHeadingElement>(null)
  const [query, setQuery] = useState('')
  const [filters, setFilters] = useState(defaults)
  const [filtering, showFilters] = useState(false)
  const [archive, showArchive] = useState<Listing | null>(null)
  const [comparing, setComparing] = useState(false)
  const [selection, select] = useState<string[]>([])
  const [rows, setRows] = useState<{symbol: string, error?: string}[]>([])
  const [busy, setBusy] = useState(false)
  const [revision, retry] = useState(0)
  const [page, setPage] = useState(0)
  const [hint, setHint] = useState('')
  const { items, sectors, loading, error, places, meta, refreshMarket } = useListings(filters, revision, sheetOpen)
  const active = (Object.keys(defaults) as (keyof Criteria)[]).filter(key => filters[key] !== defaults[key])
  const labels = {
    sector: sectors.find(s => s.id === filters.sector)?.label || filters.sector,
    archives: 'Comptes annuels archivés', fresh: 'Moins de 24 h', kind: filters.kind, place: filters.place, region: filters.region === 'US' ? 'Siège aux États-Unis' : 'Siège hors États-Unis',
    price: PRICES[filters.price],
    preset: PRESETS.find(([id]) => id === filters.preset)?.[1],
  }
  const results: Listing[] = useMemo(() => {
    if (query.trim()) return search(items, query, filters.kind, filters.place)
    return items.filter(i => (!filters.kind || i.kind === filters.kind) && (!filters.place || i.place === filters.place))
  }, [items, query, filters])
  const currentPage = Math.min(page, Math.max(0, Math.ceil(results.length / PAGE_SIZE) - 1))
  const start = currentPage * PAGE_SIZE
  const visible = results.slice(start, start + PAGE_SIZE)
  const reports = useMemo(() => results.filter(r => r.has_archive || r.annual_archive), [results])
  function showResults() {
    heading.current?.focus({ preventScroll: true })
    heading.current?.scrollIntoView()
  }
  function apply(next: Criteria) {
    setFilters(next); showFilters(false); setPage(0); setHint('')
  }
  function change(text: string) {
    setQuery(text); setHint(''); setPage(0)
  }
  function choose(symbol: string) {
    if (!comparing) return onOpen(symbol)
    if (busy) return
    if (selection.length === 4 && !selection.includes(symbol)) return setHint('Retire un titre pour en sélectionner un autre.')
    setRows([]); setHint('')
    select(selection.includes(symbol) ? selection.filter(s => s !== symbol) : [...selection, symbol])
  }
  function submit(e: React.FormEvent) {
    e.preventDefault()
    const symbol = resolve(results, query)
    if (symbol && (results.length || !active.length)) choose(symbol)
    else setHint(results.length ? 'Plusieurs résultats. Choisis une ligne.' : 'Vérifie le symbole et les filtres.')
  }
  async function compare() {
    setBusy(true)
    try {
      setRows(await Promise.all(selection.map(async symbol => {
        try { return await api.stock(symbol) }
        catch (e) { return { symbol, error: e instanceof Error ? e.message : String(e) } }
      })))
      refreshMarket()
    } finally { setBusy(false) }
  }
  return <>
    <header className="head-row">
      <h1>Recherche</h1>
      <button className="chip" aria-pressed={comparing} disabled={busy}
        onClick={() => { setComparing(!comparing); select([]); setRows([]); setHint('') }}>
        <Icon name="compare" />{comparing ? 'Terminer' : 'Comparer'}
      </button>
    </header>
    <div className="stack">
      <div className="search-bar">
        <form className="form" onSubmit={submit} role="search">
          <Icon name="search" />
          <input type="search" value={query} placeholder="Nom, symbole, ISIN…" aria-label="Symbole boursier, nom ou ISIN"
            autoCorrect="off" autoComplete="off" onChange={e => change(e.target.value)} />
          {query.trim() && <button className="link" disabled={busy}>{comparing ? 'Choisir' : 'Voir'}</button>}
        </form>
        <button className="btn" onClick={() => showFilters(true)} aria-label="Filtrer"><Icon name="filter" /><span>Filtrer</span></button>
      </div>
      {active.length > 0 && <div className="chips">{active.map(key =>
        <button key={key} className="chip" onClick={() => apply({ ...filters, [key]: defaults[key] })}>
          {labels[key]}<Icon name="close" />
        </button>)}</div>}
      {comparing && <div className="card pad">
        <div className="head-row"><strong>{selection.length ? 'Sélection · ' + selection.length + '/4' : 'Sélectionne 2 à 4 titres'}</strong>
          <button className="btn primary" disabled={busy || selection.length < 2} onClick={compare}>Comparer</button>
        </div>
        {!!selection.length && <div className="chips">{selection.map(symbol =>
          <button key={symbol} disabled={busy} className="chip" aria-label={'Retirer ' + symbol} onClick={() => choose(symbol)}>
            <Logo symbol={symbol} compact />{symbol}<Icon name="close" />
          </button>)}</div>}
        {busy && <Skeleton />}
        {!!rows.length && <Comparison rows={rows} onOpen={onOpen} />}
      </div>}
      {!comparing && !query.trim() && !active.length && <Ranking onOpen={onOpen} />}
      {hint && <p role="status">{hint}</p>}
      {error && <div className="banner" role="alert">Liste partielle. {error} <button className="link" onClick={() => retry(v => v + 1)}>Réessayer</button></div>}
      {!query.trim() && !active.length && !!sectors.length && <section>
        <div className="head-row"><h2>Secteurs</h2>
          <InfoTip title="Couverture des secteurs"><p>Les secteurs regroupent les actions du catalogue, même sans ratios. Les filtres utilisent les données enregistrées. Les actions et les ETF de toutes les places peuvent être filtrés par variation.</p></InfoTip>
        </div>
        <div className="sectors" role="group" aria-label="Secteur">
          {sectors.map(s => <button key={s.id} aria-label={s.label} onClick={() => apply({ ...filters, sector: s.id })}>
            <Icon name={sectorIcons[s.id] || 'chart'} /><span>{s.label}</span>
            <small className="sector-count" aria-hidden="true">{s.count}</small>
          </button>)}
          <button onClick={showResults}>
            <Icon name="list" />Voir les titres
          </button>
        </div>
      </section>}
      {!comparing && !!reports.length && <details className="report-menu">
        <summary>Comptes annuels <span className="muted">{formatCount(reports.length)}</span></summary>
        <p className="muted">Consulte la note, les scénarios de juste valeur, le bilan et les flux sans charger de nouveaux cours.</p>
        <ArchivePage key={JSON.stringify([filters, query])} reports={reports} onOpen={showArchive} />
      </details>}
      <section>
        <div className="head-row"><h2 ref={heading} tabIndex={-1}>{query.trim() || active.length ? 'Résultats' : 'Tous les titres'}</h2>
          <small className="muted" aria-live="polite">{!loading && formatCount(results.length) + (results.length > 1 ? ' titres' : ' titre')}</small>
          <InfoTip title="Recherche et données">
            <p>Recherche par nom, symbole ou ISIN disponible. Pour un titre absent de la liste, saisis son symbole complet sans filtre et ouvre sa fiche.</p>
            <p>Les capitalisations sont exprimées en dollars. Elles sont affichées par taille décroissante hors recherche par nom. Les titres sans capitalisation suivent.</p>
            <p>Les ratios FMP portent sur douze mois glissants. Pour les archives, la marge nette rapporte le résultat au chiffre d’affaires de l’exercice. Le ROE le rapporte aux capitaux propres moyens de même périmètre. Le pays du siège provient du classement en dollars.</p>
            <p>Pour Paris, Londres, XETRA et Toronto, le graphique quotidien peut nécessiter un chargement manuel. Les positions sur Londres sont désactivées tant que l’unité de cotation est incertaine.</p>
          </InfoTip>
        </div>
        {!comparing && !!results.length && meta?.session && !error &&
          <MarketPanel key={JSON.stringify([currentPage, filters, query])} results={results}
            page={visible} meta={meta} reload={refreshMarket} />}
        <Pagination count={results.length} page={currentPage} onChange={setPage} />
        {!!results.length && <div className="list card search-results">
          {visible.map(item => {
            const checked = selection.includes(item.symbol)
            return <ListRow key={item.symbol} onClick={() => choose(item.symbol)} title={item.name}
              icon={<Logo symbol={item.symbol} />} subtitle={[item.symbol, item.kind, item.place].filter(Boolean).join(' · ')}
              aria-label={comparing ? 'Comparer ' + item.symbol + ' · ' + item.name : undefined}
              disabled={comparing && (busy || (selection.length >= 4 && !checked))} aria-pressed={comparing ? checked : undefined}
              end={comparing ? <span className="choice">{checked && <Icon name="check" />}</span>
                : <MarketValue item={item} />}>
              {item.isin && <small className="muted">{item.isin}</small>}
              <MarketDetails item={item} preset={filters.preset} />
            </ListRow>
          })}
        </div>}
        {loading && <Skeleton />}
        {!loading && !results.length && <Empty action={active.length ? 'Effacer les filtres' : 'Effacer la recherche'}
          onClick={() => active.length ? apply(defaults) : change('')}>
          {active.length ? 'Aucun titre enregistré ne correspond à ces filtres.' : 'Aucun résultat dans le catalogue. Tu peux essayer le symbole exact avec « Voir ».'}
        </Empty>}
        <Pagination count={results.length} page={currentPage} bottom onChange={next => { setPage(next); showResults() }} />
      </section>
    </div>
    {archive && <Sheet title={archive.name} className="stock-sheet" onClose={() => showArchive(null)}>
      <Results symbol={archive.symbol} annualOnly />
    </Sheet>}
    {filtering && <Filters filters={filters} sectors={sectors} places={places} onApply={apply} onClose={() => showFilters(false)} />}
  </>
}
