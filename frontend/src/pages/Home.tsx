import type { QuoteMetadata } from '../components/QuoteInfo.tsx'
import type { OpenStock, Navigate } from '../navigation.ts'

type Favorite = QuoteMetadata & {
  symbol: string, currency: string, name: string, price: number | null,
  change: number | null, changePercent: number | null, error?: { message: string }
}
type News = { link: string, title: string, source: string, ts: number }
type Alert = { currency: string, threshold: number, direction: string, id: string, symbol: string, triggered_at: number | null }

import { Empty, Section, ListRow, Skeleton } from '../components/UI.tsx'
import { alertCondition } from '../percentageAlert.ts'
import { Balance } from '../components/Overview.tsx'
import { orderKey } from '../dashboard.ts'
import QuoteInfo from '../components/QuoteInfo.tsx'
import React, { useEffect, useState } from 'react'
import { api } from '../api.ts'
import Logo from '../components/Logo.tsx'
import { money, signedPct, timeAgo, trend } from '../format.ts'
import { useRate, useDisplayCurrency } from '../currency.ts'
import CurrencyToggle from '../components/CurrencyToggle.tsx'

function FavRow({ f, onOpen }: { f: Favorite, onOpen: OpenStock }) {
  const fx = useRate(f.currency)
  const { rate, currency } = fx
  return <ListRow onClick={() => onOpen(f.symbol)} icon={<Logo symbol={f.symbol} />}
    title={f.symbol} subtitle={f.error ? f.error.message : f.name}
    end={!f.error && <>
      <span className="big">{money(f.price == null ? null : f.price * rate, currency)}</span>
      <small className={trend(f.change)}>{signedPct(f.changePercent)}</small>
    </>}>
    {!f.error && <QuoteInfo compact data={f} fx={fx} />}
  </ListRow>
}

function Panel<T>({ path, children }: { path: string, children: (items: T[], refresh: () => void) => React.ReactNode }) {
  const [items, setItems] = useState<T[] | null>(null)
  const [error, setError] = useState('')
  const [attempt, retry] = useState(0)
  useEffect(() => {
    let alive = true
    setError('')
    api.request(path).then(d => { if (alive) setItems(d.items) })
      .catch(e => { if (alive) setError(e.message) })
    const refresh = () => retry(v => v + 1)
    if (path === '/alerts') window.addEventListener('xtb-alerts-checked', refresh)
    return () => {
      alive = false
      window.removeEventListener('xtb-alerts-checked', refresh)
    }
  }, [path, attempt])
  if (error) return <div role="alert" className="banner error">{error}
    <button className="link" onClick={() => retry(v => v + 1)}>Réessayer</button>
  </div>
  if (!items) return <Skeleton />
  return children(items, () => { setItems(null); retry(v => v + 1) })
}


function Favorites({ items, onOpen, search }: { items: Favorite[], onOpen: OpenStock, search: () => void }) {
  const [editing, edit] = useState(false)
  const [failed, fail] = useState(false)
  const [order, setOrder] = useState<string[]>(() => {
    try {
      const value = JSON.parse(localStorage.getItem(orderKey) ?? '[]')
      if (Array.isArray(value) && value.every(v => typeof v === "string")) return value
    } catch { /* ordre initial du serveur */ }
    return []
  })
  useEffect(() => {
    const kept = order.filter(symbol => items.some(f => f.symbol === symbol))
    if (kept.length !== order.length) {
      try { localStorage.setItem(orderKey, JSON.stringify(kept)) } catch { fail(true) }
    }
  }, [items, order])
  const rank = (f: Favorite) => order.includes(f.symbol) ? order.indexOf(f.symbol) : order.length
  const sorted = [...items].sort((a, b) => rank(a) - rank(b))
  function move(i: number, delta: number) {
    const next = sorted.map(f => f.symbol)
    next.splice(i + delta, 0, next.splice(i, 1)[0])
    setOrder(next)
    try { localStorage.setItem(orderKey, JSON.stringify(next)) } catch { fail(true) }
  }
  return <>
    <div className="head-row">
      <h2>Favoris</h2>
      {items.length > 1 && <button className="link" onClick={() => edit(!editing)}>{editing ? 'Terminer' : 'Réorganiser'}</button>}
      {items.length > 0 && <button className="link" onClick={search}>+ Ajouter</button>}
    </div>
    {!items.length && <Empty action="Rechercher un titre" onClick={search}>Ajoute un favori depuis sa fiche pour suivre son cours ici.</Empty>}
    {editing && <small className="muted">Ordre enregistré sur cet appareil.</small>}
    {failed && <p role="alert">Impossible de mémoriser cet ordre.</p>}
    {sorted.map((f, i) => editing ? <div className="detail" key={f.symbol}>
      <Logo symbol={f.symbol} compact /><b>{f.symbol}</b><span>{i + 1} / {items.length}</span>
      <button className="chip" aria-label={'Monter ' + f.symbol} disabled={!i} onClick={() => move(i, -1)}>↑</button>
      <button className="chip" aria-label={'Descendre ' + f.symbol} disabled={i === items.length - 1} onClick={() => move(i, 1)}>↓</button>
    </div> : <FavRow key={f.symbol} f={f} onOpen={onOpen} />)}
  </>
}

export default function Home({ version, onOpen, go }: { version: number, onOpen: OpenStock, go: Navigate }) {
  const [currency] = useDisplayCurrency()
  return <>
    <header className="head-row">
      <div><small className="eyebrow">{new Date().toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' })}</small>
        <h1>Vue d’ensemble</h1></div>
      <CurrencyToggle />
    </header>
    <div className="dashboard">
      <Section className="hero" title="Valorisation" actions={<button className="link" onClick={() => go('portfolio')}>Portefeuille</button>}>
        <Panel<{day: string, value: number, net_value: number | null}> key={currency} path={'/valuations?currency=' + currency}>{items =>
          <Balance items={items} currency={currency} onStart={() => go('portfolio', 'activity')} />}</Panel>
      </Section>
      <Section title="Alertes de prix" actions={<button className="link" onClick={() => go('portfolio', 'alerts')}>Gérer</button>}>
        <Panel<Alert> path="/alerts">{items => items.length ? <>
          <div className="counts">
            <div><strong>{items.filter(a => !a.triggered_at).length}</strong>En attente</div>
            <div><strong>{items.filter(a => a.triggered_at).length}</strong>Déclenchées</div>
          </div>
          {items.slice(0, 3).map(a => <button className="detail" key={a.id} onClick={() => onOpen(a.symbol)}>
            <Logo symbol={a.symbol} compact /><b>{a.symbol}</b><span>{alertCondition(a)}</span>
            <small className={a.triggered_at ? '' : 'muted'}>{a.triggered_at ? 'Atteint' : 'En attente'}</small>
          </button>)}
        </> : <Empty action="Créer une alerte" onClick={() => go('portfolio', { kind: 'alerts' })}>
          Choisis le seuil de prix ou de variation à surveiller.
        </Empty>}</Panel>
      </Section>
      <Section className="watch">
        <Panel<Favorite> key={version} path="/favorites">{items => <Favorites items={items} onOpen={onOpen} search={() => go('search')} />}</Panel>
      </Section>
      <Section className="news" title="Actualités">
        <Panel<News> path="/news">{(items, refresh) => items.length ? items.map(n =>
          <a key={n.link} href={n.link} target="_blank" rel="noopener noreferrer">
            <div className="news-title">{n.title}</div>
            <div className="news-meta">{[n.source, timeAgo(n.ts)].filter(Boolean).join(' · ')}</div>
          </a>) : <Empty action="Actualiser les actualités" onClick={refresh}>Aucune actualité pour le moment.</Empty>}</Panel>
      </Section>
    </div>
  </>
}
