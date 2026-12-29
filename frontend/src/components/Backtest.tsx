import type { BacktestRun } from '../contracts.ts'
import type { PriceHistory } from '../marketTypes.ts'
import { useMemo, useState } from 'react'
import { backtest, strategies } from '../backtest.ts'
import { compact, num, pct, quantity } from '../format.ts'
import { path } from '../chartPath.ts'

const metrics: [keyof BacktestRun["stats"], string, (v: number | null) => string][] = [
  ['final', 'Capital final', num], ['total', 'Rendement net', pct],
  ['annual', 'Annualisé', pct], ['drawdown', 'Baisse maximale', pct],
  ['volatility', 'Volatilité annualisée', pct], ['exposure', 'Exposition', pct],
  ['orders', 'Ordres', String], ['costs', 'Frais', num],
  ['closed', 'Positions clôturées', String], ['success', 'Part gagnante', pct],
]

function Comparison({ selected, benchmark }: {
  selected: BacktestRun, benchmark: BacktestRun
}) {
  const values = [...selected.curve, ...benchmark.curve].map(p => p.value)
  const low = Math.min(...values), high = Math.max(...values)
  const x = (i: number) => 4 + 284 * i / (selected.curve.length - 1)
  const y = (v: number) => high === low ? 75 : 136 - 122 * (v - low) / (high - low)
  return <>
    <h3>Évolution du capital</h3>
    <p>{selected.curve[0].date} au {selected.curve.at(-1)!.date} · {selected.curve.length - 1} séances</p>
    <svg className="chart" viewBox="0 0 360 150" role="img" aria-label="Capital simulé en trait plein et Buy and Hold en pointillés">
      {(high === low ? [low] : [low, (low + high) / 2, high]).map(v =>
        <g key={v}><line x1="4" x2="288" y1={y(v)} y2={y(v)} className="grid-line" />
          <text x="358" y={y(v) + 4} textAnchor="end" className="axis">{compact(v)}</text></g>)}
      <path d={path(selected.curve, x, y, 'value')} stroke="var(--line-1)" strokeWidth="2" fill="none" />
      <path d={path(benchmark.curve, x, y, 'value')} stroke="var(--line-2)" strokeWidth="2" strokeDasharray="5 4" fill="none" />
    </svg>
    <table aria-label="Comparaison des résultats">
      <thead><tr><th>Mesure</th><th>━ Stratégie</th><th>┄ Buy and Hold</th></tr></thead>
      <tbody>{metrics.map(([key, label, format]) =>
        <tr key={key}><th scope="row">{label}</th>
          <td>{format(selected.stats[key])}</td><td>{format(benchmark.stats[key])}</td></tr>)}</tbody>
    </table>
    <p className="muted">Rendement annualisé dès 365 jours. Part gagnante calculée après frais sur les positions clôturées uniquement. Un tiret indique une mesure indisponible.</p>
  </>
}

function Journal({ trades, label }: {
  trades: BacktestRun['trades'], label: string
}) {
  return <details>
    <summary>Journal · {label} ({trades.length})</summary>
    {trades.length === 0 && <p>Aucun ordre sur cette période.</p>}
    {trades.map(t => <p key={t.date}>
      <strong>{t.date} · {t.buy ? 'Achat' : 'Vente'}</strong> · {quantity(t.quantity)} × {quantity(t.price)} · frais {quantity(t.fee)}
      <br />Signal du {t.signal} · {t.reason}
    </p>)}
  </details>
}

export default function Backtest({ history, currency, source }: {
  history: PriceHistory, currency: string,
  source: string
}) {
  const [open, setOpen] = useState(false)
  const [strategy, setStrategy] = useState<keyof typeof strategies>('trend')
  const [sessions, setSessions] = useState('')
  const [capital, setCapital] = useState('10000')
  const [fee, setFee] = useState('0')
  const rule = strategies[strategy]
  const result = useMemo(() => open && backtest(history.points, {
    strategy, sessions: sessions ? Number(sessions) : undefined,
    capital: Number(capital), fee: fee === '' ? NaN : Number(fee),
  }), [open, history.points, strategy, sessions, capital, fee])

  return <details className="backtest" onToggle={e => setOpen(e.currentTarget.open)}>
    <summary>Backtesting de stratégies</summary>
    {open && <>
      <p className="muted">{source || 'Source inconnue'} · {currency || 'Devise de cotation inconnue'} · au {history.points.at(-1)![0]}</p>
      {history.stale && <p className="warning">Historique en cache non actualisé.</p>}
      <div className="simulation-fields">
        <label>Stratégie<select className="input" value={strategy} onChange={e => setStrategy(e.target.value as keyof typeof strategies)}>
          {Object.entries(strategies).map(([id, s]) => <option key={id} value={id}>{s.label}</option>)}
        </select></label>
        <label>Période simulée<select className="input" value={sessions} onChange={e => setSessions(e.target.value)}>
          <option value="">Maximum après initialisation</option>
          {[21, 63, 126, 252, 504].map(n => <option key={n} value={n}>{n} dernières séances</option>)}
        </select></label>
        <label>Capital virtuel<input className="input" type="number" min="0" step="any" value={capital} onChange={e => setCapital(e.target.value)} /></label>
        <label>Frais par ordre<input className="input" type="number" min="0" step="any" value={fee} onChange={e => setFee(e.target.value)} /></label>
      </div>
      <p>Achat · {rule.enter}<br />{strategy === 'hold' ? rule.exit : 'Vente · ' + rule.exit}</p>
      <p className="muted">Signal à la clôture, exécution à la clôture suivante. Départ en liquidités, investissement intégral en fractions, sans levier. La référence achète à la première exécution possible. Pas de vente forcée à la fin.</p>
      {!result || !result.selected ? <p role="status" className="warning">{result && result.error}</p> : <>
        <Comparison {...result} />
        <Journal trades={result.selected.trades} label={rule.label} />
        {strategy !== 'hold' && <Journal trades={result.benchmark.trades} label="Buy and Hold" />}
      </>}
      <p className="muted">Simulation historique sans ordre réel ni garantie future. Hors change, intérêts, fiscalité et glissement. Dividendes et divisions sans retraitement spécifique. Des séances manquantes peuvent passer inaperçues.</p>
    </>}
  </details>
}
