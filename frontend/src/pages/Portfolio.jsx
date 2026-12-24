import { alertCondition, alertPrice } from '../percentageAlert.js'
import DividendForecast from '../components/DividendForecast.jsx'
import XtbImport from '../components/XtbImport.jsx'
import { Exchange } from '../components/Performance.jsx'
import Cash from '../components/Cash.jsx'
import { Allocation, Calendar } from '../components/Overview.jsx'
import { Ledger, History, ImportPurchases } from '../components/Ledger.jsx'
import QuoteInfo from '../components/QuoteInfo.jsx'
import React, { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { useDisplayCurrency } from '../currency.js'
import CurrencyToggle from '../components/CurrencyToggle.jsx'
import Icon from '../components/Icon.jsx'
import { Logo } from '../components/StockSheet.jsx'
import { Confirmation, Section, SegmentedControl, Sheet, InfoTip, Empty, Skeleton, ListRow } from '../components/UI.jsx'
import { money, quantity, signedPct, trend } from '../format.js'

import TradeForm, { empty } from '../components/TradeForm.jsx'

import { accountOf, portfolioHoldings } from '../dashboard.js'

function Destination({ names, value, onChange, disabled }) {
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

function AccountFilter({ names, filter, onSelect, dividends = false }) {
  return <div className="account-filter">
    <select aria-label={dividends ? 'Filtrer les dividendes' : 'Filtrer les positions'}
      value={filter} onChange={e => onSelect(e.target.value)}>
      <option value="">Tous les portefeuilles</option>
      {names.map(name => <option key={name}>{name}</option>)}
    </select>
    <InfoTip title={dividends ? 'Dividendes par portefeuille' : 'Valeurs et gains par lot'}>
      <p>Le filtre sélectionne les positions, leur répartition et leurs dividendes. Le total en haut, les alertes, les liquidités et l’historique restent communs.</p>
      {!dividends && <p>Chaque ligne représente un achat. Le gain latent est exprimé dans la devise du titre, frais d’achat déduits, hors dividendes et effet du change. Ouvre un lot pour le déplacer ou consulter son journal.</p>}
    </InfoTip>
  </div>
}

function LotPortfolio({ lot, busy, onAssign }) {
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

function TriggerHistory({ id }) {
  const [rows, setRows] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function load() {
    setBusy(true)
    setError('')
    try {
      const data = await api.request('/alerts/' + encodeURIComponent(id) + '/history')
      setRows(data.items)
    } catch (e) { setError(e.message) } finally { setBusy(false) }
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

const tabs = [['positions', 'Positions'], ['alerts', 'Alertes'], ['activity', 'Activité']]
const additions = [
  ['positions', 'Ajouter une position', 'briefcase'],
  ['alerts', 'Créer une alerte', 'bell'],
  ['csv', 'Importer des achats CSV', 'file'],
  ['xtb', 'Importer un relevé XTB (.xlsx)', 'file'],
]

function Summary({ data, reload, busy }) {
  const withCash = data.cash.length > 0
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
    {!data.complete && <p className="warning">Les positions sans cours ou sans taux de change sont exclues.</p>}
    {withCash && data.cash_total == null && <p className="warning">Conversion des liquidités indisponible.</p>}
    {data.stale && <p className="warning">Estimation avec des cours ou taux périmés.</p>}
    {data.cash_stale && <p className="warning">Taux de change des liquidités périmé.</p>}
  </section>
}

function Positions({ data, names, filter, onSelect, onOpen, onAdd }) {
  const [catalog, setCatalog] = useState({})
  useEffect(() => {
    let active = true
    api.request('/catalog').then(d => {
      if (active) setCatalog(Object.fromEntries(d.items.map(i => [i.symbol, i])))
    }).catch(() => { /* Le symbole suffit en l’absence du catalogue local. */ })
    return () => { active = false }
  }, [])
  if (!data.items.length) return <Empty action="Ajouter une position" onClick={onAdd}>Aucune position enregistrée.</Empty>
  const holdings = portfolioHoldings(data, filter)
  const lots = holdings.items
  return <>
    <AccountFilter names={names} filter={filter} onSelect={onSelect} />
    {filter && <div><strong>Valeur des titres · {holdings.complete
      ? money(holdings.total, data.currency) : 'Indisponible'}</strong>
      {holdings.stale && <small className="warning"> · Données périmées</small>}</div>}
    <div className="list card positions">
      {lots.map(p => <ListRow key={p.id} onClick={() => onOpen(p)}
        icon={<Logo src={p.logo} label={p.symbol} />} title={p.name || catalog[p.symbol]?.name || p.symbol}
        subtitle={p.symbol + ' · ' + (p.quantity ? quantity(p.quantity) + ' titre' + (p.quantity > 1 ? 's' : '') : 'Clôturée')}
        end={<><span className="big">{money(p.value, data.currency)}</span>
          {p.quantity > 0 ? <small className={trend(p.unrealized)}>{p.unrealized > 0 && '+'}{money(p.unrealized, p.currency)}
            {p.gain_pct != null && ' · ' + signedPct(p.gain_pct)}</small> : <small className="muted">Clôturée</small>}</>}>
        {p.error ? <small className="warning">Valeur indisponible</small> : p.quantity > 0 && <QuoteInfo compact data={p} />}
        {p.fx_stale && <small className="warning">Taux périmé</small>}
      </ListRow>)}
    </div>
    {holdings.complete && holdings.total > 0 && <Section><Allocation key={filter} data={holdings} /></Section>}
  </>
}

function Alerts({ alerts, adaptive, busy, onCheck, onAdd, onEdit, onRemove }) {
  return <>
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
        <strong>{a.symbol} {alertCondition(a)}</strong>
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

function LotDetails({ p, data, names, busy, action, ask, reload, assign, edit, remove }) {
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

export default function Portfolio({ intent }) {
  const [currency] = useDisplayCurrency()
  const [tab, setTab] = useState(() => intent?.kind || (typeof intent === 'string' ? intent :
    new URLSearchParams(location.search).get('view') === 'alerts' ? 'alerts' : 'positions'))
  const [panel, setPanel] = useState(() => intent?.kind ? { type: 'edit', form: { ...empty, ...intent } } : null)
  const [confirmation, ask] = useState(null)
  const [data, setData] = useState(null)
  const [alerts, setAlerts] = useState(null)
  const [filter, setFilter] = useState('')
  const [revision, setRevision] = useState(0)
  const [busy, setBusy] = useState(false)
  const [loadError, setLoadError] = useState('')
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const feedbackRef = useRef(null)
  useEffect(() => {
    if (error || message) feedbackRef.current?.scrollIntoView({ block: 'center' })
  }, [error, message])
  useEffect(() => {
    let active = true
    setData(null); setAlerts(null); setLoadError('')
    const failed = e => { if (active) setLoadError(e.message) }
    api.request('/portfolio?currency=' + currency).then(p => { if (active) setData(p) }).catch(failed)
    api.request('/alerts').then(a => { if (active) setAlerts(a) }).catch(failed)
    return () => { active = false }
  }, [currency, revision])
  const names = [...new Set((data?.items || []).map(accountOf))].sort((a, b) => a.localeCompare(b, 'fr'))
  const selected = names.includes(filter) ? filter : ''
  const forNewLot = panel?.type === 'edit' && panel.form.kind === 'positions' && panel.form.id == null
  const importing = panel?.type === 'csv' || panel?.type === 'xtb'
  const destination = panel?.destination ?? (selected || 'Principal')
  const target = destination.trim().replace(/\s+/gu, ' ')
  const dividendLots = data && tab === 'activity' ? portfolioHoldings(data, selected).items : []
  const open = next => { setError(''); setMessage(''); setPanel(next) }
  const close = () => { setPanel(null); setError('') }
  const reload = () => { close(); setRevision(v => v + 1) }
  const edit = (kind, item) => open({ type: 'edit', form: { ...empty, ...item, kind } })
  async function action(work) {
    setBusy(true); setError(''); setMessage('')
    try { await work() } catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  function assign(id, name) {
    action(async () => {
      const result = await api.request('/positions/' + id + '/portfolio', { method: 'PUT', body: { name } })
      setData(prev => ({ ...prev, items: prev.items.map(p => p.id === id ? { ...p, ...result } : p) }))
      setFilter(result.portfolio_name)
      close()
    })
  }
  function remove(kind, item) {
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
    : panel?.type === 'lot' ? panel.lot.symbol
      : ({ add: 'Ajouter', cash: 'Liquidités' })[panel?.type] || additions.find(([kind]) => kind === panel?.type)?.[1]
  const feedback = error && <div className="banner" role="alert" ref={feedbackRef}>{error}</div>
  const props = { busy, action, ask, reload }
  const afterImport = count => {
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
    {selected && <small className="muted">Bilan de tous les portefeuilles</small>}
    {data ? <Summary data={data} busy={busy} reload={reload} /> : !loadError && <Skeleton label="Chargement du portefeuille…" />}
    <div className="portfolio-nav">
      <SegmentedControl options={tabs} label="Rubriques du portefeuille" value={tab} onChange={setTab} className="tabs" />
    </div>
    <div className="stack">
      {tab === 'positions' && data && <Positions data={data} names={names} filter={selected} onSelect={setFilter}
        onOpen={lot => open({ type: 'lot', lot })} onAdd={() => edit('positions')} />}
      {tab === 'alerts' && (alerts ? <Alerts alerts={alerts.items} adaptive={alerts.adaptive} busy={busy} onCheck={check}
        onAdd={() => edit('alerts')} onEdit={a => edit('alerts', a)} onRemove={a => remove('alerts', a)} /> : !loadError && <Skeleton />)}
      {tab === 'activity' && data && <>
        <History key={currency} currency={currency} data={data} busy={busy} action={action}
          initiallyOpen={intent === 'activity'} onAdd={() => edit('positions')} />
        <div className="card list"><ListRow title="Liquidités" subtitle={data.cash.length ? money(data.cash_total, currency) : 'Renseigner un solde'}
          end={<Icon name="arrow" />} onClick={() => open({ type: 'cash' })} /></div>
        {!!data.items.length && <>
          <h2>Dividendes</h2>
          <AccountFilter names={names} filter={selected} onSelect={setFilter} dividends />
          <Calendar items={dividendLots} />
          <DividendForecast key={selected} items={dividendLots} today={data.today || new Date().toISOString().slice(0, 10)} />
        </>}
      </>}
    </div>
    {panel && <Sheet title={panelTitle} onClose={close} busy={busy} key={panel.type}>
      {feedback}
      {(forNewLot || importing) && <Destination names={names} value={destination} disabled={busy}
        onChange={value => setPanel(prev => ({ ...prev, destination: value }))} />}
      {panel.type === 'add' && additions.map(([kind, label, icon]) =>
        <ListRow title={label} key={kind} icon={<Icon name={icon} />} end={<Icon name="arrow" />}
          onClick={() => ['csv', 'xtb'].includes(kind) ? open({ type: kind }) : edit(kind)} />)}
      {panel.type === 'lot' && <LotDetails {...props} p={panel.lot} data={data} names={names} assign={assign} edit={edit} remove={remove} />}
      {panel.type === 'edit' && <TradeForm initial={panel.form} destination={forNewLot ? target : null} busy={busy} action={action} onCancel={close} onSaved={conversion => {
        setTab(panel.form.kind)
        if (forNewLot) setFilter(target)
        setMessage(conversion || 'Enregistrement effectué.')
        reload()
      }} />}
      {panel.type === 'cash' && <Cash {...props} data={data} />}
      {panel.type === 'csv' && <ImportPurchases {...props} destination={target} reload={afterImport} notify={setMessage} />}
      {panel.type === 'xtb' && <XtbImport {...props} destination={target} reload={afterImport} notify={setMessage} />}
    </Sheet>}
    {confirmation && <Confirmation {...confirmation} onCancel={() => ask(null)} onConfirm={() => {
      ask(null)
      action(confirmation.work)
    }} />}
  </>
}
