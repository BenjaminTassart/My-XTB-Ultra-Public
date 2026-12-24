import { InfoTip, Skeleton } from './UI.jsx'
import { Performance } from './Performance.jsx'
import { Balance } from './Overview.jsx'
import React, { useEffect, useState } from 'react'
import { api } from '../api.js'
import { money, quantity, signedPct, trend } from '../format.js'

export function Ledger({ p, action, ask, reload, busy }) {
  const [kind, setKind] = useState('')
  const path = '/positions/' + p.id + '/movements'
  function submit(e) {
    e.preventDefault()
    const fields = new FormData(e.currentTarget)
    const body = { kind, day: fields.get('day'), price: Number(fields.get('price')), fees: Number(fields.get('fees')) }
    if (kind === 'SELL') body.quantity = Number(fields.get('quantity'))
    action(async () => {
      await api.request(path, { method: 'POST', body })
      setKind('')
      reload()
    })
  }
  return <>
    <p className="muted">Achat {p.purchase_date || 'non daté'} · {quantity(p.initial_quantity)} titres · frais {money(p.fees, p.currency)}</p>
    {p.quantity > 0 && <p>Gain latent <strong className={trend(p.unrealized)}>{money(p.unrealized, p.currency)} {p.gain_pct != null && '(' + signedPct(p.gain_pct) + ')'}</strong></p>}
    {p.quantity === 0 && <p>Position clôturée</p>}
    <p>Gain réalisé <strong className={trend(p.realized)}>{money(p.realized, p.currency)}</strong> · Dividendes nets {money(p.dividends, p.currency)}</p>
    {p.movements?.length > 0 && <details>
      <summary>Opérations ({p.movements.length})</summary>
      {p.movements.map(m => <p key={m.id}>{m.day} · {m.kind === 'SELL' ? 'Vente de ' + quantity(m.quantity) + ' à ' : 'Dividende de '}
        {money(m.price, p.currency)} · {m.kind === 'DIVIDEND' ? 'frais et retenues' : 'frais'} {money(m.fees, p.currency)}{' '}
        <button className="chip" disabled={busy} onClick={() => ask({
          title: 'Retirer cette opération de ' + p.symbol + ' ?',
          detail: <>
            <p>{m.kind === 'SELL' ? 'Vente de ' + quantity(m.quantity) + ' à ' : 'Dividende de '}
              {money(m.price, p.currency)} · {m.day}</p>
            <p>La position sera recalculée sans cette opération.</p>
          </>,
          label: 'Retirer', danger: true,
          work: async () => {
            await api.request(path + '/' + m.id, { method: 'DELETE' })
            reload()
          },
        })}>Retirer</button>
      </p>)}
    </details>}
    {!kind && <div className="chips">
      {p.quantity > 0 && <button className="chip" disabled={busy} onClick={() => setKind('SELL')}>Enregistrer une vente</button>}
      <button className="chip" disabled={busy} onClick={() => setKind('DIVIDEND')}>Ajouter un dividende</button>
    </div>}
    {kind && <form className="portfolio-form" onSubmit={submit}>
      <label>Date<input className="input" type="date" name="day" required min={p.purchase_date || undefined} max={new Date().toISOString().slice(0, 10)} /></label>
      {kind === 'SELL' && <label>Quantité vendue<input className="input" type="number" step="any" min="0.00000001" max={p.quantity} required name="quantity" /></label>}
      <label>{kind === 'SELL' ? 'Prix de vente par titre' : 'Dividende total du lot avant frais'} ({p.currency})<input className="input" name="price" type="number" min="0.00000001" step="any" required /></label>
      <label>Frais ({p.currency})<input className="input" name="fees" type="number" min="0" step="any" defaultValue="0" required /></label>
      <div className="chips"><button className="btn primary" disabled={busy}>Enregistrer</button><button type="button" className="btn" disabled={busy} onClick={() => setKind('')}>Annuler</button></div>
    </form>}
  </>
}

export function History({ currency, data, busy, action, initiallyOpen, onAdd }) {
  const [items, setItems] = useState(null)
  const [version, update] = useState(0)
  const [error, setError] = useState('')
  const [expanded, setExpanded] = useState(initiallyOpen)
  const hasAssets = data.items.length > 0 || data.cash.length > 0
  const path = '/valuations?currency=' + currency
  useEffect(() => {
    let active = true
    setError('')
    setItems(null)
    if (!data) return
    api.request(path).then(d => { if (active) setItems(d.items) }).catch(e => { if (active) setError(e.message) })
    return () => { active = false }
  }, [path, version, data])
  return <details className="card pad" open={expanded} onToggle={e => setExpanded(e.currentTarget.open)}>
    <summary>Historique de valorisation · {currency}</summary>
    <div className="head-row"><span className="muted">Un relevé par jour et par devise</span><InfoTip title="Enregistrement des relevés"><p>Les relevés antérieurs au suivi des liquidités indiquent les titres seuls. Un enregistrement par jour UTC et par devise. Un nouvel enregistrement remplace celui du jour.</p></InfoTip></div>
    {hasAssets ? <button className="btn" disabled={busy || !data.complete || data.stale || data.cash_stale || data.net_value == null} onClick={() => action(async () => {
      await api.request(path, { method: 'POST' })
      update(v => v + 1)
    })}>Enregistrer la valeur du jour</button> : <button className="btn" onClick={onAdd}>Ajouter une position</button>}
    {error && <p role="alert">{error} <button className="chip" onClick={() => update(v => v + 1)}>Réessayer</button></p>}
    {!items && !error && <Skeleton label="Chargement des relevés…" />}
    {items?.length === 0 && <p className="muted">Aucun relevé en {currency}. {!hasAssets && 'Ajoute une position ou un solde pour suivre la valeur du portefeuille.'}</p>}
    {expanded && !!items?.length && data.currency === currency && <Performance items={items} data={data} />}
    {!!items?.length && <Balance currency={currency} items={items} />}
    {items?.map(i => <p key={i.day}>{i.day} {i.verified === false && '· journal modifié'}{i.verified === null && '· ancien relevé non vérifiable'} · {money(i.value, i.currency)} de titres {i.cash != null && <>· {money(i.cash, i.currency)} de liquidités · total {money(i.net_value, i.currency)}</>}</p>)}
  </details>
}

const header = 'date;symbol;quantity;price;currency;fees'
export function ImportPurchases({ busy, action, ask, reload, notify }) {
  function load(file) {
    if (!file) return
    action(async () => {
      if (file.size > 50000) throw new Error('Fichier trop volumineux.')
      const lines = (await file.text()).trim().split(/\r?\n/)
      if (lines.shift() !== header || !lines.length || lines.length > 50) throw new Error('En-tête incorrect ou nombre de lignes invalide.')
      const rows = lines.map((line, i) => {
        const fields = line.split(';').map(v => v.trim())
        if (fields.length !== 6 || fields.some(v => !v)) throw new Error('Ligne incomplète ' + (i + 2))
        const [purchase_date, symbol, quantity, entry_price, currency, fees] = fields.map(v => v.replace(',', '.'))
        return { purchase_date, symbol, quantity, entry_price, currency, fees }
      })
      const symbols = [...new Set(rows.map(row => row.symbol))]
      ask({
        title: rows.length === 1 ? 'Importer un achat ?' : 'Importer ' + rows.length + ' achats ?',
        detail: <>
          <p><strong>{file.name}</strong><br />{symbols.slice(0, 5).join(', ')}{symbols.length > 5 && '…'}</p>
          <p>Chaque symbole peut consommer une partie du quota de données.</p>
        </>,
        label: 'Importer',
        work: async () => {
          const result = await api.request('/positions/import', { method: 'POST', body: { rows } })
          notify(result.imported + ' achat(s) importé(s) · ' + result.skipped + ' doublon(s) ignoré(s).')
          reload()
        },
      })
    })
  }
  return <div className="stack">
    <p>De 1 à 50 achats en devise de cotation. Les lignes CSV identiques comptent une seule fois. Les achats saisis manuellement restent distincts.</p>
    <p className="muted" style={{ overflowWrap: 'anywhere' }}>{header}<br />2025-03-10;AAPL;2;180;USD;1</p>
    <input style={{ maxWidth: '100%' }} aria-label="Fichier CSV" type="file" accept=".csv" disabled={busy} onChange={e => { load(e.target.files[0]); e.target.value = '' }} />
  </div>
}
