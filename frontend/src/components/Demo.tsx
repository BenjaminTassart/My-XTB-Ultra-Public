import type { PriceHistory } from '../marketTypes.ts'
import React, { useMemo, useState } from 'react'
import { market, crossings } from '../demo.ts'
import { money, pct } from '../format.js'
import Backtest from './Backtest.jsx'
import ProbabilityCone from './ProbabilityCone.jsx'
import Quantitative from './Quantitative.jsx'

function Detail({ row }: { row: ReturnType<typeof market>[number] }) {
  const [level, setLevel] = useState(String(Math.round(row.last)))
  const dates = crossings(row.points, Number(level))
  const values = row.points.map(p => p[4])
  const low = Math.min(...values), span = Math.max(...values) - low || 1
  const history: PriceHistory = { symbol: row.name, points: row.points, source: 'demo', stale: false }
  return <section className="card pad">
    <h2>{row.name}</h2>
    <strong>{money(row.last, 'EUR')}</strong>
    <svg className="chart" viewBox="0 0 320 110" role="img" aria-label="Clôtures simulées en euros">
      <polyline fill="none" stroke="var(--line-2)" strokeWidth="2"
        points={values.map((v, i) => (2 + 316 * i / (values.length - 1)) + ',' + (104 - 98 * (v - low) / span)).join(' ')} />
    </svg>
    <p>{row.points[0][0]} – {row.points.at(-1)![0]}</p>
    <label>Seuil de hausse fictif (€)<input type="number" className="input" step="any" min="0"
      value={level} onChange={e => setLevel(e.target.value)} /></label>
    <p role="status">{dates ? dates.length + ' franchissement(s) observé(s)' +
      (dates.length ? ' · dernier le ' + dates.at(-1) : '') : 'Saisis un seuil positif.'}</p>
    <Quantitative history={history} />
    <ProbabilityCone history={history} source="Simulation" currency="EUR" />
    <Backtest history={history} source="Simulation" currency="EUR" />
  </section>
}

export default function Demo() {
  const [scenario, setScenario] = useState<Parameters<typeof market>[0]>('up')
  const [index, setIndex] = useState(0)
  const rows = useMemo(() => market(scenario), [scenario])
  const ranked = [...rows].sort((a, b) => (b.momentum ?? 0) - (a.momentum ?? 0))
  return <main className="demo-page">
    <a className="btn" href="/">Quitter la démo</a>
    <h1>Données simulées</h1>
    <p>Portefeuille fictif en euros. Les essais restent sur cet écran. Aucune notification envoyée.</p>
    <label>Scénario<select className="input" value={scenario} onChange={e => setScenario(e.target.value as typeof scenario)}>
      <option value="up">Hausse</option><option value="down">Baisse</option>
      <option value="volatile">Forte volatilité</option><option value="gap">Historique incomplet</option>
      <option value="outage">Panne du fournisseur</option>
    </select></label>
    {!rows.length ? <p role="alert">Panne simulée. Change de scénario pour retrouver les cours.</p> : <>
      {scenario === 'gap' && <p className="warning">20 séances absentes. Les franchissements intermédiaires sont inconnus.</p>}
      <section className="card pad">
        <h2>Portefeuille · {money(rows.reduce((sum, r) => sum + r.value, 0), 'EUR')}</h2>
        <p>Classement par variation sur 21 séances</p>
        {ranked.map(r => <button key={r.name} className="row" aria-pressed={rows[index] === r}
          onClick={() => setIndex(rows.indexOf(r))}>
          <span className="row-main">{r.name}<small className="row-sub">{r.units} parts · {money(r.value, 'EUR')}</small></span>
          <strong>{pct(r.momentum)}</strong>
        </button>)}
      </section>
      <Detail key={scenario + index} row={rows[index]} />
    </>}
  </main>
}
