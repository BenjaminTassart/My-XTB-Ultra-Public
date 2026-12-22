import React, { useState } from 'react'
import { money, pct } from '../format.js'
import { attribution, performance } from '../performance.js'

export function Performance({ items, data }) {
  const result = performance(items, data)
  if (result.reason) return <p className="muted">Performance · {result.reason}</p>
  return <section>
    <h3>Performance du {result.start} au {result.end}</h3>
    <p>Gain hors apports nets · <strong>{money(result.gain, data.currency)}</strong></p>
    <p>Rendement cumulé (TWR) · <strong>{pct(result.twr)}</strong></p>
    <p>Rendement annualisé (XIRR) · <strong>{pct(result.xirr)}</strong></p>
    {result.xirr == null && <small>Pas de taux unique vérifié dans la plage calculée.</small>}
    <p className="muted">Estimation sur les relevés enregistrés. Dépôts en début de journée, retraits en fin de journée. Le taux annualisé peut être extrême sur une courte période. Après une opération, actualise le relevé du jour.</p>
  </section>
}

export function Exchange({ p, currency }) {
  const [rate, setRate] = useState('')
  const result = attribution(p, Number(rate))
  if (!p.quantity || p.value == null || p.stale || currency === p.currency) return null
  return <details>
    <summary>Comprendre l’effet de change</summary>
    <label>À l’achat, 1 {p.currency} valait combien de {currency} ?
      <input className="input" type="number" step="any" min="0" value={rate}
        onChange={event => setRate(event.target.value)} />
    </label>
    <small>Simulation non enregistrée sur les titres restants, frais d’achat inclus.</small>
    {result && <>
      <p>Gain à change constant · {money(result.market, currency)}</p>
      <p>Effet de change · {money(result.exchange, currency)}</p>
      <strong>Gain latent total · {money(result.total, currency)}</strong>
    </>}
  </details>
}
