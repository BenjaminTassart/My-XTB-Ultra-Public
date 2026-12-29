import { historicalRate } from '../exchange.ts'
import type { Performance as PerformanceResult } from '../contracts.ts'
import type { Rates } from '../performance.ts'
import type { Lot, Holdings, Valuation } from '../marketTypes.ts'
import { HistoricalRisk } from './Risk.tsx'
import Benchmark from './Benchmark.tsx'
import { api } from '../api.ts'
import { useEffect, useState } from 'react'
import { money, pct } from '../format.ts'
import { Skeleton } from './UI.tsx'
import { attribution, performance } from '../performance.ts'

async function historical(from: string, to: string, day: string) {
  const scale = from === 'GBX' ? 100 : 1
  const unit = scale === 100 ? "GBP" : from
  const params = new URLSearchParams({ from: unit, to, day })
  const fx = historicalRate(await api.request("/fx?" + params), unit, to, day)
  return { rate: fx.rate / scale, date: fx.date }
}

export function usePerformance(items: Valuation[], data: Holdings, days = 0) {
  const [rates, setRates] = useState<Rates>({})
  const [failed, setFailed] = useState<string | null>(null)
  const result = performance(items, data, rates, days)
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
  return { result, rates, loading: missing && failed !== missing, retry: () => setFailed(null) }
}

export function ReferenceRates({ rates, result, currency }: {
  rates: Rates, result: PerformanceResult,
  currency: string
}) {
  const entries = Object.entries(rates).filter(([key]) => {
    const day = key.split(':')[1]
    return day > result.start && day <= result.end
  })
  if (!entries.length) return null
  return <details>
    <summary>Taux de référence des flux</summary>
    {entries.map(([key, fx]) => <p key={key}>{key.split(':')[1]} · 1 {key.split(':')[0]} = {fx.rate} {currency} (taux du {fx.date})</p>)}
  </details>
}

export function HistoryGap({ result }: {
  result: PerformanceResult
}) {
  if (!result.gap) return null
  return <p className="warning">Un relevé manque le {result.gap.split('-').reverse().join('/')}, jour d’un dépôt ou d’un retrait.
    {' '}Le calcul exclut les dates antérieures au {result.start.split('-').reverse().join('/')}.</p>
}

export function Performance({ items, data }: {
  items: Valuation[], data: Holdings
}) {
  const { result, rates, loading, retry } = usePerformance(items, data)
  const currency = data.currency
  if (loading) return <Skeleton label="Chargement des taux de change…" />
  if (!result.curve) return <p className="muted">Performance · {result.reason}
    {result.missing && <button className="chip" onClick={retry}>Réessayer</button>}
  </p>
  return <section>
    <h3>Performance du {result.start} au {result.end}</h3>
    <HistoryGap result={result} />
    {result.rebuilt > 0 && <p className="muted">{result.rebuilt === 1 ? 'Un relevé reconstitué' : result.rebuilt + ' relevés reconstitués'} sur cette période.</p>}
    <p>Gain hors apports nets · <strong>{money(result.gain, data.currency)}</strong></p>
    <p>Rendement cumulé (TWR) · <strong>{pct(result.twr)}</strong></p>
    <p>Rendement annualisé (XIRR) · <strong>{pct(result.xirr)}</strong></p>
    <HistoricalRisk curve={result.curve} />
    <Benchmark key={currency} curve={result.curve} currency={currency} />
    {result.xirr == null && <small>Pas de taux unique vérifié dans la plage calculée.</small>}
    <ReferenceRates rates={rates} result={result} currency={currency} />
    <p className="muted">Estimation sur les relevés enregistrés. Dépôts en début de journée, retraits en fin de journée. Le taux annualisé peut être extrême sur une courte période. Après une opération, actualise le relevé du jour.</p>
  </section>
}

export function Exchange({ p, currency }: {
  p: Lot, currency: string
}) {
  const [rate, setRate] = useState('')
  const [status, setStatus] = useState('')
  async function loadRate() {
    setStatus('Chargement…')
    try {
      const fx = await historical(p.currency, currency, p.purchase_date!)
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
