import type { ValuePoint } from '../marketTypes.ts'
import { useState } from 'react'
import { api } from '../api.ts'
import { compare, compareDrawdowns, readIndex } from '../benchmark.ts'
import { num, pct, signedPct } from '../format.ts'
import { Skeleton } from './UI.tsx'

const funds: Record<string, Record<string, string>> = {
  EUR: { 'CW8.PA': 'MSCI World', 'ESE.PA': 'S&P 500', 'CAC.PA': 'CAC 40' },
  USD: { URTH: 'MSCI World', SPY: 'S&P 500' },
}

const date = (day?: string | null) => day ? day.split('-').reverse().join('/') : '—'

function Chart({ points, label }: {
  points: NonNullable<ReturnType<typeof compare>>, label: string
}) {
  const [selected, setSelected] = useState('')
  const first = points[0], last = points.at(-1)!
  const current = points.find(p => p.day === selected) || last
  const values = points.flatMap(p => [p.portfolio, p.reference])
  const low = Math.min(99, ...values), high = Math.max(101, ...values)
  const y = (v: number) => 12 + 134 * (high - v) / (high - low)
  const x = (day: string) => 64 + 320 * (Date.parse(day) - Date.parse(first.day)) / (Date.parse(last.day) - Date.parse(first.day))
  const gap = current.portfolio - current.reference
  const risk = compareDrawdowns(points, current.day)
  return <>
    <p className="muted">Base 100 du {date(first.day)} au {date(last.day)} · {points.length} dates communes</p>
    <svg viewBox="0 0 400 160" width="100%" role="img" aria-label={'Rendement du portefeuille et de ' + label + ' en base 100'}>
      {[high, 100, low].filter(n => n === 100 || Math.abs(y(n) - y(100)) > 15).map(n => <g key={n}>
        <line x1="64" x2="384" y1={y(n)} y2={y(n)} stroke="var(--border)" />
        <text x="58" y={y(n) + 4} fontSize="13" fill="var(--muted)" textAnchor="end">{num(n, 1)}</text>
      </g>)}
      <line x1={x(current.day)} x2={x(current.day)} y1="8" y2="150" stroke="var(--muted)" />
      {(['portfolio', 'reference'] as const).map((key, i) => <g key={key} stroke={i ? '#9185c3' : '#368bdf'}>
        <polyline fill="none" strokeWidth="2.8" strokeDasharray={i ? '7 4' : 'none'}
          points={points.map(p => x(p.day) + ',' + y(p[key])).join(' ')} />
        <circle cx={x(current.day)} cy={y(current[key])} r="4" fill="var(--surface)" strokeWidth="2" />
      </g>)}
    </svg>
    <label className="record">Date comparée
      <select value={current.day} onChange={e => setSelected(e.target.value)}>
        {[...points].reverse().map(p => <option key={p.day} value={p.day}>{date(p.day)}</option>)}
      </select>
    </label>
    <table className="benchmark-table" aria-label={'Comparaison du ' + date(first.day) + ' au ' + date(current.day)}>
      <thead><tr><td /><th scope="col">Portefeuille</th><th scope="col">{label}</th></tr></thead>
      <tbody>
        <tr><th scope="row">Rendement</th>
          <td>{signedPct(current.portfolio - 100)}</td><td>{signedPct(current.reference - 100)}</td></tr>
        {risk && <>
          <tr><th scope="row">Baisse max.</th>
            <td>{pct(risk.portfolio.worst)}</td><td>{pct(risk.reference.worst)}</td></tr>
          {(risk.portfolio.start || risk.reference.start) && <>
            <tr><th scope="row">Sommet</th>
              <td>{date(risk.portfolio.start)}</td><td>{date(risk.reference.start)}</td></tr>
            <tr><th scope="row">Creux</th>
              <td>{date(risk.portfolio.trough)}</td><td>{date(risk.reference.trough)}</td></tr>
          </>}
        </>}
      </tbody>
    </table>
    <p>Écart de rendement · <strong>{gap > 0 ? '+' : ''}{num(gap)} points</strong></p>
    {risk && Math.abs(risk.gap) >= 0.00005 && <p>La baisse maximale du portefeuille est{' '}
      <strong>{risk.gap > 0 ? 'moins' : 'plus'} forte de {num(Math.abs(risk.gap) * 100)} points</strong> que celle de la référence.</p>}
    <p className="muted">{risk
      ? 'Les baisses utilisent uniquement les dates communes jusqu’au ' + date(current.day) + '. Des creux entre deux dates peuvent manquer.'
      : 'Choisis une date plus récente pour comparer les baisses.'}</p>
  </>
}

export default function Benchmark({ curve, currency, followPeriod = false }: {
  curve: ValuePoint[], currency: string,
  followPeriod?: boolean
}) {
  const choices = funds[currency]
  const [symbol, choose] = useState(Object.keys(choices)[0])
  const [series, setSeries] = useState<{prices: [string,number][], source: string} | null>(null)
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  const [days, setDays] = useState(0)
  async function load(file?: File) {
    setPending(true)
    setSeries(null)
    setError('')
    try {
      if (file) {
        if (file.size > 500000) throw new Error('Fichier limité à 500 Ko.')
        setSeries({ prices: readIndex(await file.text(), currency), source: file.name })
      } else {
        const h = await api.history(symbol)
        if (h.stale || h.symbol !== symbol) throw new Error('Historique périmé ou incompatible.')
        setSeries({ prices: h.points.map(p => [p[0], p[4]]), source: h.source })
      }
    } catch (e) { if (!(e instanceof Error)) throw e; setError(e.message) } finally { setPending(false) }
  }
  const points = series && compare(curve, series.prices, days)
  return <details>
    <summary>Comparer à un indice · {currency}</summary>
    <label>Référence<select className="input" disabled={pending} value={symbol} onChange={e => {
      choose(e.target.value); setSeries(null); setError(''); setDays(0)
    }}>
      {Object.entries(choices).map(([code, name]) => <option key={code} value={code}>{name} · ETF {code}</option>)}
      <option value="csv">Indice importé (CSV)</option>
    </select></label>
    {symbol === 'csv' ? <>
      <p className="muted">Fichier local avec en-tête date;close;currency et une ligne par date, par exemple 2026-01-05;102,50;{currency}. Aucune donnée envoyée.</p>
      <input style={{ maxWidth: '100%' }} aria-label="Importer les clôtures" type="file" accept=".csv" disabled={pending}
        onChange={e => { if (e.target.files?.[0]) load(e.target.files?.[0]); e.target.value = '' }} />
    </> : <>
      <p className="muted">Les clôtures de l’ETF approchent l’indice. Frais, distributions et ajustements peuvent créer un écart. Chargement sur demande selon le quota disponible.</p>
      {currency === 'USD' && <p className="muted">Pour le CAC 40, passe en euros ou importe une série en USD.</p>}
      <button className="btn" disabled={pending} onClick={() => load()}>{pending ? 'Chargement…' : 'Comparer les rendements'}</button>
    </>}
    {pending && <Skeleton label="Chargement de l’indice…" />}
    {error && <p role="alert">{error}</p>}
    {series && <>
      <p className="muted" style={{ overflowWrap: 'anywhere' }}>Source · {series.source}</p>
      {followPeriod ? <p className="muted">La comparaison suit la période du bilan.</p>
        : <div className="chips">{[30, 90, 365, 0].map(n => <button key={n} className="chip" aria-pressed={days === n}
          onClick={() => setDays(n)}>{n ? n + ' j' : 'Tout'}</button>)}</div>}
      {points ? <Chart key={days + ':' + curve[0].day} points={points} label={choices[symbol] || 'Indice importé'} />
        : <p>Il faut deux dates communes et un capital initial positif. Élargis la période ou importe une autre série.</p>}
    </>}
  </details>
}
