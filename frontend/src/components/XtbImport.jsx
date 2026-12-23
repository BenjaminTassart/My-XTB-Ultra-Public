import React, { useState } from 'react'
import { api } from '../api.js'
import { preview } from '../xtb.js'
import { money, quantity } from '../format.js'

export default function XtbImport({ busy, action, reload, notify }) {
  const [account, setAccount] = useState('EUR')
  const [result, setResult] = useState(null)
  const [selected, setSelected] = useState([])
  const [reading, setReading] = useState(false)
  const [error, setError] = useState('')
  async function load(file) {
    if (!file) return
    setResult(null); setSelected([]); setError(''); setReading(true)
    try {
      if (!/\.xlsx$/i.test(file.name) || file.size > 3000000)
        throw Error('Choisis un fichier .xlsx de 3 Mo maximum.')
      const { default: read } = await import('read-excel-file/browser')
      const sheets = await read(file, { worker: false }).catch(() => { throw Error('Classeur illisible ou protégé.') })
      setResult(preview(sheets, account))
    } catch (e) { setError(e.message) } finally { setReading(false) }
  }
  function save() {
    const rows = result.lots.filter(l => selected.includes(l.reference))
    if (!window.confirm('Importer ' + rows.length + ' lot(s) et leurs éventuelles ventes ? Vérifie les commissions et les doublons.')) return
    action(async () => {
      const r = await api.request('/positions/import-xtb', { method: 'POST', body: { rows } })
      setResult(null); setSelected([])
      notify(r.created + ' achat(s) · ' + r.sold + ' vente(s) · ' + r.skipped + ' lot(s) déjà présents.')
      reload()
    })
  }
  return <details className="card pad" style={{ overflowWrap: 'anywhere' }}>
    <summary>Importer un relevé XTB (.xlsx)</summary>
    <p>Choisis la devise du compte puis l’historique Excel xStation. Le fichier reste sur cet appareil. Seuls les lots cochés et leurs références seront transmis après confirmation.</p>
    <label>Devise du compte XTB<select className="input" value={account} disabled={reading || busy}
      onChange={e => { setAccount(e.target.value); setResult(null); setSelected([]) }}>
      <option>EUR</option><option>USD</option>
    </select></label>
    <input type="file" aria-label="Historique Excel XTB" accept=".xlsx" disabled={reading || busy}
      style={{ maxWidth: '100%' }} onChange={e => { load(e.target.files[0]); e.target.value = '' }} />
    {reading && <p role="status">Lecture du classeur…</p>}
    {error && <p role="alert">{error}</p>}
    {result && <>
      <p>{result.lots.length} lot(s) proposé(s) · {result.cash.length} écriture(s) de trésorerie en lecture seule.</p>
      <p className="muted">Coche uniquement les actions et ETF au comptant. Exclure les CFD, ventes partielles et achats déjà saisis. La commission totale est imputée à l’achat. Vérifie la devise des frais et les dates avant validation.</p>
      {!!result.ignored.length && <details><summary>Éléments exclus ({result.ignored.length})</summary>
        {result.ignored.map((message, i) => <p key={i}>{message}</p>)}</details>}
      {!!result.cash.length && <details><summary>Trésorerie · non importée</summary>
        {result.cash.map((e, i) => <p key={i}>{e.day} · {e.kind} {e.symbol} · {money(e.amount, account)}</p>)}</details>}
      {result.lots.map(l => {
        const unit = l.symbol.includes('.') ? 'EUR' : 'USD'
        const checked = selected.includes(l.reference)
        return <p key={l.reference}><label>
          <input type="checkbox" checked={checked} disabled={busy || (!checked && selected.length >= 50)}
            onChange={() => setSelected(checked ? selected.filter(id => id !== l.reference) : [...selected, l.reference])} />
          {' '}{l.symbol} · {quantity(l.quantity)} titre(s) · réf. {l.reference}<br />
          Achat le {l.purchase_date} à {quantity(l.entry_price)} {unit} · frais {quantity(l.fees)} {unit}
          {l.close_date && <><br />Vente le {l.close_date} à {quantity(l.close_price)} {unit}</>}
        </label></p>
      })}
      {!!result.lots.length && <button className="btn primary" disabled={!selected.length || busy} onClick={save}>Importer la sélection ({selected.length}/50)</button>}
    </>}
  </details>
}
