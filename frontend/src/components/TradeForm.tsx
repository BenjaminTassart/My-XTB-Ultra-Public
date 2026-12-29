export type TradeInput = {
  id?: string, symbol: string, kind: 'positions' | 'alerts', currency: string, quantity?: string | number,
  daily?: boolean, recurring?: boolean, percent?: string | number, basis?: number, threshold?: string | number,
  direction?: string, mode?: string, fees?: string | number, amount?: string, purchase_date?: string,
  entry_price?: string | number, exchange_rate?: string | number
}
import type { Work } from '../contracts.ts'
import React, { useState } from 'react'
import { api } from '../api.ts'
import { quantity } from '../format.ts'
import { alertPrice, percentageAlert } from '../percentageAlert.ts'
import { InfoTip } from './UI.tsx'

export const empty = { purchase_date: '', fees: '0', symbol: '', quantity: '', amount: '', mode: 'quantity', exchange_rate: '', entry_price: '', currency: 'EUR', threshold: '', daily: false, recurring: false, direction: 'above' }

export default function TradeForm({ initial, destination, action, busy, onSaved, onCancel }: {
  initial: TradeInput, destination: string | null,
  action: (work: Work) => void, busy: boolean,
  onSaved: (conversion?: string) => void, onCancel: () => void
}) {
  const [form, setForm] = useState(initial)
  const target = form?.basis != null ? percentageAlert(form.basis, form.percent ?? '', form.direction ?? '') : null
  const field = (key: Exclude<keyof TradeInput, 'daily' | 'recurring'>) => ({ value: form[key], onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setForm({ ...form, [key]: e.target.value }) })
  async function save(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (destination === '') return
    await action(async () => {
      const body: {symbol: string, currency: string, portfolio_name?: string} = { symbol: form.symbol.trim().toUpperCase(), currency: form.currency }
      if (destination) body.portfolio_name = destination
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
      const saved = await api.request('/' + form.kind + (form.id != null ? '/' + form.id : ''), { method: form.id != null ? 'PUT' : 'POST', body })
      onSaved(saved.conversion)
    })
  }
  return <form className="portfolio-form" onSubmit={save}>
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
          <p className="muted">Le prix est enregistré dans la devise de cotation. Si elle diffère de ta saisie, conversion au dernier taux valide : pour un achat passé, saisis le taux réellement appliqué. Le nombre d’actions est conservé.</p>
        </details>
      </> : <>
        {form.basis == null && <label>Type de seuil<select className="input" value={form.daily ? 'daily' : 'price'}
          onChange={e => setForm({ ...form, daily: e.target.value === 'daily', threshold: '' })}>
          <option value="price">Prix fixe</option><option value="daily">Variation journalière</option>
        </select></label>}
        {form.daily ? <>
          <label>Sens de variation<select className="input" {...field('direction')}><option value="above">Hausse</option><option value="below">Baisse</option></select></label>
          <label>Variation minimale en %<input className="input" type="number" step="any" min="0.00000001" max={form.direction === 'below' ? 99.99999999 : 1e12} required {...field('threshold')} /></label>
          <small className="muted">Entre un nombre positif, même pour une baisse. Sans variation disponible, le contrôle est reporté.</small>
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
        <div className="head-row"><small>Règles de déclenchement</small>
          <InfoTip title="Quand l’alerte se déclenche-t-elle ?"><p>{form.recurring
          ? 'Après déclenchement, une nouvelle observation doit repasser strictement de l’autre côté du seuil pour réarmer l’alerte.'
          : 'Modifier une alerte la réarme.'} Un seuil déjà atteint se déclenche à la prochaine vérification.</p></InfoTip>
        </div>
      </>}
      {form.kind === 'alerts' && !form.daily && <p className="muted">Seuil dans la devise de cotation : USD pour AAPL, EUR pour MC.PA.</p>}
      <div className="chips"><button className="btn primary" disabled={busy || destination === '' || (form.basis != null && !target)}>Enregistrer</button><button type="button" className="btn" disabled={busy} onClick={onCancel}>Annuler</button></div>
    </form>
}
