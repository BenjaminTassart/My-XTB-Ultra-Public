import type { ComparisonRow } from '../contracts.ts'
import type { PriceHistory } from '../marketTypes.ts'
import { useState } from 'react'
import { api } from '../api.ts'
import { relativePrices } from '../catalog.ts'
import { signedPct, num } from '../format.ts'
import { Skeleton } from './UI.tsx'

const colors = ['#368bdf', '#a18da0', '#9d71e7', '#708fa0']
const dashes = ['none', '8 3', '3 3', '12 3 3 3']

export default function ComparePrices({ rows }: {
  rows: ComparisonRow[]
}) {
  const [history, setHistory] = useState<(PriceHistory | {symbol: string, error: string})[] | null>(null)
  const [pending, setPending] = useState(false)
  const [sessions, setSessions] = useState(63)
  const valid = rows.filter(r => !r.error)
  if (valid.length < 2) return null
  async function load() {
    setPending(true)
    try {
      setHistory(await Promise.all(valid.map(async ({ symbol }) => {
        try { return await api.history(symbol) }
        catch (e) { if (!(e instanceof Error)) throw e; return { symbol, error: e.message } }
      })))
    } finally { setPending(false) }
  }
  if (pending) return <Skeleton label="Chargement des historiques…" />
  if (!history) return <>
    <button className="btn" onClick={load}>Comparer les historiques</button>
    <p className="muted">Un historique par titre disponible. Les données absentes du cache consomment du quota.</p>
  </>
  const available = history.filter(h => 'points' in h)
  const result = relativePrices(available, sessions)
  const values = result?.series.flatMap(s => s.values) || []
  const low = Math.min(99, ...values)
  const high = Math.max(101, ...values)
  const y = (n: number) => 10 + 140 * (high - n) / (high - low)
  const ticks = [high, 100, low].filter(n => n === 100 || Math.abs(y(n) - y(100)) > 14)
  return <>
    <h3>Cours ramenés à 100</h3>
    {history.filter(h => 'error' in h).map(h => <p role="alert" key={h.symbol}>{h.symbol} · {h.error}</p>)}
    {!result ? <p>Moins de deux séances communes disponibles.</p> : <>
      <div className="chips">{[21, 63, 252, 1260].filter(n => n <= 63 || available.every(h => h.points.length > n)).map(n =>
        <button className="chip" key={n} aria-pressed={sessions === n} onClick={() => setSessions(n)}>{n} séances</button>)}</div>
      <p className="muted">Du {result.dates[0]} au {result.dates.at(-1)} · {result.dates.length - 1} variations communes</p>
      <svg viewBox="0 0 400 160" width="100%" role="img" aria-label="Évolution des cours sur les séances communes, base 100">
        {ticks.map(n => <g key={n}>
          <line x1="52" x2="397" y1={y(n)} y2={y(n)} stroke="var(--border)" />
          <text x="48" y={y(n) + 4} fontSize="12" textAnchor="end" fill="var(--muted)">{num(n, 1)}</text>
        </g>)}
        {result.series.map((s, i) => <polyline key={s.symbol} stroke={colors[i]} strokeDasharray={dashes[i]} strokeWidth="2.4" fill="none"
          points={s.values.map((v, j) => (52 + 345 * j / (s.values.length - 1)) + ',' + y(v)).join(' ')} />)}
      </svg>
      {result.series.map((s, i) => <p key={s.symbol}><svg width="35" height="12" aria-hidden="true"><path d="M0 6H32" stroke={colors[i]} strokeDasharray={dashes[i]} strokeWidth="3" /></svg>
        <strong>{s.symbol} · {signedPct(s.change)}</strong> · {available[i].source}{available[i].stale && ' · historique périmé'}</p>)}
      <small className="muted">Clôtures dans la devise de chaque titre, sans conversion ni ajout des dividendes. Les ajustements des fournisseurs peuvent différer.</small>
    </>}
    {history.some(h => 'error' in h) && <button className="chip" onClick={load}>Réessayer les historiques</button>}
  </>
}
