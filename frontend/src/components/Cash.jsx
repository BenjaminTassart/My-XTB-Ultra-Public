import { InfoTip } from './UI.jsx'
import React, { useState } from 'react'
import { api } from '../api.js'
import { money } from '../format.js'

const labels = { OPEN: 'Solde initial', DEPOSIT: 'Dépôt', WITHDRAW: 'Retrait' }

export default function Cash({ data, action, ask, busy, reload }) {
  const [unit, setUnit] = useState(data.currency)
  const opening = data.cash.find(e => e.currency === unit && e.kind === 'OPEN')
  const rows = Object.entries(data.balances)
  function submit(event) {
    event.preventDefault()
    const body = Object.fromEntries(new FormData(event.currentTarget))
    action(async () => {
      await api.request('/cash', { method: 'POST', body })
      reload()
    })
  }
  function remove(e) {
    ask({
      title: 'Supprimer ce mouvement ?',
      detail: <>
        <p>{labels[e.kind]} · {money(Number(e.amount), e.currency)} · {e.day}</p>
        <p>{e.kind === 'OPEN'
          ? 'Supprimer le solde initial arrête le suivi des liquidités en ' + e.currency + '.'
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
    <div className="head-row"><strong>Calcul du solde</strong><InfoTip title="Comment suivre le solde ?"><p>Indique le solde au début du jour choisi, avant toute opération. Seules les devises initialisées sont suivies. Les achats datés sont déduits, les ventes et dividendes ajoutés, frais compris, dès ce jour. Les achats sans date sont exclus du calcul des espèces.</p></InfoTip></div>
    <form className="portfolio-form" onSubmit={submit}>
      <label>Devise du solde<select className="input" name="currency" value={unit} onChange={e => setUnit(e.target.value)}>
        {['EUR', 'USD', 'GBP', 'CAD', 'CHF', 'JPY'].map(code => <option key={code}>{code}</option>)}
      </select></label>
      <label>Opération<select key={unit} className="input" name="kind">
        {(opening ? ['DEPOSIT', 'WITHDRAW'] : ['OPEN']).map(k => <option key={k} value={k}>{labels[k]}</option>)}
      </select></label>
      <label>Date UTC<input className="input" type="date" name="day" required min={opening?.day} max={data.today} defaultValue={data.today} /></label>
      <label>Montant ({unit})<input className="input" type="number" name="amount" required min={opening ? '0.0001' : '0'} step="0.0001" /></label>
      <button className="btn primary" disabled={busy}>Enregistrer et recalculer le solde</button>
    </form>
    {data.cash.map(e => <p key={e.id}>{e.day} · {labels[e.kind]} · {money(Number(e.amount), e.currency)}{' '}
      <button className="chip" disabled={busy} onClick={() => remove(e)}>Supprimer</button></p>)}
  </div>
}
