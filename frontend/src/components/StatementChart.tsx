import type { FinancialStatement } from '../marketTypes.ts'
import React, { useState } from 'react'
import { compactMoney, money, num } from '../format.ts'
import { series } from '../statements.ts'

const labels = {
  revenue: 'Chiffre d’affaires',
  netIncome: 'Résultat net',
  margin: 'Marge nette',
  eps: 'Bénéfice dilué par action',
}

const shortDate = (value: string) => value.slice(5, 7) + '/' + value.slice(0, 4)

export default function StatementChart({ rows, period, monthPrecision = false }: {
  rows: FinancialStatement[], period: string,
  monthPrecision?: boolean
}) {
  const date = monthPrecision ? shortDate : (value: string) => value.split('-').reverse().join('/')
  const [key, choose] = useState('revenue')
  const [selected, select] = useState<string | null>(null)
  const charts = (Object.keys(labels) as (keyof typeof labels)[]).flatMap(id => {
    const plot = series(rows, id)
    return plot ? [{ id, ...plot }] : []
  })
  const chart = charts.find(c => c.id === key) || charts[0]
  if (!chart) return null
  const { points, zero, id, currency } = chart
  const current = points.find(p => p.date === selected && p.value != null) ||
    points.findLast(p => p.value != null)
  if (!current) return null
  const format = (v: number | null, full = false) => {
    if (v == null) return 'Non disponible'
    if (id === 'margin') return num(v) + ' %'
    if (id === 'eps') return money(v, currency, 4)
    return full ? money(v, currency) : compactMoney(v, currency)
  }
  function navigate(event: React.KeyboardEvent, index: number) {
    const valid = points.map((p, i) => p.value == null ? null : i).filter(i => i != null)
    const next = ({ ArrowLeft: valid[valid.indexOf(index) - 1], ArrowRight: valid[valid.indexOf(index) + 1],
      Home: valid[0], End: valid.at(-1) } as Record<string, number | undefined>)[event.key]
    if (next == null) return
    event.preventDefault()
    select(points[next].date)
    const target = event.currentTarget.parentElement?.children[next]
    if (target instanceof HTMLElement) target.focus()
  }
  return <section className="card pad statement-chart" aria-label="Évolution des résultats">
    <select aria-label="Mesure affichée" value={id} onChange={event => {
      choose(event.target.value)
      select(null)
    }}>
      {charts.map(c => <option value={c.id} key={c.id}>{labels[c.id]}</option>)}
    </select>
    <div className="statement-value" aria-live="polite" aria-atomic="true">
      <strong title={format(current.value, true)}>{format(current.value)}</strong>
      <small className="muted">{period === 'annual' ? 'Exercice' : 'Trimestre'} clos {monthPrecision ? 'en' : 'le'} {date(current.date)}</small>
    </div>
    <div className="statement-bars" role="group" aria-label={labels[id] + ' par période'}
      style={{ '--zero': zero + '%' } as React.CSSProperties}>
      {points.map((point, index) => {
        const label = date(point.date) + ' · ' + format(point.value, true)
        const active = point.date === current.date
        return <button type="button" key={point.date} aria-label={label} title={label} disabled={point.value == null}
          aria-pressed={active} tabIndex={active ? 0 : -1} onClick={() => select(point.date)}
          onKeyDown={event => navigate(event, index)}>
          {point.value == null ? <span>—</span> : <i className={point.value < 0 ? 'loss' : point.value === 0 ? 'zero' : ''}
            style={{ top: point.top + '%', height: point.height + '%' }} />}
        </button>
      })}
    </div>
    <div className="head-row muted"><span>{shortDate(points[0].date)}</span><span>{shortDate(points.at(-1)!.date)}</span></div>
    <small className="muted">{id === 'margin' ? 'En % du chiffre d’affaires' : 'Montants publiés en ' + currency}
      {points.some(p => p.value == null) && ' · tiret pour une donnée absente ou non comparable'}.</small>
  </section>
}
