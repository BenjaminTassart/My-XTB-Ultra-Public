import ComparePrices from './ComparePrices.jsx'
import React, { useEffect, useState } from 'react'
import { api } from '../api.js'
import { resolve, search } from '../catalog.js'
import { money, signedPct, indicatorValue } from '../format.js'
import QuoteInfo from './QuoteInfo.jsx'

function Comparison({ rows, onOpen }) {
  const keys = new Map()
  for (const r of rows) {
    for (const i of r.indicators || []) {
      if (i.value != null) keys.set(i.key, ({ per: "PER", netMargin: "Marge nette", roe: "ROE", pb: "P/B", dividendYield: "Dividende" })[i.key] || i.label)
    }
  }
  const lines = [
    ['Type', r => r.instrument?.kind || '—'],
    ['Cours', r => r.currency ? money(r.price, r.currency) : 'Unité inconnue'],
    ['Variation séance', r => signedPct(r.changePercent)],
    ['Cotation', r => <QuoteInfo data={r} />],
    ['Secteur', r => r.sector || '—'],
    ...Array.from(keys, ([key, label]) => [label, r => {
      const i = r.indicators?.find(i => i.key === key)
      return i?.value == null ? '—' : <>{indicatorValue(i)}<small>{i.source?.startsWith('SEC') ? i.source : 'FMP · 12 mois'}{r.indicators_stale && ' · à actualiser'}</small></>
    }]),
  ]
  return <>
    {rows.filter(r => r.error).map(r => <p role="alert" key={r.symbol}>{r.symbol} · {r.error}</p>)}
    <div className="comparison" role="region" aria-label="Comparaison des titres" tabIndex={0}>
      <table>
        <thead><tr><th scope="col">Mesure</th>{rows.map(r => <th key={r.symbol} scope="col"><button className="chip" onClick={() => onOpen(r.symbol)}>{r.symbol}</button></th>)}</tr></thead>
        <tbody>{lines.map(([label, cell]) => <tr key={label}>
          <th scope="row">{label}</th>
          {rows.map(r => <td key={r.symbol}>{r.error ? '—' : cell(r)}</td>)}
        </tr>)}</tbody>
      </table>
    </div>
    <p className="muted">Cours en devise de cotation. Les séances et périodes comptables peuvent différer. Les calculs SEC portent sur un exercice annuel. Un tiret indique une valeur indisponible.</p>
    <ComparePrices rows={rows} />
  </>
}

export default function Catalog({ onOpen }) {
  const [items, setItems] = useState([])
  const [query, setQuery] = useState('')
  const [kind, setKind] = useState('')
  const [place, setPlace] = useState('')
  const [limit, setLimit] = useState(6)
  const [error, setError] = useState('')
  const [hint, setHint] = useState('')
  const [selected, setSelected] = useState([])
  const [rows, setRows] = useState([])
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    let active = true
    api.request('/catalog').then(d => { if (active) setItems(d.items) })
      .catch(e => { if (active) setError(e.message) })
    return () => { active = false }
  }, [])
  const results = search(items, query, kind, place)
  function change(set, value) {
    set(value)
    setLimit(6)
    setHint('')
  }
  function submit(e) {
    e.preventDefault()
    const symbol = resolve(results, query)
    if (symbol) onOpen(symbol)
    else setHint(results.length ? 'Plusieurs résultats. Choisis une ligne.' : 'Saisis un symbole ou sélectionne un titre du catalogue.')
  }
  function toggle(symbol) {
    setRows([])
    setSelected(old => old.includes(symbol) ? old.filter(s => s !== symbol) : [...old, symbol])
  }
  async function compare() {
    setBusy(true)
    try {
      setRows(await Promise.all(selected.map(async symbol => {
        try { return await api.stock(symbol) }
        catch (e) { return { symbol, error: e.message } }
      })))
    } finally { setBusy(false) }
  }
  return <section className="catalog">
    <form className="form" onSubmit={submit}>
      <input className="input" type="search" value={query} placeholder="Nom, symbole, ISIN…" aria-label="Symbole boursier, nom ou ISIN" autoCorrect="off" autoComplete="off" onChange={e => change(setQuery, e.target.value)} />
      <button className="btn primary" disabled={!query.trim()}>Voir</button>
    </form>
    <div className="catalog-filters">
      <select aria-label="Type de titre" className="input" value={kind} onChange={e => change(setKind, e.target.value)}>
        <option value="">Tous les titres</option><option value="Action">Actions</option><option>ETF</option>
      </select>
      <select aria-label="Place de cotation" className="input" value={place} onChange={e => change(setPlace, e.target.value)}>
        <option value="">Toutes les places</option>
        {[...new Set(items.map(i => i.place))].map(s => <option key={s}>{s}</option>)}
      </select>
    </div>
    {error && <p role="alert">Catalogue indisponible. {error}</p>}
    {hint && <p role="status">{hint}</p>}
    {selected.length > 0 && <div className="card pad">
      <strong>Comparateur · {selected.length}/4</strong>
      <div className="chips">{selected.map(s => <button key={s} disabled={busy} className="chip" aria-label={'Retirer ' + s} onClick={() => toggle(s)}>{s} ×</button>)}</div>
      <p className="muted">Choisis 2 à 4 titres. Comparer charge les fiches et peut consommer du quota.</p>
      <button className="btn primary" disabled={busy || selected.length < 2} onClick={compare}>{busy ? 'Chargement…' : 'Comparer'}</button>
      {rows.length > 0 && <Comparison rows={rows} onOpen={onOpen} />}
    </div>}
    <p className="muted" aria-live="polite">{results.length} résultat(s) sur {items.length} titres du catalogue local · ISIN disponibles pour certains titres. La disponibilité des cours dépend du fournisseur.</p>
    {results.slice(0, limit).map(item => <div className="catalog-entry" key={item.symbol}>
      <button className="row" onClick={() => onOpen(item.symbol)}>
        <div className="row-main"><div className="row-title">{item.name}</div>
          <div className="row-sub">{item.symbol} · {item.kind} · {item.place}</div>
          {item.isin && <small className="muted">{item.isin}</small>}
        </div>
      </button>
      <button className="chip" aria-pressed={selected.includes(item.symbol)}
        aria-label={'Comparer ' + item.symbol} disabled={busy || (selected.length >= 4 && !selected.includes(item.symbol))}
        onClick={() => toggle(item.symbol)}>{selected.includes(item.symbol) ? 'Ajouté' : '+ Comparer'}</button>
    </div>)}
    {limit < results.length && <button className="chip" onClick={() => setLimit(n => n + 12)}>Plus de titres</button>}
  </section>
}
