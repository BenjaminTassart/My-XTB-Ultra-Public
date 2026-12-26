import React, { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api.js'
import Logo from '../components/Logo.jsx'
import Results from '../components/Results.jsx'
import Comparison from '../components/Comparison.jsx'
import { combineListings, filterListings, resolve, search } from '../catalog.js'
import { Empty, InfoTip, ListRow, Sheet, Skeleton } from '../components/UI.jsx'
import Icon from '../components/Icon.jsx'
import { compact } from '../format.js'

const PAGE_SIZE = 20
const formatCount = new Intl.NumberFormat('fr-FR').format

function Pagination({ count, page, onChange, bottom = false }) {
  const pages = Math.ceil(count / PAGE_SIZE)
  if (pages <= 1) return null
  const range = index => formatCount(index * PAGE_SIZE + 1) + ' – ' + formatCount(Math.min((index + 1) * PAGE_SIZE, count))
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

const PRESETS = [ ['all', 'Tous'], ['value', 'Valorisation modérée'], ['growth', 'Profil croissance'], ['dividend', 'Dividendes'], ['margin', 'Marge nette'] ]
const DESCRIPTIONS = {
  all: 'Les titres avec capitalisation sont classés par taille, puis les autres par nom.',
  value: 'PER entre 0 et 20, P/B entre 0 et 3. Les valeurs nulles ou négatives sont exclues.',
  growth: 'PEG entre 0 et 2 et ROE supérieur à 15 %, plafonné à 1 000 %. Ce profil ne mesure pas directement la croissance du chiffre d’affaires.',
  margin: 'Marge nette supérieure à 10 % et inférieure ou égale à 100 %.',
  dividend: 'Rendement du dividende déclaré supérieur ou égal à 2 %. Les données manquantes sont exclues.',
}

const defaults = { kind: '', place: '', sector: '', region: 'all', preset: 'all', fresh: false }
const sectorIcons = {
  Technology: 'chip', 'Communication Services': 'radio', 'Consumer Cyclical': 'bag',
  'Consumer Defensive': 'cart', Healthcare: 'health', 'Financial Services': 'bank',
  Industrials: 'factory', Energy: 'bolt', 'Basic Materials': 'cube', 'Real Estate': 'building', Utilities: 'plug',
}

function Filters({ filters, sectors, places, onApply, onClose }) {
  const [values, set] = useState(filters)
  function field(key) {
    return { value: values[key], onChange: e => set({ ...values, [key]: e.target.value }) }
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
      <h3>Données de la sélection américaine</h3>
      <label>Pays du siège<select className="input" {...field('region')}>
        <option value="all">Toutes les zones</option><option value="US">États-Unis</option><option value="other">Hors États-Unis</option>
      </select></label>
      <label>Filtre financier<select className="input" {...field('preset')}>
        {PRESETS.map(([id, name]) => <option value={id} key={id}>{name}</option>)}
      </select></label>
      <small className="muted">{DESCRIPTIONS[values.preset]}</small>
      <label className="fresh-filter"><input type="checkbox" checked={values.fresh}
        onChange={e => set({ ...values, fresh: e.target.checked })} />Actualisés depuis moins de 24 h</label>
      {values.sector && values.kind === 'ETF' &&
        <small className="warning">Les ETF ne sont pas classés par secteur.</small>}
      {(values.fresh || values.region !== 'all' || values.preset !== 'all') &&
        (values.kind === 'ETF' || (values.place && values.place !== 'États-Unis')) &&
        <small className="warning">Le pays du siège, les ratios et la fraîcheur nécessitent une action de la sélection américaine.</small>}
      <div className="chips">
        <button className="btn primary">Appliquer</button>
        <button type="button" className="btn" onClick={() => set(defaults)}>Réinitialiser</button>
      </div>
    </form>
  </Sheet>
}

function useListings(filters, revision) {
  const [catalog, setCatalog] = useState(null)
  const [failure, setFailure] = useState('')
  const [saved, setSaved] = useState(null)
  useEffect(() => {
    let active = true
    setFailure('')
    api.request('/catalog').then(d => { if (active) setCatalog(d.items) })
      .catch(e => { if (active) setFailure(e.message) })
    async function read() {
      const items = []
      let offset = 0, sectors = []
      do {
        const d = await api.request('/screener?compact=true&offset=' + offset)
        if (!active) return
        if (!offset) sectors = d.sectors
        items.push(...d.items)
        if (!(d.next_offset > offset)) break
        offset = d.next_offset
      } while (active)
      setSaved({ sectors, items })
    }
    setSaved(null)
    read().catch(e => { if (active) setSaved({ sectors: [], items: [], error: e.message }) })
    return () => { active = false }
  }, [revision])
  const all = useMemo(() => combineListings(catalog || [], saved?.items || [], false), [catalog, saved])
  const items = useMemo(() => filterListings(all, filters), [all, filters])
  const sectors = useMemo(() => (saved?.sectors || []).map(s => ({
    ...s, count: all.filter(r => (r.catalog_sector || r.sector) === s.id).length,
  })), [all, saved])
  return {
    items, sectors, loading: !saved || (!catalog && !failure),
    error: failure || saved?.error,
    places: [...new Set(catalog?.map(i => i.place) || [])].sort(),
  }
}

export default function Search({ onOpen }) {
  const heading = useRef(null)
  const [query, setQuery] = useState('')
  const [filters, setFilters] = useState(defaults)
  const [filtering, showFilters] = useState(false)
  const [archive, showArchive] = useState(null)
  const [comparing, setComparing] = useState(false)
  const [selection, select] = useState([])
  const [rows, setRows] = useState([])
  const [busy, setBusy] = useState(false)
  const [revision, retry] = useState(0)
  const [page, setPage] = useState(0)
  const [hint, setHint] = useState('')
  const { items, sectors, loading, error, places } = useListings(filters, revision)
  const active = Object.keys(defaults).filter(key => filters[key] !== defaults[key])
  const labels = {
    sector: sectors.find(s => s.id === filters.sector)?.label || filters.sector,
    fresh: 'Moins de 24 h', kind: filters.kind, place: filters.place, region: filters.region === 'US' ? 'Siège aux États-Unis' : 'Siège hors États-Unis',
    preset: PRESETS.find(([id]) => id === filters.preset)[1],
  }
  const results = useMemo(() => {
    if (query.trim()) return search(items, query, filters.kind, filters.place)
    return items.filter(i => (!filters.kind || i.kind === filters.kind) && (!filters.place || i.place === filters.place))
  }, [items, query, filters])
  const currentPage = Math.min(page, Math.max(0, Math.ceil(results.length / PAGE_SIZE) - 1))
  const start = currentPage * PAGE_SIZE
  const reports = results.filter(r => r.annual_archive)
  function showResults() {
    heading.current.focus({ preventScroll: true })
    heading.current.scrollIntoView()
  }
  function apply(next) {
    setFilters(next); showFilters(false); setPage(0); setHint('')
  }
  function change(text) {
    setQuery(text); setHint(''); setPage(0)
  }
  function choose(symbol) {
    if (!comparing) return onOpen(symbol)
    if (busy) return
    if (selection.length === 4 && !selection.includes(symbol)) return setHint('Retire un titre pour en sélectionner un autre.')
    setRows([]); setHint('')
    select(selection.includes(symbol) ? selection.filter(s => s !== symbol) : [...selection, symbol])
  }
  function submit(e) {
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
        catch (e) { return { symbol, error: e.message } }
      })))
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
      {hint && <p role="status">{hint}</p>}
      {error && <div className="banner" role="alert">Liste partielle. {error} <button className="link" onClick={() => retry(v => v + 1)}>Réessayer</button></div>}
      {!query.trim() && !active.length && !!sectors.length && <section>
        <div className="head-row"><h2>Secteurs</h2>
          <InfoTip title="Couverture des secteurs"><p>Les secteurs regroupent les actions du catalogue, même sans ratios. Les filtres financiers et le pays du siège utilisent uniquement les fiches de la sélection américaine déjà actualisées.</p></InfoTip>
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
        <summary>Comptes annuels européens <span className="muted">{reports.length}</span></summary>
        <p className="muted">Ouvre une publication sans demander de cours.</p>
        <div className="chips">{reports.map(item =>
          <button key={item.symbol} className="chip" onClick={() => showArchive(item)}>{item.name}</button>)}</div>
      </details>}
      <section>
        <div className="head-row"><h2 ref={heading} tabIndex={-1}>{query.trim() || active.length ? 'Résultats' : 'Tous les titres'}</h2>
          <small className="muted" aria-live="polite">{!loading && formatCount(results.length) + (results.length > 1 ? ' titres' : ' titre')}</small>
          <InfoTip title="Recherche et données">
            <p>Recherche par nom, symbole ou ISIN disponible. Pour un titre absent de la liste, saisis son symbole complet sans filtre et ouvre sa fiche.</p>
            <p>Les capitalisations sont exprimées en dollars. Elles sont affichées par taille décroissante hors recherche par nom. Les titres sans capitalisation suivent.</p>
            <p>Pour Paris, Londres, XETRA et Toronto, le graphique quotidien peut nécessiter un chargement manuel. Les positions sur Londres sont désactivées tant que l’unité de cotation est incertaine.</p>
          </InfoTip>
        </div>
        {!!filters.sector && !loading && results.some(r => !r.marketCap) &&
          <small className="muted">Les titres sans capitalisation restent consultables. Un filtre financier les exclut.</small>}
        <Pagination count={results.length} page={currentPage} onChange={setPage} />
        {!!results.length && <div className="list card search-results">
          {results.slice(start, start + PAGE_SIZE).map(item => {
            const checked = selection.includes(item.symbol)
            return <ListRow key={item.symbol} onClick={() => choose(item.symbol)} title={item.name}
              icon={<Logo symbol={item.symbol} />} subtitle={[item.symbol, item.kind, item.place].filter(Boolean).join(' · ')}
              aria-label={comparing ? 'Comparer ' + item.symbol + ' · ' + item.name : undefined}
              disabled={comparing && (busy || (selection.length >= 4 && !checked))} aria-pressed={comparing ? checked : undefined}
              end={comparing ? <span className="choice">{checked && <Icon name="check" />}</span>
                : item.marketCap != null ? <><b>{compact(item.marketCap)} $</b><small className="muted">Capitalisation</small></> : <Icon name="arrow" />}>
              {item.isin && <small className="muted">{item.isin}</small>}
              {item.updated_at && <small className="muted">{[item.country && 'Siège ' + item.country, new Date(item.updated_at * 1000).toLocaleDateString('fr-FR')].filter(Boolean).join(' · ')}</small>}
              {item.outdated || item.refresh_error ? <small className="warning">{item.refresh_error ? 'Actualisation en échec' : 'Données à actualiser'}</small> : null}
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
