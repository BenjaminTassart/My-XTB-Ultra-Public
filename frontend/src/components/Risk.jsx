import React, { useState } from 'react'
import { concentration, historicalRisk, MIN_DAYS } from '../risk.js'
import { money, num, pct } from '../format.js'

export function Concentration({ data }) {
  const [shock, setShock] = useState(10)
  const info = concentration(data)
  if (!info) return data.items.some(p => p.quantity > 0)
    ? <p className="muted">Concentration indisponible avec des cours manquants ou périmés.</p> : null
  const { largest, effective, currencies, topThree, count } = info
  return <details className="risk">
    <summary>Concentration · {largest.symbol} pèse {pct(largest.weight, 1)}</summary>
    {count > 3 && <p>Trois premières lignes · <strong>{pct(topThree, 1)}</strong></p>}
    <p>Concentration équivalente à <strong>{num(effective, 1)}</strong> titre(s) de même poids, sur {count} détenu(s).</p>
    <h3>Devises de cotation</h3>
    {currencies.map(([unit, weight]) => <div className="risk-unit" key={unit}>
      <span>{unit}</span><div aria-hidden="true"><i style={{ width: pctWidth(weight) }} /></div>
      <strong>{pct(weight, 1)}</strong>
    </div>)}
    <p className="muted">Hors liquidités. Les lots d’un même symbole sont regroupés. Chaque ETF compte pour une ligne, sans analyse de ses composants ni de leur exposition au change.</p>
    <label>Baisse simulée de {largest.symbol} · {shock} %
      <input type="range" min="0" max="100" step="5" value={shock} onChange={e => setShock(Number(e.target.value))} />
    </label>
    <p aria-live="polite">Si les autres cours et le change restent fixes, la valeur des titres baisserait de <strong>{money(largest.value * shock / 100, data.currency)}</strong> ({pct(largest.weight * shock / 100)}).</p>
  </details>
}

function pctWidth(weight) {
  return Math.min(100, weight * 100) + '%'
}

export function HistoricalRisk({ curve }) {
  const [rate, setRate] = useState('0')
  const parsed = Number(rate.replace(',', '.'))
  const valid = /^-?\d+([.,]\d+)?$/.test(rate) && Number.isFinite(parsed) && parsed > -100 && parsed <= 100
  const stats = historicalRisk(curve, valid ? parsed / 100 : null)
  if (!stats) return <p className="muted">Historique insuffisant pour mesurer les risques.</p>
  const first = Date.parse(curve[0].day)
  const span = Date.parse(curve.at(-1).day) - first
  const points = stats.depths.map((depth, i) => [
    320 * (Date.parse(curve[i].day) - first) / span, 4 + 80 * depth / Math.min(-0.001, stats.worst)
  ].join(',')).join(' ')
  return <details className="risk">
    <summary>Risques · baisse maximale {pct(stats.worst)}</summary>
    <p>Écart au dernier sommet · <strong>{pct(stats.current)}</strong></p>
    {stats.start ? <>
      <svg viewBox="0 0 320 90" width="100%" role="img" aria-label="Baisse depuis chaque sommet, de zéro à la baisse maximale observée">
        <path d="M0 4H320" stroke="var(--muted)" strokeDasharray="4 4" />
        <polygon points={'0,4 ' + points + ' 320,4'} fill="currentColor" opacity=".12" />
        <polyline points={points} fill="none" stroke="currentColor" strokeWidth="2" />
      </svg>
      <p>Du sommet du {stats.start} au creux du {stats.trough} · {stats.recovery ? 'sommet retrouvé le ' + stats.recovery : 'sommet non retrouvé sur la période'}.</p>
    </> : <p>Aucune baisse entre les relevés disponibles.</p>}
    <p className="muted">Calcul sur le rendement cumulé corrigé des dépôts et retraits. Une baisse entre deux relevés peut passer inaperçue.</p>
    {stats.volatility == null ? <p>{stats.days} variation(s) quotidienne(s) consécutive(s) sur les {MIN_DAYS} nécessaires pour la volatilité et le ratio de Sharpe.</p> : <>
      <h3>Risque annualisé</h3>
      <p>Volatilité · <strong>{pct(stats.volatility)}</strong></p>
      <label>Taux sans risque annuel supposé (%)
        <input className="input" inputMode="decimal" value={rate} aria-invalid={!valid} onChange={e => setRate(e.target.value)} />
      </label>
      {!valid && <p role="alert">Saisis un taux supérieur à −100 % et inférieur ou égal à 100 %.</p>}
      <p aria-live="polite">Ratio de Sharpe · <strong>{stats.volatility === 0 ? 'indéfini (volatilité nulle)' : num(stats.sharpe)}</strong></p>
      <p className="muted">Depuis le {stats.since} · {stats.days} variations consécutives, base 365 jours. Le taux initial de 0 % est une hypothèse modifiable. Une période courte peut donner des estimations instables.</p>
    </>}
  </details>
}
