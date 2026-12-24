import { alertCondition, alertPrice, percentageAlert } from '../percentageAlert.js'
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
import NotificationSettings from '../components/NotificationSettings.jsx'
import { money, quantity } from '../format.js'

const empty = { purchase_date: '', fees: '0', symbol: '', quantity: '', amount: '', mode: 'quantity', exchange_rate: '', entry_price: '', currency: 'EUR', threshold: '', daily: false, recurring: false, direction: 'above' }

const accountOf = lot => lot.portfolio_name || 'Principal'

function LotPortfolio({ lot, busy, onAssign }) {
  const [name, setName] = useState(accountOf(lot))
  return <details>
    <summary style={{ overflowWrap: 'anywhere' }}>Portefeuille · {accountOf(lot)}</summary>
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
    <p className="muted">Les 50 derniers déclenchements de cette alerte, indépendamment de l’envoi des notifications.</p>
    {busy && <p role="status">Chargement…</p>}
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

export default function Portfolio({ intent }) {
  const [currency] = useDisplayCurrency()
  const formRef = useRef(null)

  const [data, setData] = useState(null)
  const [adaptive, setAdaptive] = useState(false)
  const [alerts, setAlerts] = useState(null)
  const [form, setForm] = useState(() => intent?.kind ? { ...empty, ...intent } : null)
  const target = form?.basis != null ? percentageAlert(form.basis, form.percent, form.direction) : null
  const alertHeading = useRef(null)
  useEffect(() => {
    if (intent === 'alerts' && data) alertHeading.current?.focus()
  }, [intent, data])
  useEffect(() => { if (form) formRef.current?.querySelector('input')?.focus() }, [form?.kind, form?.id, form?.basis, form?.basis ? form.symbol : null])
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const feedbackRef = useRef(null)
  useEffect(() => {
    if (error || message) feedbackRef.current?.scrollIntoView({ block: 'center' })
  }, [error, message])
  const [busy, setBusy] = useState(false)
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    let active = true
    setData(null); setAlerts(null); setError('')
    Promise.all([api.request('/portfolio?currency=' + currency), api.request('/alerts')])
      .then(([p, a]) => { if (active) { setData(p); setAlerts(a.items); setAdaptive(a.adaptive) } })
      .catch(e => active && setError(e.message))
    return () => { active = false }
  }, [currency, revision])

  async function action(work) {
    setBusy(true); setError(''); setMessage('')
    try { await work() } catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  const reload = () => setRevision(v => v + 1)
  const field = (key) => ({ value: form[key], onChange: e => setForm({ ...form, [key]: e.target.value }) })
  async function save(e) {
    e.preventDefault()
    await action(async () => {
      const body = { symbol: form.symbol.trim().toUpperCase(), currency: form.currency }
      if (form.kind === 'positions') Object.assign(body, {
        [form.mode === 'amount' ? 'amount' : 'quantity']: Number(form[form.mode === 'amount' ? 'amount' : 'quantity']),
        purchase_date: form.purchase_date || null, fees: Number(form.fees),
        entry_price: Number(form.entry_price), exchange_rate: form.exchange_rate === '' ? null : Number(form.exchange_rate),
      })
      else {
        const threshold = form.basis != null ? target : Number(form.threshold)
        if (!threshold) throw new Error('Choisis une variation qui donne un seuil valide.')
        Object.assign(body, { daily: form.daily, threshold, direction: form.direction, recurring: form.recurring ?? false })
      }
      const saved = await api.request('/' + form.kind + (form.id ? '/' + form.id : ''), { method: form.id ? 'PUT' : 'POST', body })
      if (saved.conversion) setMessage(saved.conversion)
      setForm(null); reload()
    })
  }
  const [filter, setFilter] = useState('')
  const names = [...new Set((data?.items || []).map(accountOf))].sort((a, b) => a.localeCompare(b, 'fr'))
  const selected = names.includes(filter) ? filter : ''
  const lots = (data?.items || []).filter(p => !selected || accountOf(p) === selected)
  function assign(id, name) {
    action(async () => {
      const result = await api.request('/positions/' + id + '/portfolio', { method: 'PUT', body: { name } })
      setData(prev => prev && ({ ...prev, items: prev.items.map(p => p.id === id ? { ...p, ...result } : p) }))
      setFilter(result.portfolio_name)
    })
  }
  function remove(kind, item) {
    if (!window.confirm(`Supprimer ${kind === 'positions' ? 'la position et son journal pour' : 'l’alerte et son historique'} ${item.symbol} ?`)) return
    action(async () => { await api.request('/' + kind + '/' + item.id, { method: 'DELETE' }); reload() })
  }
  return <>
    <div className="head-row"><h1>Portefeuille</h1><CurrencyToggle /></div>
    <p className="muted">Tes positions virtuelles, partagées entre tes appareils.</p>
    {error && <div className="banner error" role="alert" ref={feedbackRef}>{error}<button className="chip" onClick={() => { setError(''); reload() }}>Réessayer</button></div>}
    {message && <div className="banner" role="status" ref={error ? null : feedbackRef}>{message}</div>}
    {data ? <div className="card pad">
      <span className="muted">{data.complete ? 'Valeur des titres' : 'Total indisponible · sous-total connu'}</span>
      <div className="price">{money(data.complete ? data.total : data.subtotal, data.currency)}</div>
      {!data.complete && <p className="down">Certaines positions ne peuvent pas être valorisées. Le sous-total les exclut.</p>}
      {data.stale && <p className="muted">Estimation avec des cours ou taux en cache périmés.</p>}
      <p className="muted">Gains par lot en devise de cotation, frais déduits, hors dividendes et effet du change. Les cours peuvent être différés.</p>
      {!!data.cash.length && <>
        <p>Liquidités suivies · {money(data.cash_total, currency)}</p>
        <strong>Total avec liquidités · {money(data.net_value, currency)}</strong>
        {data.cash_total == null && <p className="down">Conversion des liquidités indisponible.</p>}
        {data.cash_stale && <p className="down">Taux de change des liquidités périmé.</p>}
      </>}
      <Allocation data={data} />
    </div> : !error && <div className="spinner">Chargement du portefeuille…</div>}
    <div className="chips">
      <button className="btn primary" disabled={busy} onClick={() => setForm({ ...empty, kind: 'positions' })}>Ajouter une position</button>
      <button className="btn" disabled={busy} onClick={reload}>Actualiser</button>
    </div>
    {data && <Cash data={data} busy={busy} action={action} reload={reload} />}
    <History key={currency} currency={currency} data={data} busy={busy} action={action} />
    <ImportPurchases busy={busy} action={action} reload={reload} notify={setMessage} />
    <XtbImport busy={busy} action={action} reload={reload} notify={setMessage} />
    {form && <form ref={formRef} className="card pad portfolio-form" onSubmit={save}>
      <h2>{form.id ? 'Modifier' : 'Ajouter'} {form.kind === 'positions' ? 'une position' : 'une alerte'}</h2>
      {form.basis != null ? <p><strong>{form.symbol}</strong> · Prix d’achat hors frais {alertPrice(form.basis, form.currency)}</p> : <>
      <label>Symbole<input className="input" required maxLength={15} placeholder="AAPL" {...field('symbol')} /></label>
      <label>{form.kind === 'positions' ? 'Devise du prix d’achat et du montant investi' : 'Devise de cotation'}<select className="input" {...field('currency')}>{['USD', 'EUR', 'CAD', 'GBP', 'GBX', 'CHF', 'JPY'].map(c => <option key={c}>{c}</option>)}</select></label>
      </>}
      {form.kind === 'positions' ? <>
        <label>Date d’achat (facultative)<input className="input" type="date" max={new Date().toISOString().slice(0, 10)} {...field('purchase_date')} /></label>
        <label>Frais totaux dans la devise de cotation du titre<input className="input" type="number" min="0" step="any" required {...field('fees')} /></label>
        <label>Saisir la position par<select className="input" {...field('mode')}><option value="quantity">Nombre d’actions</option><option value="amount">Montant investi</option></select></label>
        {form.mode === 'amount'
          ? <label>Montant investi hors frais ({form.currency})<input className="input" type="number" min="0.00000001" step="any" required {...field('amount')} /></label>
          : <label>Nombre d’actions<input className="input" type="number" min="0.00000001" step="any" required {...field('quantity')} /></label>}
        <label>Prix d’achat par action ({form.currency})<input className="input" type="number" min={form.mode === 'amount' ? '0.00000001' : '0'} step="any" required {...field('entry_price')} /></label>
        {form.mode === 'amount' && Number(form.entry_price) > 0 && Number(form.amount) > 0 && <p className="muted">Quantité calculée : {quantity(Number(form.amount) / Number(form.entry_price))} actions.</p>}
        <details><summary>Taux de change de mon achat (facultatif)</summary>
          <label>1 {form.currency} = combien d’unités de la devise de cotation ?<input className="input" type="number" min="0.00000001" step="any" placeholder="Automatique si vide" {...field('exchange_rate')} /></label>
        </details>
        <p className="muted">Le prix est enregistré dans la devise de cotation. Si elle diffère de ta saisie, conversion au dernier taux valide : pour un achat passé, saisis le taux réellement appliqué. Le nombre d’actions est conservé.</p>
      </> : <>
        {form.basis == null && <label>Type de seuil<select className="input" value={form.daily ? 'daily' : 'price'}
          onChange={e => setForm({ ...form, daily: e.target.value === 'daily', threshold: '' })}>
          <option value="price">Prix fixe</option><option value="daily">Variation journalière</option>
        </select></label>}
        {form.daily ? <>
          <label>Sens de variation<select className="input" {...field('direction')}><option value="above">Hausse</option><option value="below">Baisse</option></select></label>
          <label>Variation minimale en %<input className="input" type="number" step="any" min="0.00000001" max={form.direction === 'below' ? 99.99999999 : 1e12} required {...field('threshold')} /></label>
          <p className="muted">Saisis un nombre positif. Une baisse de 3 % déclenche l’alerte dès que la variation du jour fournie avec le cours atteint −3 % ou moins. Sans variation disponible, le contrôle est reporté.</p>
        </> : <>
        <label>Déclencher lorsque le cours est<select className="input" {...field('direction')}><option value="above">Supérieur ou égal au seuil</option><option value="below">Inférieur ou égal au seuil</option></select></label>
        {form.basis != null ? <>
          <label>{form.direction === 'above' ? 'Hausse' : 'Baisse'} en % du prix d’achat<input className="input" type="number" step="any" min="0" required {...field('percent')} /></label>
          <div className="chips">{[5, 10, 15, 20].map(n => <button key={n} type="button" className="chip" aria-pressed={Number(form.percent) === n} onClick={() => setForm({ ...form, percent: String(n) })}>{n} %</button>)}</div>
          <p aria-live="polite">{target ? <strong>Seuil fixe {alertPrice(target, form.currency)}</strong> : 'Saisis une variation positive donnant un prix valide. Une baisse doit rester sous 100 %.'}</p>
          <p className="muted">Seul le prix est enregistré. Il reste fixe même si tu modifies ou vends ce lot.</p>
        </> : <label>Seuil<input className="input" type="number" min="0.00000001" step="any" required {...field('threshold')} /></label>}
        </>}
        <label>Fréquence<select className="input" value={form.recurring ? 'repeat' : 'once'}
          onChange={e => setForm({ ...form, recurring: e.target.value === 'repeat' })}>
          <option value="once">Une seule fois</option><option value="repeat">À chaque franchissement</option>
        </select></label>
        <p className="muted">{form.recurring
          ? 'Après déclenchement, une nouvelle observation doit repasser strictement de l’autre côté du seuil pour réarmer l’alerte.'
          : 'Modifier une alerte la réarme.'} Un seuil déjà atteint se déclenche à la prochaine vérification.</p>
      </>}
      {form.kind === 'alerts' && !form.daily && <p className="muted">Seuil dans la devise de cotation : USD pour AAPL, EUR pour MC.PA.</p>}
      <div className="chips"><button className="btn primary" disabled={busy || (form.basis != null && !target)}>Enregistrer</button><button type="button" className="btn" disabled={busy} onClick={() => setForm(null)}>Annuler</button></div>
    </form>}
    {data?.items.length > 0 && <Calendar items={data.items} />}
    {data?.items.length > 0 && <DividendForecast items={data.items} today={data.today || new Date().toISOString().slice(0, 10)} />}
    <h2>Positions</h2>
    {data?.items.length > 0 && <div className="card pad">
      <label>Filtrer les positions<select className="input" value={selected} onChange={e => setFilter(e.target.value)}>
        <option value="">Tous les portefeuilles</option>
        {names.map(name => <option key={name}>{name}</option>)}
      </select></label>
      <datalist id="portfolio-names">{[...new Set(['Principal', ...names])].map(name => <option key={name} value={name} />)}</datalist>
      {selected && <p><strong>Valeur des titres · {lots.every(p => Number.isFinite(p.value))
        ? money(lots.reduce((sum, p) => sum + p.value, 0), data.currency) : 'Indisponible'}</strong>
        {lots.some(p => p.stale) && <span className="down"> · Données périmées</span>}</p>}
      <p className="muted">Ouvre « Portefeuille » sur un lot pour le déplacer. Le filtre concerne uniquement les positions. Les liquidités, les dividendes et le bilan restent consolidés.</p>
    </div>}
    {data?.items.length === 0 && <div className="card empty">Aucune position. Ajoute ton premier titre.</div>}
    {lots.map(p => <div className="card pad portfolio-item" key={p.id}>
      <div className="head-row"><strong>{p.symbol}</strong><strong>{money(p.value, data.currency)}</strong></div>
      <div className="muted">{quantity(p.quantity)} titres · entrée {money(p.entry_price, p.currency)}</div>
      <LotPortfolio key={accountOf(p)} lot={p} busy={busy} onAssign={assign} />
      <Ledger p={p} action={action} busy={busy} reload={reload} />
      <Exchange key={data.currency} p={p} currency={data.currency} />
      {!p.error && p.quantity > 0 && <QuoteInfo data={p} />}
      {p.fx_date && <small className={p.fx_stale ? 'down' : 'muted'}>Change du {p.fx_date}{p.fx_stale && ' · taux périmé'}</small>}
      {p.error && <p className="down">{p.error}</p>}{p.stale && <p className="muted">Cours ou taux périmé en cache.</p>}
      {!!p.movements?.length && <small className="muted">Pour modifier l’achat, retire d’abord les opérations du journal.</small>}
      <div className="chips">
        {p.quantity > 0 && p.entry_price > 0 && <button className="chip" disabled={busy} onClick={() => setForm({
          ...empty, kind: 'alerts', symbol: p.symbol, currency: p.currency, basis: p.entry_price, percent: '', direction: 'below'
        })}>Alerte en % sur {p.symbol}</button>}
        <button className="chip" disabled={busy || !!p.movements?.length} onClick={() => setForm({ ...empty, ...p, purchase_date: p.purchase_date || '', kind: 'positions' })}>Modifier</button><button className="chip" disabled={busy} onClick={() => remove('positions', p)}>Supprimer</button></div>
    </div>)}
    <h2 ref={alertHeading} tabIndex={-1}>Alertes de prix</h2>
    <p className="muted">Vérification automatique selon la planification configurée sur le serveur. Contrôle sur cours horodaté de 30 min maximum ou séance journalière du jour UTC. Aucune garantie de détection des variations entre deux contrôles.</p>
    <div className="chips">
      <button className="btn" disabled={busy} onClick={() => setForm({ ...empty, kind: 'alerts' })}>Créer une alerte</button>
      <button className="btn" disabled={busy} onClick={() => action(async () => {
        const r = await api.request('/alerts/check', { method: 'POST' });
        setMessage(r.busy ? 'Vérification déjà en cours.' : `${r.triggered} alerte(s) déclenchée(s), ${r.rearmed ?? 0} réarmée(s), ${r.sent} notification(s) envoyée(s). ${r.warnings.join(' ')}`); reload()
      })}>Vérifier maintenant</button>
    </div>
    <p className="muted">Sur iPhone, installer l’application sur l’écran d’accueil pour activer les notifications.</p>
    {adaptive && <p className="muted">Mode économique actif. Selon la distance au seuil, les contrôles automatiques peuvent être espacés de 15 minutes à 4 heures. La vérification manuelle reste disponible.</p>}
    <NotificationSettings />
    {alerts?.length === 0 && <div className="card empty">Aucune alerte.</div>}
    {alerts?.map(a => <div className="card pad portfolio-item" key={a.id}>
      <strong>{a.symbol} {alertCondition(a)}</strong>
      {a.daily && a.daily_change != null && <p>Variation observée {alertPrice(a.daily_change, '%')}</p>}
      {a.recurring && <p className="muted">{a.triggered_at ? 'Récurrente · En attente du retour de l’autre côté du seuil' : 'Récurrente · Armée'}</p>}
      <p className={a.triggered_at ? 'up' : 'muted'}>{a.triggered_at ? `Déclenchée le ${new Date(a.triggered_at * 1000).toLocaleString('fr-FR')} · ${money(a.price, a.currency)}` : 'En attente du seuil'}</p>
      <TriggerHistory key={revision} id={a.id} />
      <div className="chips"><button className="chip" disabled={busy} onClick={() => setForm({ ...empty, ...a, kind: 'alerts' })}>Modifier / réarmer</button><button className="chip" disabled={busy} onClick={() => remove('alerts', a)}>Supprimer</button></div>
    </div>)}
  </>
}
