import type { Work, Confirm } from '../contracts.ts'
import type { Lot, Holdings, Valuation } from '../marketTypes.ts'
import { purchasesHeader, previewPurchases } from '../purchases.ts'
import { InfoTip, Skeleton } from './UI.tsx'
import { Performance } from './Performance.tsx'
import Reconstruction from './Reconstruction.tsx'
import Assessment from './Assessment.tsx'
import { Balance } from './Overview.tsx'
import React, { useEffect, useState } from 'react'
import { api } from '../api.ts'
import { money, quantity, signedPct, trend } from '../format.ts'

export function Ledger({ p, action, ask, reload, busy }: {
  p: Lot, action: (work: Work) => void,
  ask: Confirm, reload: () => void,
  busy: boolean
}) {
  const [kind, setKind] = useState('')
  const path = '/positions/' + p.id + '/movements'
  function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const fields = new FormData(e.currentTarget)
    const body: { kind: string, day: FormDataEntryValue | null, price: number, fees: number, quantity?: number } = { kind, day: fields.get('day'), price: Number(fields.get('price')), fees: Number(fields.get('fees')) }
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

export function Valuations({ currency, selected, data, busy, action, initiallyOpen, onAdd, assessment, onCash, onPositions }: {
  currency: string, selected: string,
  data: Holdings, busy: boolean,
  action: (work: Work) => void, initiallyOpen: boolean,
  onAdd: () => void, assessment: boolean,
  onCash: () => void, onPositions: () => void
}) {
  const [items, setItems] = useState<Valuation[] | null>(null)
  const [version, update] = useState(0)
  const [error, setError] = useState('')
  const [visible, setVisible] = useState(30)
  const [expanded, setExpanded] = useState(initiallyOpen)
  const hasAssets = data.items.length > 0 || data.cash.length > 0
  const savedToday = items?.some(item => item.day === data.today)
  const unavailable = !data.complete || data.stale || data.cash_stale || data.net_value == null
  const path = '/valuations?currency=' + currency + (selected ? '&portfolio_name=' + encodeURIComponent(selected) : '')
  useEffect(() => {
    let active = true
    setError('')
    setItems(null)
    if (!data) return
    api.request(path).then(d => { if (active) setItems(d.items) }).catch(e => { if (active) setError(e.message) })
    return () => { active = false }
  }, [path, version, data])
  const reconstruction = hasAssets && <Reconstruction data={data} items={items} selected={selected}
    busy={busy} action={action} refresh={() => update(v => v + 1)} />
  const capture = <>
    {hasAssets && unavailable && <p className="warning">Enregistrement en attente de cours ou de taux de change récents pour toute la sélection.</p>}
    {hasAssets ? <button className="btn" disabled={busy || unavailable || !items} onClick={() => action(async () => {
      await api.request(path, { method: 'POST' })
      update(v => v + 1)
    })}>{savedToday ? 'Remplacer le relevé du jour' : 'Enregistrer la valeur du jour'}</button> : <button className="btn" onClick={onAdd}>Ajouter une position</button>}
  </>
  const status = <>
    {error && <p role="alert">{error} <button className="chip" onClick={() => update(v => v + 1)}>Réessayer</button></p>}
    {!items && !error && <Skeleton label="Chargement des relevés…" />}
  </>
  if (assessment) return <Assessment reconstruction={reconstruction} data={data} items={items} capture={capture} status={status}
    onCash={onCash} onPositions={onPositions} />
  return <details className="card pad" open={expanded} onToggle={e => setExpanded(e.currentTarget.open)}>
    <summary>Historique de valorisation · {currency}</summary>
    <div className="head-row"><span className="muted">{selected || 'Tous les portefeuilles'} · un relevé par jour</span><InfoTip title="Enregistrement des relevés"><p>Les anciens relevés communs se consultent dans « Tous les portefeuilles ». La sauvegarde du jour concerne la sélection affichée. La vue globale enregistre aussi les relevés individuels disponibles. Un enregistrement par jour UTC et par devise. Un nouvel enregistrement remplace celui du jour.</p></InfoTip></div>
    {capture}
    {reconstruction}
    {status}
    {items?.length === 0 && <p className="muted">Aucun relevé en {currency}. {selected && 'Les anciens relevés communs restent dans « Tous les portefeuilles ».'} {!hasAssets && 'Ajoute une position ou ouvre « Liquidités » pour saisir ton solde initial. Le rendement nécessite deux relevés avec liquidités à des dates différentes.'}</p>}
    {expanded && items && hasAssets && data.currency === currency && <Performance items={items} data={data} />}
    {!!items?.length && <Balance currency={currency} items={items} />}
    {items?.slice(0, visible).map(i => <p key={i.day}>{i.day}{i.source === 'reconstructed' && ' · reconstitué'}{i.source === 'close' && ' · clôture'} {i.verified === false && '· journal modifié'}{i.verified === null && '· ancien relevé non vérifiable'} · {money(i.value, i.currency)} de titres {i.cash != null && <>· {money(i.cash, i.currency)} de liquidités · total {money(i.net_value, i.currency)}</>}</p>)}
    {items && items.length > visible && <button className="chip" onClick={() => setVisible(n => n + 30)}>Afficher les relevés précédents</button>}
  </details>
}

export function ImportPurchases({ destination, busy, action, ask, reload, notify }: {
  destination: string, busy: boolean,
  action: (work: Work) => void, ask: Confirm,
  reload: (count: number) => void, notify: (value: string) => void
}) {
  function load(file?: File) {
    if (!file) return
    action(async () => {
      if (file.size > 50000) throw new Error('Fichier trop volumineux.')
      const { rows, duplicates, unique } = previewPurchases(await file.text())
      ask({
        title: unique === 1 ? 'Importer un achat ?' : 'Importer ' + unique + ' achats ?',
        detail: <>
          <p><strong>{file.name}</strong><br />Portefeuille · {destination}</p>
          <ol className="csv-preview" tabIndex={0} aria-label="Aperçu des achats">
            {rows.map((r, i) => <li key={i}>
              <b>{r.symbol}</b> · {r.purchase_date.split('-').reverse().join('/')}
              <small>Ligne {i + 2} · {r.quantity.replace('.', ',')} × {r.entry_price.replace('.', ',')} {r.currency}</small>
              <small>Frais · {r.fees.replace('.', ',')} {r.currency}</small>
              {duplicates[i] && <small className="warning">Doublon de la ligne {duplicates[i]} · ignoré</small>}
            </li>)}
          </ol>
          <p>Les achats déjà importés restent dans leur portefeuille actuel.</p>
          <p>Chaque symbole peut consommer une partie du quota de données.</p>
        </>,
        label: 'Importer',
        work: async () => {
          const result = await api.request('/positions/import', { method: 'POST', body: { rows, portfolio_name: destination } })
          notify(result.imported + ' achat(s) importé(s) · ' + result.skipped + ' doublon(s) ignoré(s).')
          reload(result.imported)
        },
      })
    })
  }
  return <div className="stack">
    <p>De 1 à 50 achats en devise de cotation. Les lignes CSV identiques comptent une seule fois. Les achats saisis manuellement restent distincts.</p>
    <p className="muted" style={{ overflowWrap: 'anywhere' }}>{purchasesHeader}<br />2025-03-10;AAPL;2;180;USD;1</p>
    <input style={{ maxWidth: '100%' }} aria-label="Fichier CSV" type="file" accept=".csv" disabled={busy || !destination} onChange={e => { load(e.target.files?.[0]); e.target.value = '' }} />
  </div>
}
