import type { Stats } from '../contracts.ts'
import type { Holdings, ValuePoint } from '../marketTypes.ts'
import { useState } from 'react'
import { concentration, historicalRisk, MIN_DAYS, simulateDrop } from '../risk.ts'
import { money, num, pct } from '../format.ts'
import { Section } from './UI.tsx'
import Logo from './Logo.tsx'

export function Concentration({ data, standalone = false }: {
  data: Holdings, standalone?: boolean
}) {
  const [shock, setShock] = useState(10)
  const [target, setTarget] = useState<string | null>(null)
  const info = concentration(data)
  if (!info) return data.items.some(p => p.quantity > 0)
    ? <p className="muted">Concentration indisponible avec des cours manquants ou périmés.</p> : null
  const { rows, largest, effective, currencies, topThree, count } = info
  const symbol = target ?? largest.symbol
  const scenario = simulateDrop(data, info, symbol, shock / 100)
  const content = <>
    {standalone && <div className="ticker"><Logo symbol={largest.symbol} />
      <p><strong>{largest.symbol}</strong> représente <strong>{pct(largest.weight, 1)}</strong> de la valeur des titres.
        {largest.weight > 0.5 && ' Plus de la moitié de la somme investie dépend de cette ligne.'}</p>
    </div>}
    {count > 3 && <p>Trois premières lignes · <strong>{pct(topThree, 1)}</strong></p>}
    <div className="stress">
      {count > 1 && <label>Simuler une baisse sur
        <select value={symbol} onChange={e => setTarget(e.target.value)}>
          {rows.map(row => <option key={row.symbol} value={row.symbol}>{row.symbol} · {pct(row.weight, 1)}</option>)}
          <option value="">Tous les titres</option>
        </select>
      </label>}
      <label>Baisse simulée {symbol ? 'de ' + symbol : 'de tous les titres'} · {shock} %
        <input type="range" min="0" max="100" step="5" value={shock} onChange={e => setShock(Number(e.target.value))} />
      </label>
      {scenario && <div aria-live="polite">
        Perte estimée · <strong className={shock ? 'down' : ''}>{money(scenario.loss, data.currency)}</strong>
        {scenario.impact != null && <> ({pct(scenario.impact)})</>}
        <div>{scenario.withCash ? 'Total avec liquidités' : 'Titres seuls'} après la baisse · <strong>{money(scenario.remaining, data.currency)}</strong></div>
      </div>}
      <small className="muted">Simulation à change constant{symbol && count > 1 && ', autres titres inchangés'}. Les liquidités restent fixes.</small>
    </div>
    {count > 1 && <p>Tes {count} lignes ont la même concentration que <strong>{num(effective, 1)}</strong> titres de poids égal.</p>}
    <h3>Devises de cotation</h3>
    {currencies.map(([unit, weight]) => <div className="risk-unit" key={unit}>
      <span>{unit}</span><div aria-hidden="true"><i style={{ width: Math.min(100, weight * 100) + '%' }} /></div>
      <strong>{pct(weight, 1)}</strong>
    </div>)}
    <p className="muted">Les poids excluent les liquidités. Chaque ETF compte pour une ligne, sans analyse de ses composants ni de leur exposition au change.</p>
  </>
  if (standalone) return <Section title="Concentration actuelle" className="exposure">{content}</Section>
  return <details className="risk">
    <summary>Concentration · {largest.symbol} pèse {pct(largest.weight, 1)}</summary>
    {content}
  </details>
}

export function useHistoricalRisk(curve: ValuePoint[]) {
  const [rate, setRate] = useState('0')
  const parsed = Number(rate.replace(',', '.'))
  const valid = /^-?\d+([.,]\d+)?$/.test(rate) && Number.isFinite(parsed) && parsed > -100 && parsed <= 100
  const stats = historicalRisk(curve, valid ? parsed / 100 : null)
  return { stats, rate, setRate, valid }
}

export function AnnualRisk({ stats, rate, setRate, valid }: {
  stats: Stats, rate: string,
  setRate: (value: string) => void, valid: boolean
}) {
  if (stats.volatility == null) return <div className="risk-progress">
    <div className="head-row"><h3>Volatilité et ratio de Sharpe</h3><strong>{stats.days} / {MIN_DAYS}</strong></div>
    <div className="meter" aria-hidden="true"><i style={{ width: 100 * stats.days / MIN_DAYS + '%' }} /></div>
    <p className="muted">Ces indicateurs apparaissent après {MIN_DAYS} variations quotidiennes consécutives, week-ends compris.</p>
  </div>
  return <>
    <dl className="review-metrics">
      <div><dt>Volatilité annualisée</dt><dd>{pct(stats.volatility)}</dd></div>
      <div><dt>Ratio de Sharpe</dt><dd aria-live="polite">{stats.volatility === 0 ? 'Indéfini' : num(stats.sharpe)}</dd></div>
    </dl>
    <p className="muted">La volatilité mesure l’ampleur des fluctuations. Le ratio de Sharpe rapporte le rendement au-dessus du taux sans risque à cette volatilité.{stats.volatility === 0 && ' Sans fluctuation, le ratio est indéfini.'}</p>
    <label>Taux sans risque annuel supposé (%)
      <input className="input" inputMode="decimal" value={rate} aria-invalid={!valid} onChange={e => setRate(e.target.value)} />
    </label>
    {!valid && <p role="alert">Saisis un taux supérieur à −100 % et inférieur ou égal à 100 %.</p>}
    <p className="muted">Depuis le {stats.since.split('-').reverse().join('/')} · {stats.days} variations consécutives, base 365 jours. Le taux initial de 0 % est une hypothèse modifiable. Une période courte peut donner des estimations instables.</p>
  </>
}

export function HistoricalRisk({ curve }: {
  curve: ValuePoint[]
}) {
  const risk = useHistoricalRisk(curve)
  const { stats } = risk
  if (!stats) return <p className="muted">Historique insuffisant pour mesurer les risques.</p>
  const first = Date.parse(curve[0].day)
  const span = Date.parse(curve.at(-1)!.day) - first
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
    <AnnualRisk {...risk} stats={stats} />
  </details>
}
