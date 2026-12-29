import type { QuoteMetadata } from '../components/QuoteInfo.tsx'
import type { Kind, Intent } from '../navigation.ts'

type Lot = QuoteMetadata & {
  id: number, symbol: string, name?: string, currency: string, quantity: number,
  initial_quantity: number, entry_price: number, purchase_date?: string, value: number | null,
  unrealized: number | null, gain_pct: number | null, error?: string, movements?: unknown[],
  fx_date?: string, fx_stale?: boolean
}
type Alert = {
  id: number, symbol: string, currency: string, recurring: boolean, daily: boolean,
  triggered_at: number | null, daily_change: number | null, price: number | null
}
type Trigger = Pick<Alert, 'id' | 'symbol' | 'currency' | 'daily' | 'daily_change'> & {
  market_time: string, triggered_at: number, price: number
}
type Holdings = {
  items: Lot[], currency: string, complete: boolean, stale: boolean, today?: string,
  cash: { portfolio_name?: string, kind: string, currency: string }[],
  total: number | null, subtotal?: number, cash_total: number | null, net_value: number | null, cash_stale: boolean
}
type AlertList = { items: Alert[], adaptive: boolean, checks: unknown }
type Form = { kind: Kind, id?: number, symbol: string, currency: string }
type Draft = Lot | Alert | { symbol: string, currency: string, basis: number, percent: string, direction: string }
type Panel = { destination?: string } & (
  | { type: 'edit', form: Form }
  | { type: 'lot', lot: Lot }
  | { type: 'cash' | 'add' | 'csv' | 'xtb' }
)
type Work = () => Promise<void>
type Prompt = { title: string, detail: React.ReactNode, label?: string, danger?: boolean, work: Work }
type Assign = (id: number, name: string) => void
type Change = (name: string) => void
type Callback = () => void

import { alertCondition, alertPrice } from '../percentageAlert.js'
import DividendForecast from '../components/DividendForecast.jsx'
import XtbImport from '../components/XtbImport.jsx'
import { Exchange } from '../components/Performance.jsx'
import Cash from '../components/Cash.jsx'
import { Allocation, Calendar } from '../components/Overview.jsx'
import { Ledger, Valuations, ImportPurchases } from '../components/Ledger.jsx'
import QuoteInfo from '../components/QuoteInfo.tsx'
import React, { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api.js'
import { useDisplayCurrency } from '../currency.ts'
import CurrencyToggle from '../components/CurrencyToggle.tsx'
import Icon from '../components/Icon.jsx'
import Logo from '../components/Logo.jsx'
import { Confirmation, Section, SegmentedControl, Sheet, InfoTip, Empty, Skeleton, ListRow } from '../components/UI.tsx'
import { money, quantity, signedPct, trend } from '../format.js'

import TradeForm, { empty } from '../components/TradeForm.jsx'

import AlertChecks from '../components/AlertChecks.jsx'
import { accountOf, missingBalances, portfolioNames, portfolioView } from '../dashboard.js'

function Destination({ names, value, onChange, disabled }: { names: string[], value: string, onChange: Change, disabled: boolean }) {
  const [creating, setCreating] = useState(false)
  return <div className="destination">
    <label>Portefeuille de destination
      <select className="input" value={creating ? '' : value} disabled={disabled}
        onChange={e => { setCreating(!e.target.value); onChange(e.target.value) }}>
        {[...new Set(['Principal', ...names])].map(name => <option key={name}>{name}</option>)}
        <option value="">Nouveau portefeuille…</option>
      </select>
    </label>
    {creating && <label>Nom du portefeuille
      <input className="input" value={value} onChange={e => onChange(e.target.value)}
        placeholder="Ex. PEA" maxLength={48} required disabled={disabled} />
    </label>}
  </div>
}

function AccountFilter({ names, filter, onSelect }: { names: string[], filter: string, onSelect: Change }) {
  return <div className="account-filter">
    <select aria-label="Portefeuille affiché"
      value={filter} onChange={e => onSelect(e.target.value)}>
      <option value="">Tous les portefeuilles</option>
      {names.map(name => <option key={name}>{name}</option>)}
    </select>
    <InfoTip title="Sélection du portefeuille">
      <p>La sélection s’applique au total, au bilan, aux titres, aux liquidités, aux dividendes et à l’historique. Les alertes sont communes.</p>
      <p>Le gain latent de chaque lot inclut ses frais d’achat et exclut le change et les dividendes. Ouvre le lot pour consulter son journal ou le déplacer.</p>
    </InfoTip>
  </div>
}

function LotPortfolio({ lot, busy, onAssign }: { lot: Lot, busy: boolean, onAssign: Assign }) {
  const [name, setName] = useState(accountOf(lot))
  return <details>
    <summary>Portefeuille · {accountOf(lot)}</summary>
    <form onSubmit={e => { e.preventDefault(); onAssign(lot.id, name) }}>
      <label>Portefeuille existant ou nouveau<input className="input" list="portfolio-names"
        value={name} onChange={e => setName(e.target.value)} required maxLength={48} /></label>
      <button className="btn" disabled={busy || !name.trim() || name.trim() === accountOf(lot)}>Déplacer ce lot</button>
    </form>
  </details>
}

function TriggerHistory({ id }: { id: number }) {
  const [rows, setRows] = useState<Trigger[] | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function load() {
    setBusy(true)
    setError('')
    try {
      const data = await api.request('/alerts/' + encodeURIComponent(id) + '/history')
      setRows(data.items)
    } catch (e) { setError(e instanceof Error ? e.message : String(e)) } finally { setBusy(false) }
  }
  return <details onToggle={e => { if (e.currentTarget.open && !rows && !busy) load() }}>
    <summary>Historique des déclenchements</summary>
    <small className="muted">50 derniers déclenchements, même sans notification envoyée.</small>
    {busy && <Skeleton />}
    {error && <p role="alert">{error} <button type="button" className="chip" onClick={load}>Réessayer</button></p>}
    {rows?.length === 0 && <p>Aucun déclenchement enregistré depuis la mise en place de l’historique.</p>}
    {rows?.map(row => <p key={row.id}>
      <strong>{row.symbol} {alertCondition(row)}</strong>
      {row.daily && <><br />Variation observée {alertPrice(row.daily_change, '%')}</>}
      <br />Cours observé {alertPrice(row.price, row.currency)}
      <br /><small>Déclenchée le {new Date(row.triggered_at * 1000).toLocaleString('fr-FR')}</small>
      <br /><small className="muted">Cotation du {row.market_time.length === 10
        ? row.market_time.split('-').reverse().join('/') : new Date(row.market_time).toLocaleString('fr-FR')}</small>
    </p>)}
  </details>
}

const tabs: [string, string][] = [['positions', 'Positions'], ['bilan', 'Bilan'], ['alerts', 'Alertes'], ['activity', 'Activité']]
const additions: [Kind | "csv" | "xtb", string, string][] = [
  ['positions', 'Ajouter une position', 'briefcase'],
  ['alerts', 'Créer une alerte', 'bell'],
  ['csv', 'Importer des achats CSV', 'file'],
  ['xtb', 'Importer un relevé XTB (.xlsx)', 'file'],
]

function Summary({ data, reload, busy }: { data: Holdings, reload: Callback, busy: boolean }) {
  const withCash = data.cash.length > 0
  const missing = withCash ? missingBalances(data) : []
  const incomplete = !data.complete || (withCash && data.cash_total == null)
  return <section className="portfolio-total">
    <div className="head-row">
      <div className="portfolio-value">
        <span className={incomplete ? 'warning' : 'muted'}>{incomplete ? 'Total indisponible · titres valorisés' : withCash ? 'Total avec liquidités' : 'Valeur des titres'}</span>
        <div className="price">{money(incomplete ? data.subtotal ?? data.total : withCash ? data.net_value : data.total, data.currency)}</div>
      </div>
      <div className="summary-controls"><CurrencyToggle />
      <button className="icon-btn" aria-label="Actualiser le portefeuille" disabled={busy} onClick={reload}><Icon name="refresh" /></button></div>
    </div>
    {withCash && <div className="breakdown">
      <div><small>{data.complete ? 'Titres' : 'Titres valorisés'}</small><strong>{money(data.total ?? data.subtotal, data.currency)}</strong></div>
      <div><small>Liquidités suivies</small><strong>{money(data.cash_total, data.currency)}</strong></div>
    </div>}
    {missing.length > 0 && <p className="warning">Liquidités non suivies pour {missing.join(', ')}.</p>}
    {!data.complete && <p className="warning">Les positions sans cours ou sans taux de change sont exclues.</p>}
    {withCash && data.cash_total == null && <p className="warning">Conversion des liquidités indisponible.</p>}
    {data.stale && <p className="warning">Estimation avec des cours ou taux périmés.</p>}
    {data.cash_stale && <p className="warning">Taux de change des liquidités périmé.</p>}
  </section>
}

function Positions({ data, onOpen, onAdd, onImport, onCash }: { data: Holdings, onOpen: (lot: Lot) => void, onAdd: Callback, onImport: Callback, onCash: Callback }) {
  const [catalog, setCatalog] = useState<Record<string, {name: string}>>({})
  useEffect(() => {
    let active = true
    api.request('/catalog').then(d => {
      if (active) setCatalog(Object.fromEntries(d.items.map((i: { symbol: string }) => [i.symbol, i])))
    }).catch(() => { /* Le symbole suffit en l’absence du catalogue local. */ })
    return () => { active = false }
  }, [])
  if (!data.items.length) return <section className="card list portfolio-start">
    <h2>{data.cash.length ? 'Ajouter tes titres' : 'Commencer le suivi'}</h2>
    <ListRow title="Importer depuis XTB" subtitle="Vérifie les opérations du fichier Excel avant de les ajouter."
      icon={<Icon name="file" />} end={<Icon name="arrow" />} onClick={onImport} />
    <ListRow title="Saisir une position" subtitle="Indique la date, la quantité et le prix d’achat."
      icon={<Icon name="briefcase" />} end={<Icon name="arrow" />} onClick={onAdd} />
    {!data.cash.length && <ListRow title="Renseigner le solde initial" subtitle="Liquidités disponibles en début de journée."
      icon={<Icon name="bank" />} end={<Icon name="arrow" />} onClick={onCash} />}
  </section>
  const lots = data.items
  return <>
    <div className="list card positions">
      {lots.map(p => <ListRow key={p.id} onClick={() => onOpen(p)}
        icon={<Logo symbol={p.symbol} />} title={p.name || catalog[p.symbol]?.name || p.symbol}
        subtitle={p.symbol + ' · ' + (p.quantity ? quantity(p.quantity) + ' titre' + (p.quantity > 1 ? 's' : '') : 'Clôturée')}
        end={<><span className="big">{money(p.value, data.currency)}</span>
          {p.quantity > 0 ? <small className={trend(p.unrealized)}>{p.unrealized != null && p.unrealized > 0 && '+'}{money(p.unrealized, p.currency)}
            {p.gain_pct != null && ' · ' + signedPct(p.gain_pct)}</small> : <small className="muted">Clôturée</small>}</>}>
        {p.error ? <small className="warning">Valeur indisponible</small> : p.quantity > 0 && <QuoteInfo compact data={p} />}
        {p.fx_stale && <small className="warning">Taux périmé</small>}
      </ListRow>)}
    </div>
    {data.complete && data.total != null && data.total > 0 && <Section><Allocation data={data} /></Section>}
  </>
}

function Alerts({ alerts, adaptive, checks, busy, onCheck, onAdd, onEdit, onRemove }: { alerts: Alert[], adaptive: boolean, checks: unknown, busy: boolean, onCheck: Callback, onAdd: Callback, onEdit: (a: Alert) => void, onRemove: (a: Alert) => void }) {
  return <>
    <AlertChecks checks={checks} active={alerts.some(a => a.triggered_at == null || a.recurring)} />
    <div className="head-row">
      <button className="btn" disabled={busy} onClick={onCheck}><Icon name="refresh" />Vérifier maintenant</button>
      <InfoTip title="Fonctionnement des alertes">
        <p>Les vérifications programmées utilisent un cours de moins de 30 minutes ou une séance du jour UTC. Une variation entre deux contrôles peut passer inaperçue.</p>
        {adaptive && <p>Mode économique actif. L’intervalle varie de 15 minutes à 4 heures selon la distance au seuil.</p>}
        <p>Les notifications se règlent dans Paramètres.</p>
      </InfoTip>
    </div>
    {!alerts.length ? <Empty action="Créer une alerte" onClick={onAdd}>Aucune alerte enregistrée.</Empty> :
      <div className="card list">{alerts.map(a => <article key={a.id} className="alert-item">
        <div className="ticker"><Logo symbol={a.symbol} compact /><strong>{a.symbol} {alertCondition(a)}</strong></div>
        {a.daily && a.daily_change != null && <p>Variation observée {alertPrice(a.daily_change, '%')}</p>}
        {a.recurring && <p className="muted">{a.triggered_at ? 'Récurrente · En attente du retour de l’autre côté du seuil' : 'Récurrente · Armée'}</p>}
        <p className="muted">{a.triggered_at ? 'Déclenchée le ' + new Date(a.triggered_at * 1000).toLocaleString('fr-FR') + ' · ' + money(a.price, a.currency) : 'En attente du seuil'}</p>
        <TriggerHistory id={a.id} />
        <div className="chips">
          <button className="chip" disabled={busy} onClick={() => onEdit(a)}>Modifier / réarmer</button>
          <button className="chip" disabled={busy} onClick={() => onRemove(a)}>Supprimer</button>
        </div>
      </article>)}</div>}
  </>
}

function LotDetails({ p, data, names, busy, action, ask, reload, assign, edit, remove }: { p: Lot, data: Holdings, names: string[], busy: boolean, action: (work: Work) => void, ask: (prompt: Prompt) => void, reload: Callback, assign: Assign, edit: (kind: Kind, item: Draft) => void, remove: (kind: "positions", item: Lot) => void }) {
  return <>
    <div className="price">{money(p.value, data.currency)}</div>
    <p>{quantity(p.quantity)} titres · entrée {money(p.entry_price, p.currency)}</p>
    {!p.error && p.quantity > 0 && <QuoteInfo data={p} />}
    {p.fx_date && <small className={p.fx_stale ? 'warning' : 'muted'}>Change du {p.fx_date}{p.fx_stale && ' · taux périmé'}</small>}
    {p.error && <p className="warning">{p.error}</p>}
    <datalist id="portfolio-names">{[...new Set(['Principal', ...names])].map(name => <option key={name} value={name} />)}</datalist>
    <LotPortfolio key={accountOf(p)} lot={p} busy={busy} onAssign={assign} />
    <Exchange key={data.currency} p={p} currency={data.currency} />
    <h3>Journal</h3>
    <Ledger p={p} action={action} ask={ask} busy={busy} reload={reload} />
    <div className="chips">
      {p.quantity > 0 && p.entry_price > 0 && <button className="chip" disabled={busy} onClick={() => edit('alerts', {
        symbol: p.symbol, currency: p.currency, basis: p.entry_price, percent: '', direction: 'below'
      })}>Alerte en % sur {p.symbol}</button>}
      <button className="chip" disabled={busy || !!p.movements?.length} onClick={() => edit('positions', { ...p, purchase_date: p.purchase_date || '' })}>Modifier</button>
      <button className="chip" disabled={busy} onClick={() => remove('positions', p)}>Supprimer</button>
    </div>
    {!!p.movements?.length && <small className="muted">Pour modifier l’achat, retire d’abord les opérations du journal.</small>}
  </>
}

export default function Portfolio({ intent }: { intent: Intent }) {
  const [currency] = useDisplayCurrency()
  const [tab, setTab] = useState(() => {
    const view = new URLSearchParams(location.search).get('view')
    return (typeof intent === "object" && intent?.kind) || (typeof intent === 'string' ? intent :
      view && tabs.some(([id]) => id === view) ? view : 'positions')
  })
  const [panel, setPanel] = useState<Panel | null>(() => typeof intent === "object" && intent?.kind ? { type: 'edit', form: { ...empty, ...intent } } : null)
  const [confirmation, ask] = useState<Prompt | null>(null)
  const [data, setData] = useState<Holdings | null>(null)
  const [alerts, setAlerts] = useState<AlertList | null>(null)
  const [filter, setFilter] = useState('')
  const [revision, setRevision] = useState(0)
  const [busy, setBusy] = useState(false)
  const [loadError, setLoadError] = useState('')
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const feedbackRef = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (error || message) feedbackRef.current?.scrollIntoView({ block: 'center' })
  }, [error, message])
  useEffect(() => {
    let active = true
    setData(null); setAlerts(null); setLoadError('')
    const failed = (e: Error) => { if (active) setLoadError(e.message) }
    api.request('/portfolio?currency=' + currency).then(p => { if (active) setData(p) }).catch(failed)
    let request = 0
    const loadAlerts = () => {
      const current = ++request
      api.request('/alerts').then(a => { if (active && current === request) setAlerts(a) })
        .catch(e => { if (current === request) failed(e) })
    }
    loadAlerts()
    window.addEventListener('xtb-alerts-checked', loadAlerts)
    return () => {
      active = false
      window.removeEventListener('xtb-alerts-checked', loadAlerts)
    }
  }, [currency, revision])
  const names = portfolioNames(data)
  const selected = names.includes(filter) ? filter : ''
  const forNewLot = panel?.type === 'edit' && panel.form.kind === 'positions' && panel.form.id == null
  const importing = panel?.type === 'csv' || panel?.type === 'xtb'
  const destination = panel?.destination ?? (selected || 'Principal')
  const target = destination.trim().replace(/\s+/gu, ' ')
  const view: Holdings | null = useMemo(() => portfolioView(data, selected), [data, selected])
  const legacyUnits = data?.cash.filter(e => !e.portfolio_name && e.kind === 'OPEN').map(e => e.currency) || []
  const open = (next: Panel) => { setError(''); setMessage(''); setPanel(next) }
  const close = () => { setPanel(null); setError('') }
  const reload = () => { close(); setRevision(v => v + 1) }
  const edit = (kind: Kind, item?: Draft) => open({ type: 'edit', form: { ...empty, ...item, kind } })
  async function action(work: Work) {
    setBusy(true); setError(''); setMessage('')
    try { await work() } catch (e) { setError(e instanceof Error ? e.message : String(e)) } finally { setBusy(false) }
  }
  function assign(id: number, name: string) {
    const work = async () => {
      const result = await api.request('/positions/' + id + '/portfolio', { method: 'PUT', body: { name } })
      setFilter(result.portfolio_name)
      reload()
    }
    const lot = data?.items.find(p => p.id === id)
    if (!data || !lot) return
    const unit = lot.currency === 'GBX' ? 'GBP' : lot.currency
    if (data.cash.some(e => e.currency === unit && e.portfolio_name &&
        [accountOf(lot), name.trim().replace(/\s+/gu, ' ')].includes(e.portfolio_name))) {
      ask({ title: 'Déplacer le lot ' + lot.symbol + ' ?', label: 'Déplacer', work,
        detail: <p>Le journal de ce lot passera de {accountOf(lot)} à {name}. Les soldes en {unit} seront recalculés. Les dépôts et retraits resteront à leur place. Certains anciens relevés pourront être signalés comme modifiés.</p> })
    } else action(work)
  }
  function remove(...[kind, item]: ['positions', Lot] | ['alerts', Alert]) {
    const lot = kind === 'positions'
    ask({
      title: lot ? 'Supprimer le lot ' + item.symbol + ' ?' : 'Supprimer l’alerte ' + item.symbol + ' ?',
      detail: lot ? <>
        <p>{accountOf(item)} · {quantity(item.initial_quantity)} titre(s) à {money(item.entry_price, item.currency)}
          {item.purchase_date && ' · ' + item.purchase_date}</p>
        <p>Le lot et toutes les opérations de son journal seront supprimés définitivement.</p>
      </> : <>
        <p>{item.symbol} {alertCondition(item)}</p>
        <p>Cette alerte et son historique de déclenchement seront supprimés définitivement.</p>
      </>,
      danger: true,
      work: async () => {
        await api.request('/' + kind + '/' + item.id, { method: 'DELETE' })
        setMessage(lot ? 'Lot ' + item.symbol + ' supprimé.' : 'Alerte ' + item.symbol + ' supprimée.')
        reload()
      },
    })
  }
  function check() {
    action(async () => {
      const r = await api.request('/alerts/check', { method: 'POST' })
      setMessage(r.busy ? 'Vérification déjà en cours.' : r.triggered + ' alerte(s) déclenchée(s), ' + (r.rearmed ?? 0) + ' réarmée(s), ' + r.sent + ' notification(s) envoyée(s). ' + r.warnings.join(' '))
      reload()
    })
  }
  const panelTitle = panel?.type === 'edit'
    ? (panel.form.id != null ? 'Modifier' : 'Ajouter') + (panel.form.kind === 'alerts' ? ' une alerte' : ' une position')
    : panel?.type === 'lot' ? <span className="ticker"><Logo symbol={panel.lot.symbol} />{panel.lot.symbol}</span>
      : (panel?.type === 'add' ? 'Ajouter' : panel?.type === 'cash' ? 'Liquidités' : undefined) || additions.find(([kind]) => kind === panel?.type)?.[1]
  const feedback = error && <div className="banner" role="alert" ref={feedbackRef}>{error}</div>
  const props = { busy, action, ask, reload }
  const afterImport = (count: number) => {
    if (count) { setFilter(target); setTab('positions') }
    reload()
  }
  return <>
    <header className="head-row portfolio-heading">
      <h1>Portefeuille</h1>
      <button className="btn primary" disabled={busy} onClick={() => open({ type: 'add' })}><Icon name="plus" />Ajouter</button>
    </header>
    {loadError && <div className="banner" role="alert">{loadError}<button className="chip" onClick={reload}>Réessayer</button></div>}
    {!panel && feedback}
    {message && <div className="banner" role="status" ref={feedbackRef}>{message}</div>}
    {names.length > 0 && <AccountFilter names={names} filter={selected} onSelect={setFilter} />}
    {view && selected && !view.items.length && !view.cash.length
      ? <p className="muted">Aucun avoir suivi. Les anciens relevés sont disponibles dans Activité.</p>
      : view ? <Summary data={view} busy={busy} reload={reload} /> : !loadError && <Skeleton label="Chargement du portefeuille…" />}
    {!!legacyUnits.length && <div className="banner">
      Les soldes communs en {legacyUnits.join(', ')} figurent uniquement dans le total général.
      <button className="chip" onClick={() => open({ type: 'cash' })}>Répartir les liquidités</button>
    </div>}
    <div className="portfolio-nav">
      <SegmentedControl options={tabs} label="Rubriques du portefeuille" value={tab} onChange={setTab} className="tabs" />
    </div>
    <div className="stack">
      {tab === 'positions' && view && <Positions key={selected} data={view}
        onOpen={lot => open({ type: 'lot', lot })} onAdd={() => edit('positions')}
        onImport={() => open({ type: 'xtb' })} onCash={() => open({ type: 'cash' })} />}
      {tab === 'alerts' && selected && <small className="muted">Alertes de tous les portefeuilles</small>}
      {tab === 'alerts' && (alerts ? <Alerts alerts={alerts.items} adaptive={alerts.adaptive} checks={alerts.checks} busy={busy} onCheck={check}
        onAdd={() => edit('alerts')} onEdit={a => edit('alerts', a)} onRemove={a => remove('alerts', a)} /> : !loadError && <Skeleton />)}
      {['activity', 'bilan'].includes(tab) && view?.currency === currency &&
        <Valuations key={currency + ':' + selected} selected={selected} currency={currency} data={view} busy={busy} action={action}
          assessment={tab === 'bilan'} onCash={() => open({ type: 'cash' })} onPositions={() => setTab('positions')}
          initiallyOpen={intent === 'activity'} onAdd={() => edit('positions')} />}
      {tab === 'activity' && view && <>
        <div className="card list"><ListRow title="Liquidités" subtitle={view.cash.length ? money(view.cash_total, currency) : 'Renseigner un solde'}
          end={<Icon name="arrow" />} onClick={() => open({ type: 'cash' })} /></div>
        {!!view.items.length && <>
          <h2>Dividendes</h2>
          <Calendar items={view.items} />
          <DividendForecast key={selected} items={view.items} today={view.today || new Date().toISOString().slice(0, 10)} />
        </>}
      </>}
    </div>
    {panel && <Sheet title={panelTitle} onClose={close} busy={busy} key={panel.type}>
      {feedback}
      {(forNewLot || importing || panel.type === 'cash') && <Destination names={names} value={destination} disabled={busy}
        onChange={value => setPanel(prev => prev && ({ ...prev, destination: value }))} />}
      {panel.type === 'add' && additions.map(([kind, label, icon]) =>
        <ListRow title={label} key={kind} icon={<Icon name={icon} />} end={<Icon name="arrow" />}
          onClick={() => kind === 'csv' || kind === 'xtb' ? open({ type: kind }) : edit(kind)} />)}
      {panel.type === 'lot' && data && <LotDetails {...props} p={panel.lot} data={data} names={names} assign={assign} edit={edit} remove={remove} />}
      {panel.type === 'edit' && <TradeForm initial={panel.form} destination={forNewLot ? target : null} busy={busy} action={action} onCancel={close} onSaved={(conversion?: string) => {
        setTab(panel.form.kind)
        if (forNewLot) setFilter(target)
        setMessage(conversion || 'Enregistrement effectué.')
        reload()
      }} />}
      {panel.type === 'cash' && <Cash {...props} data={data} destination={target} names={names}
        onSaved={() => { setFilter(target); reload() }} />}
      {panel.type === 'csv' && <ImportPurchases {...props} destination={target} reload={afterImport} notify={setMessage} />}
      {panel.type === 'xtb' && <XtbImport {...props} destination={target} reload={afterImport} notify={setMessage} />}
    </Sheet>}
    {confirmation && <Confirmation {...confirmation} onCancel={() => ask(null)} onConfirm={() => {
      ask(null)
      action(confirmation.work)
    }} />}
  </>
}
