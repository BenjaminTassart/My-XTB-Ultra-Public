import { alertPrice } from '../percentageAlert.js'
import { Balance } from '../components/Overview.jsx'
import { orderKey } from '../dashboard.js'
import QuoteInfo from '../components/QuoteInfo.jsx'
import React, { useEffect, useState } from 'react'
import { api } from '../api.js'
import { Logo } from '../components/StockSheet.jsx'
import { money, signedPct, timeAgo, trend } from '../format.js'
import { useRate, useDisplayCurrency } from '../currency.js'
import CurrencyToggle from '../components/CurrencyToggle.jsx'

function FavRow({ f, onOpen }) {
  const fx = useRate(f.currency)
  const { rate, currency } = fx
  return (
    <button className="row" onClick={() => onOpen(f.symbol)}>
      <Logo src={f.logo} label={f.symbol} />
      <div className="row-main">
        <div className="row-title">{f.symbol}</div>
        <div className="row-sub">{f.error ? f.error.message : f.name}</div>
        {!f.error && <QuoteInfo data={f} fx={fx} />}
      </div>
      {!f.error && (
        <div className="row-end">
          <div className="big">{money(f.price == null ? null : f.price * rate, currency)}</div>
          <div className={trend(f.change)}>{signedPct(f.changePercent)}</div>
        </div>
      )}
    </button>
  )
}

function Panel({ path, children }) {
  const [items, setItems] = useState(null)
  const [error, setError] = useState('')
  const [attempt, retry] = useState(0)
  useEffect(() => {
    let alive = true
    setError('')
    api.request(path).then(d => { if (alive) setItems(d.items) })
      .catch(e => { if (alive) setError(e.message) })
    return () => { alive = false }
  }, [path, attempt])
  if (error) return <div role="alert" className="banner error">{error}
    <button className="link" onClick={() => retry(v => v + 1)}>Réessayer</button>
  </div>
  if (!items) return <div className="skeleton" role="status">Chargement…</div>
  return children(items)
}


function Favorites({ items, onOpen, search }) {
  const [editing, edit] = useState(false)
  const [failed, fail] = useState(false)
  const [order, setOrder] = useState(() => {
    try {
      const value = JSON.parse(localStorage.getItem(orderKey))
      if (Array.isArray(value)) return value
    } catch { /* ordre initial du serveur */ }
    return []
  })
  useEffect(() => {
    const kept = order.filter(symbol => items.some(f => f.symbol === symbol))
    if (kept.length !== order.length) {
      try { localStorage.setItem(orderKey, JSON.stringify(kept)) } catch { fail(true) }
    }
  }, [items, order])
  const rank = f => order.includes(f.symbol) ? order.indexOf(f.symbol) : order.length
  const sorted = [...items].sort((a, b) => rank(a) - rank(b))
  function move(i, delta) {
    const next = sorted.map(f => f.symbol)
    next.splice(i + delta, 0, next.splice(i, 1)[0])
    setOrder(next)
    try { localStorage.setItem(orderKey, JSON.stringify(next)) } catch { fail(true) }
  }
  return <>
    <div className="head-row">
      <h2>Favoris</h2>
      {items.length > 1 && <button className="link" onClick={() => edit(!editing)}>{editing ? 'Terminer' : 'Réorganiser'}</button>}
      <button className="link" onClick={search}>+ Ajouter</button>
    </div>
    {!items.length && <p className="muted">Ajoute un titre depuis sa fiche pour suivre son cours ici.</p>}
    {editing && <small className="muted">Ordre enregistré sur cet appareil.</small>}
    {failed && <p role="alert">Impossible de mémoriser cet ordre.</p>}
    {sorted.map((f, i) => editing ? <div className="detail" key={f.symbol}>
      <b>{f.symbol}</b><span>{i + 1} / {items.length}</span>
      <button className="chip" aria-label={'Monter ' + f.symbol} disabled={!i} onClick={() => move(i, -1)}>↑</button>
      <button className="chip" aria-label={'Descendre ' + f.symbol} disabled={i === items.length - 1} onClick={() => move(i, 1)}>↓</button>
    </div> : <FavRow key={f.symbol} f={f} onOpen={onOpen} />)}
  </>
}

export default function Home({ version, onOpen, go }) {
  const [currency] = useDisplayCurrency()
  return <>
    <header className="head-row">
      <div><small className="eyebrow">{new Date().toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' })}</small>
        <h1>Vue d’ensemble</h1></div>
      <CurrencyToggle />
    </header>
    <div className="dashboard">
      <section className="card pad hero">
        <div className="head-row"><h2>Valorisation</h2><button className="link" onClick={() => go('portfolio')}>Portefeuille</button></div>
        <Panel key={currency} path={'/valuations?currency=' + currency}>{items => <Balance items={items} currency={currency}/>}</Panel>
      </section>
      <section className="card pad">
        <div className="head-row"><h2>Alertes de prix</h2><button className="link" onClick={() => go('portfolio', 'alerts')}>Gérer</button></div>
        <Panel path="/alerts">{items => <>
          <div className="counts">
            <div><strong>{items.filter(a => !a.triggered_at).length}</strong>En attente</div>
            <div><strong>{items.filter(a => a.triggered_at).length}</strong>Déclenchées</div>
          </div>
          {!items.length && <p className="muted">Choisis un seuil sur la fiche d’un titre pour créer ta première alerte.</p>}
          {items.slice(0, 3).map(a => <button className="detail" key={a.id} onClick={() => onOpen(a.symbol)}>
            <b>{a.symbol}</b><span>{a.direction === 'above' ? '≥' : '≤'} {alertPrice(a.threshold, a.currency)}</span>
            <small className={a.triggered_at ? 'up' : 'muted'}>{a.triggered_at ? 'Atteint' : 'En attente'}</small>
          </button>)}
        </>}</Panel>
      </section>
      <section className="card pad watch">
        <Panel key={version} path="/favorites">{items => <Favorites items={items} onOpen={onOpen} search={() => go('search')} />}</Panel>
      </section>
      <section className="card pad news">
        <div className="head-row"><h2>Actualités</h2></div>
        <Panel path="/news">{items => items.length ? items.map(n =>
          <a key={n.link} href={n.link} target="_blank" rel="noopener noreferrer">
            <div className="news-title">{n.title}</div>
            <div className="news-meta">{[n.source, timeAgo(n.ts)].filter(Boolean).join(' · ')}</div>
          </a>) : <p className="muted">Aucune actualité pour le moment.</p>}</Panel>
      </section>
    </div>
  </>
}
