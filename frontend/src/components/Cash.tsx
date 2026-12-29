import type { Work, Confirm } from '../contracts.ts'
import type { Holdings, CashEntry } from '../marketTypes.ts'
import { InfoTip } from './UI.tsx'
import React, { useState } from 'react'
import { api } from '../api.ts'
import { money } from '../format.ts'
import { accountOf, portfolioView } from '../dashboard.ts'
import { assignCash, remainingText } from '../cash.ts'

const labels: Record<string, string> = { OPEN: 'Solde initial', DEPOSIT: 'Dépôt', WITHDRAW: 'Retrait' }

const shortDay = (day: string) => day.split('-').reverse().join('/')
const cashText = (value: string, currency: string) => new Intl.NumberFormat('fr-FR', {
  style: 'currency', currency, minimumFractionDigits: 2, maximumFractionDigits: 4,
}).format(Number(value))

function SharedBalance({ data, opening, names, destination, busy, ask, reload }: {
  data: Holdings, opening: CashEntry,
  names: string[], destination: string,
  busy: boolean, ask: Confirm,
  reload: () => void
}) {
  const unit = opening.currency
  const required = new Set(data.items.filter(p => (p.currency === 'GBX' ? 'GBP' : p.currency) === unit).map(accountOf))
  const options = [...new Set([...required, ...names, destination].filter(Boolean))]
  const flows = data.cash.filter(e => !e.portfolio_name && e.currency === unit && e.kind !== 'OPEN')
  const [amounts, setAmounts] = useState(() => new Map(
    options.length === 1 ? [[options[0], opening.amount.replace('.', ',')]] : []))
  const split = assignCash(opening, options, required, amounts)
  const ready = split?.remaining === 0n && split.shares.length > 0
  function confirm(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!ready) return
    const choices = Object.fromEntries(new FormData(event.currentTarget))
    if (flows.some(flow => !split.shares.some(p => p.name === choices[flow.id]))) return
    ask({
      title: 'Confirmer la répartition en ' + unit + ' ?',
      label: 'Répartir',
      detail: <>
        <p>Solde commun au {shortDay(opening.day)} · {cashText(opening.amount, unit)}</p>
        {split.shares.map(p => <p key={p.name}><strong>{p.name}</strong> · {cashText(p.amount, unit)}</p>)}
        {flows.map(e => <p key={e.id}>{labels[e.kind]} du {shortDay(e.day)} · {cashText(e.amount, unit)} → {String(choices[e.id])}</p>)}
        <p>Le total restera identique. Les relevés précédents resteront dans la vue globale. Le calcul du rendement pourra reprendre après deux nouveaux relevés vérifiés.</p>
      </>,
      work: async () => {
        await api.request('/cash/' + opening.id + '/allocate', {
          method: 'POST', body: { shares: split.shares, flows: choices },
        })
        reload()
      },
    })
  }
  return <form className="portfolio-form" onSubmit={confirm}>
    <h3>Répartir le solde commun</h3>
    <p>Solde initial du {shortDay(opening.day)} · <strong>{cashText(opening.amount, unit)}</strong></p>
    <p className="muted">Répartis le montant de départ avant les achats. Inscris 0 si un portefeuille détenait seulement des titres. Les opérations du journal seront ensuite appliquées automatiquement.</p>
    {options.map(name => <label key={name}>{name} ({unit}){!required.has(name) && options.length > 1 && ' · facultatif'}
      <input className="input" type="text" inputMode="decimal" value={amounts.get(name) || ''}
        placeholder="0,00" required={required.has(name)} disabled={busy}
        onChange={event => setAmounts(new Map(amounts).set(name, event.target.value))} />
    </label>)}
    <p role="status" className={ready ? 'up' : 'muted'}>{ready ? 'Montant entièrement réparti' :
      split ? 'Reste à répartir · ' + remainingText(split.remaining) + ' ' + unit :
        'Renseigne chaque part obligatoire avec 4 décimales maximum.'}</p>
    {flows.map(e => <label key={e.id}>{labels[e.kind]} du {shortDay(e.day)} · {cashText(e.amount, unit)}
      <select className="input" name={e.id} defaultValue="" required disabled={busy || !ready}>
        <option value="" disabled>Choisir la destination…</option>
        {split?.shares.map(({ name }) => <option key={name}>{name}</option>)}
      </select>
    </label>)}
    <button className="btn primary" disabled={!ready || busy}>Vérifier la répartition</button>
  </form>
}

export default function Cash({ data, destination, names, action, ask, busy, reload, onSaved }: {
  data: Holdings, destination: string,
  names: string[], action: (work: Work) => void,
  ask: Confirm, busy: boolean,
  reload: () => void, onSaved: () => void
}) {
  const legacy = data.cash.filter(e => !e.portfolio_name && e.kind === 'OPEN')
  const [unit, setUnit] = useState(legacy[0]?.currency || data.currency)
  const common = legacy.find(e => e.currency === unit)
  const account = destination ? portfolioView(data, destination) : null
  const opening = account?.cash.find(e => e.currency === unit && e.kind === 'OPEN')
  const rows = Object.entries(account?.balances || {})
  function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!destination || common) return
    const body = { ...Object.fromEntries(new FormData(event.currentTarget)), portfolio_name: destination }
    action(async () => {
      await api.request('/cash', { method: 'POST', body })
      onSaved()
    })
  }
  function remove(e: CashEntry) {
    ask({
      title: 'Supprimer ce mouvement ?',
      detail: <>
        <p>{destination} · {labels[e.kind]} · {cashText(e.amount, e.currency)} · {shortDay(e.day)}</p>
        <p>{e.kind === 'OPEN'
          ? 'Supprimer le solde initial arrête le suivi des liquidités en ' + e.currency + ' pour ce portefeuille.'
          : 'Le solde en ' + e.currency + ' sera recalculé après la suppression.'}</p>
      </>,
      danger: true,
      work: async () => {
        await api.request('/cash/' + e.id, { method: 'DELETE' })
        reload()
      },
    })
  }
  return <div className="stack">
    {rows.map(([code, value]) => <p key={code} className={value < 0 ? 'down' : ''}>
      {code} · <strong>{money(value, code)}</strong>{value < 0 && ' · Vérifie les opérations et les dépôts.'}
    </p>)}
    <div className="head-row"><strong>Calcul du solde</strong><InfoTip title="Comment suivre le solde ?"><p>Indique le solde au début du jour choisi, avant toute opération. Seules les devises initialisées dans ce portefeuille sont suivies. Les achats datés sont déduits, les ventes et dividendes ajoutés, frais compris, dès ce jour. Les achats sans date sont exclus du calcul des espèces.</p></InfoTip></div>
    <label>Devise du solde<select className="input" value={unit} disabled={busy} onChange={e => setUnit(e.target.value)}>
      {['EUR', 'USD', 'GBP', 'CAD', 'CHF', 'JPY'].map(code => <option key={code} value={code}>{code}{legacy.some(e => e.currency === code) && ' · commun'}</option>)}
    </select></label>
    {common ? <SharedBalance key={common.id} {...{ data, names, destination, busy, ask, reload }} opening={common} /> :
      <form className="portfolio-form" key={JSON.stringify([destination, unit])} onSubmit={submit}>
        <input type="hidden" name="currency" value={unit} />
        <label>Opération<select className="input" name="kind">
          {(opening ? ['DEPOSIT', 'WITHDRAW'] : ['OPEN']).map(k => <option key={k} value={k}>{labels[k]}</option>)}
        </select></label>
        {!opening && <p className="muted">Utilise le solde avant les opérations du jour choisi. Saisis 0 si tu n’avais aucune liquidité dans cette devise.</p>}
        <label>Date UTC<input className="input" type="date" name="day" required min={opening?.day} max={data.today} defaultValue={data.today} /></label>
        <label>Montant ({unit})<input className="input" type="number" name="amount" required min={opening ? '0.0001' : '0'} step="0.0001" /></label>
        <button className="btn primary" disabled={busy || !destination}>Enregistrer et recalculer le solde</button>
      </form>}
    {account?.cash.map(e => <p key={e.id}>{shortDay(e.day)} · {labels[e.kind]} · {cashText(e.amount, e.currency)}{' '}
      <button className="chip" disabled={busy} onClick={() => remove(e)}>Supprimer</button></p>)}
  </div>
}
