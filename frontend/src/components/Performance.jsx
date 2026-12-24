import { HistoricalRisk } from './Risk.jsx'
import Benchmark from './Benchmark.jsx'
import { api } from '../api.js'
import React, { useEffect, useState } from 'react'
import { money, pct } from '../format.js'
import { Skeleton } from './UI.jsx'
import { attribution, performance } from '../performance.js'

async function historical(from, to, day) {
  const scale = from === 'GBX' ? 100 : 1
  const params = new URLSearchParams({ from: scale === 100 ? 'GBP' : from, to, day })
  const fx = await api.request('/fx?' + params)
  if (fx.stale || !Number.isFinite(fx.rate) || fx.rate <= 0) throw new Error('Taux indisponible.')
  return { rate: fx.rate / scale, date: fx.date }
}

export function Performance({ items, data }) {
  const [rates, setRates] = useState({})
  const [failed, setFailed] = useState(null)
  const result = performance(items, data, rates)
  const { missing } = result
  const currency = data.currency
  useEffect(() => {
    if (!missing || missing === failed) return
    let active = true
    const [unit, day] = missing.split(':')
    historical(unit, currency, day).then(fx => {
      if (active) setRates(old => ({ ...old, [missing]: fx }))
    }).catch(() => { if (active) setFailed(missing) })
    return () => { active = false }
  }, [missing, failed, currency])
  if (missing && failed !== missing) return <Skeleton label="Chargement des taux de change…" />
  if (result.reason) return <p className="muted">Performance · {result.reason}
    {missing && <button className="chip" onClick={() => setFailed(null)}>Réessayer</button>}
  </p>
  return <section>
    <h3>Performance du {result.start} au {result.end}</h3>
    <p>Gain hors apports nets · <strong>{money(result.gain, data.currency)}</strong></p>
    <p>Rendement cumulé (TWR) · <strong>{pct(result.twr)}</strong></p>
    <p>Rendement annualisé (XIRR) · <strong>{pct(result.xirr)}</strong></p>
    <HistoricalRisk curve={result.curve} />
    <Benchmark key={currency} curve={result.curve} currency={currency} />
    {result.xirr == null && <small>Pas de taux unique vérifié dans la plage calculée.</small>}
    {Object.keys(rates).length > 0 && <details>
      <summary>Taux de référence des flux</summary>
      {Object.entries(rates).map(([key, fx]) => <p key={key}>{key.split(':')[1]} · 1 {key.split(':')[0]} = {fx.rate} {currency} (taux du {fx.date})</p>)}
    </details>}
    <p className="muted">Estimation sur les relevés enregistrés. Dépôts en début de journée, retraits en fin de journée. Le taux annualisé peut être extrême sur une courte période. Après une opération, actualise le relevé du jour.</p>
  </section>
}

export function Exchange({ p, currency }) {
  const [rate, setRate] = useState('')
  const [status, setStatus] = useState('')
  async function loadRate() {
    setStatus('Chargement…')
    try {
      const fx = await historical(p.currency, currency, p.purchase_date)
      setRate(String(fx.rate))
      setStatus('Taux de référence du ' + fx.date + ' · modifiable selon ton relevé.')
    } catch {
      setStatus('Taux indisponible. Saisis le taux de ton relevé.')
    }
  }
  const result = attribution(p, Number(rate))
  if (!p.quantity || p.value == null || p.stale || currency === p.currency) return null
  return <details>
    <summary>Comprendre l’effet de change</summary>
    {p.purchase_date && <button className="chip" disabled={status === 'Chargement…'} onClick={loadRate}>Charger le taux à l’achat</button>}
    {status && <p role="status">{status}</p>}
    <label>À l’achat, 1 {p.currency} valait combien de {currency} ?
      <input className="input" type="number" step="any" min="0" value={rate}
        disabled={status === 'Chargement…'} onChange={event => { setRate(event.target.value); setStatus('') }} />
    </label>
    <small>Simulation non enregistrée sur les titres restants, frais d’achat inclus.</small>
    {result && <>
      <p>Gain à change constant · {money(result.market, currency)}</p>
      <p>Effet de change · {money(result.exchange, currency)}</p>
      <strong>Gain latent total · {money(result.total, currency)}</strong>
    </>}
  </details>
}
