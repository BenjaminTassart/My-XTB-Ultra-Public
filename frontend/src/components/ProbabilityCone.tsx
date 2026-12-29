import type { PriceHistory, Candle } from '../marketTypes.ts'
import { useMemo, useState } from 'react'
import { coverage, HORIZONS, probabilityCone, QUANTILES } from '../probabilityCone.ts'
import { num, pct } from '../format.ts'
import { SegmentedControl } from './UI.tsx'

function price(v: number) {
  if (v < 0.0001 || v >= 1e8) return v.toExponential(3).replace('.', ',')
  return num(v, Math.max(2, 4 - Math.floor(Math.log10(v))))
}

function Fan({ curve, horizon }: {
  curve: number[][], horizon: number
}) {
  const x = (h: number) => 10 + 260 * h / 63
  const min = Math.log(curve[63][0])
  const max = Math.log(curve[63][4])
  const y = (v: number) => 166 - 150 * (Math.log(v) - min) / (max - min)
  const line = (i: number) => curve.map((row, h) => x(h).toFixed(2) + ',' + y(row[i]).toFixed(2))
  const band = (i: number) => [...line(i), ...line(4 - i).reverse()].join(' ')
  return <svg className="chart" viewBox="0 0 328 200" role="img"
    aria-label="Dispersion théorique sur 63 séances, échelle logarithmique. Les valeurs sont détaillées sous le graphique.">
    <polygon points={band(0)} fill="var(--line-2)" opacity=".18" />
    <polygon points={band(1)} fill="var(--line-1)" opacity=".32" />
    {QUANTILES.map((q, i) => <g key={q}>
      <polyline points={line(i).join(' ')} fill="none" strokeWidth="1.5"
        stroke={i === 2 ? 'var(--text)' : i === 1 || i === 3 ? 'var(--line-1)' : 'var(--line-2)'}
        strokeDasharray={i === 2 ? '4 3' : undefined} />
      <text x="280" y={y(curve[63][i]) + 4} className="axis">{q} %</text>
      <circle cx={x(horizon)} cy={y(curve[horizon][i])} r="3" fill="var(--text)" />
    </g>)}
    <circle cx={x(0)} cy={y(curve[0][2])} r="4" fill="var(--text)" />
    {HORIZONS.map(h => <g key={h}>
      <line x1={x(h)} x2={x(h)} y1="8" y2="175" stroke={h === horizon ? 'var(--text)' : 'var(--muted)'} opacity=".5" strokeDasharray="3 4" />
      <text x={x(h)} textAnchor="middle" y="193" className="axis">J+{h}</text>
    </g>)}
  </svg>
}

function Projection({ points, currency }: {
  points: Candle[], currency: string
}) {
  const [horizon, choose] = useState(21)
  const model = useMemo(() => probabilityCone(points), [points])
  const past = useMemo(() => model.error ? null : coverage(points, horizon), [points, horizon, model])
  if (!model.curve || !past) return <p className="warning">{model.error}</p>
  const { date, start, close, curve, sigma } = model
  const values = curve[horizon]
  return <>
    <p>Dernière clôture du {date} · <strong>{price(close)} {currency || '(devise inconnue)'}</strong></p>
    <p className="muted">Volatilité journalière de {pct(sigma, 3)} sur 63 variations depuis le {start}. Cours en devise de cotation.</p>
    {sigma === 0
      ? <p className="warning">Volatilité nulle sur cet échantillon. Tous les quantiles coïncident avec la dernière clôture. Le risque futur reste inconnu.</p>
      : <><Fan curve={curve} horizon={horizon} /><small className="muted">Prix en échelle logarithmique · horizon en séances</small></>}
    <SegmentedControl label="Horizon du cône" options={HORIZONS.map(h => [h, 'J+' + h])} value={horizon} onChange={choose} />
    <div aria-live="polite">
      <h3>À {horizon} séances · {currency || 'devise inconnue'}</h3>
      <dl>{QUANTILES.map((q, i) => <div key={q}>
        <dt>{q === 50 ? 'Médiane (50 %)' : 'Quantile ' + q + ' %'}</dt>
        <dd>{price(values[i])}</dd>
      </div>)}</dl>
    </div>
    <p>Le modèle suppose des variations logarithmiques indépendantes, de loi normale, de moyenne nulle et de volatilité constante. Les bandes centrales de 68 % et 90 % sont théoriques. Leur probabilité future n’est pas validée.</p>
    <p className="muted">Aucun ajustement supplémentaire des divisions ou dividendes. Une interruption de plus de sept jours bloque le calcul. Des lacunes plus courtes peuvent rester invisibles.</p>
    <details>
      <summary>Vérification historique à {horizon} séances</summary>
      {past.total ? <>
        <p>Clôtures dans la bande de 16 à 84 % · {past.inner}/{past.total} ({pct(past.inner / past.total, 1)})</p>
        <p>Clôtures dans la bande de 5 à 95 % · {past.outer}/{past.total} ({pct(past.outer / past.total, 1)})</p>
      </> : <p>Aucune période complète et exploitable pour cet horizon.</p>}
      <p className="muted">Reconstitution à partir de la 64ᵉ clôture disponible. Chaque estimation utilise les 63 variations précédentes et se compare à la clôture {horizon} séances plus tard. Périodes évaluées sans chevauchement. Fenêtres écartées · {past.skipped}. Un petit échantillon limite l’interprétation.</p>
    </details>
  </>
}

export default function ProbabilityCone({ history, currency, source }: {
  history: PriceHistory, currency: string,
  source: string
}) {
  const [open, setOpen] = useState(false)
  return <details className="probability-cone" onToggle={e => setOpen(e.currentTarget.open)}>
    <summary>Cône de probabilité</summary>
    {open && <>
      <p className="muted">{source || 'Source inconnue'} · Scénarios théoriques</p>
      {history.stale && <p className="warning">Historique en cache non actualisé.</p>}
      <Projection points={history.points} currency={currency} />
    </>}
  </details>
}
