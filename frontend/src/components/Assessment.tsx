import type { Rates } from '../performance.ts'
import type { Stats, Performance } from '../contracts.ts'
import type { Holdings, Valuation } from '../marketTypes.ts'
import React, { useState } from 'react'
import { missingBalances } from '../dashboard.ts'
import { money, pct, signedPct, trend } from '../format.ts'
import { assessmentPeriods } from '../performance.ts'
import { HistoryGap, ReferenceRates, usePerformance } from './Performance.tsx'
import { AnnualRisk, Concentration, useHistoricalRisk } from './Risk.tsx'
import { InfoTip, Section, SegmentedControl, Skeleton } from './UI.tsx'
import Benchmark from './Benchmark.tsx'
import HoldingResults from './HoldingResults.tsx'

const date = (day: string) => day.split('-').reverse().join('/')
const duration = (n: number | null) => n + (n === 1 ? ' jour' : ' jours')

function ReviewChart({ result, stats }: {
  result: Performance, stats: Stats
}) {
  const [drawdown, setDrawdown] = useState(false)
  const [selected, select] = useState<number | null>(null)
  const { curve, twr } = result
  const last = curve.length - 1
  const index = selected ?? (drawdown && stats.trough ? curve.findIndex(p => p.day === stats.trough) : last)
  const values = drawdown ? stats.depths : curve.map(p => p.value / 100 - 1)
  const color = drawdown && stats.worst < 0 ? 'var(--down)' : 'var(--line-2)'
  const min = Math.min(...values), max = Math.max(...values)
  const times = curve.map(p => Date.parse(p.day))
  const x = (i: number) => 7 + 294 * (times[i] - times[0]) / (times[last] - times[0])
  const y = (v: number) => max === min ? 62 : 12 + 100 * (max - v) / (max - min)
  const point = (i: number) => x(i).toFixed(2) + ',' + y(values[i]).toFixed(2)
  let line = 'M' + point(0), gaps = ''
  for (let i = 1; i <= last; i++) {
    const gap = times[i] - times[i - 1] > 86400000
    if (gap) gaps += 'M' + point(i - 1) + 'L' + point(i)
    line += (gap ? 'M' : 'L') + point(i)
  }
  const reading = date(curve[index].day) + ' · ' + signedPct(values[index] * 100)
  function move(e: React.PointerEvent<SVGSVGElement>) {
    const point = new DOMPoint(e.clientX, e.clientY)
    const matrix = e.currentTarget.getScreenCTM()
    if (!matrix) return
    const pos = point.matrixTransform(matrix.inverse()).x
    const next = times.findIndex((_, i) => i === last || pos <= (x(i) + x(i + 1)) / 2)
    select(next)
  }
  function navigate(e: React.KeyboardEvent) {
    const next = ({ ArrowLeft: index - 1, ArrowDown: index - 1, ArrowRight: index + 1,
      ArrowUp: index + 1, Home: 0, End: last } as Record<string, number | undefined>)[e.key]
    if (typeof next !== 'number') return
    e.preventDefault()
    select(Math.min(last, Math.max(0, next)))
  }
  return <>
    <div className="review-switch" role="group" aria-label="Courbe affichée">
      <button aria-pressed={!drawdown} onClick={() => { setDrawdown(false); select(null) }}>
        Rendement cumulé<strong className={trend(twr)}>{signedPct(twr * 100)}</strong>
      </button>
      <button aria-pressed={drawdown} onClick={() => { setDrawdown(true); select(null) }}>
        Drawdown maximal<strong className={stats.worst < 0 ? 'down' : ''}>{pct(stats.worst)}</strong>
      </button>
    </div>
    <svg viewBox="0 0 380 125" className="review-chart" role="slider" tabIndex={0}
      aria-label={drawdown ? 'Baisse depuis le sommet' : 'Rendement depuis le premier relevé'}
      aria-valuemin={1} aria-valuemax={curve.length} aria-valuenow={index + 1} aria-valuetext={reading}
      onKeyDown={navigate} onPointerDown={move} onPointerMove={move}
      onPointerLeave={e => { if (e.pointerType === 'mouse') select(null) }}>
      {[...new Set([max, 0, min])].filter(v => !v || Math.abs(y(v) - y(0)) >= 17).map(v =>
        <g key={v}>
          <line x1="7" x2="301" y1={y(v)} y2={y(v)} stroke={v ? 'var(--border)' : 'var(--muted)'} strokeDasharray="3 4" />
          <text x="378" y={y(v) + 4} textAnchor="end" fill="var(--muted)" fontSize="13">{pct(v, 1)}</text>
        </g>)}
      {!gaps && <path d={line + 'L301,' + y(0) + 'L7,' + y(0) + 'Z'} fill={color} opacity=".1" />}
      <g fill="none" stroke={color} strokeWidth="2.4" strokeLinejoin="round" strokeLinecap="round">
        <path d={line} />
        {gaps && <path d={gaps} strokeDasharray="3 6" />}
      </g>
      <path d={'M' + x(index) + ' 4V120'} stroke="var(--muted)" />
      <circle cx={x(index)} cy={y(values[index])} r="5" stroke={color} strokeWidth="2.5" fill="var(--surface)" />
    </svg>
    <div className="review-reading">
      <span>{drawdown ? 'Écart au sommet' : 'Rendement'}</span><strong>{reading}</strong>
    </div>
  </>
}

function ValueChange({ result, currency }: {
  result: Performance, currency: string
}) {
  const { start, end, startValue, endValue, deposits, withdrawals, gain } = result
  const change = endValue - startValue
  return <details>
    <summary className="value-change"><span>Comprendre la variation</span><strong className="flat">{money(change, currency)}</strong></summary>
    <dl className="amounts">
      <div><dt>Valeur au {date(start)}</dt><dd>{money(startValue, currency)}</dd></div>
      <div><dt>Dépôts</dt><dd>{deposits > 0 && '+'}{money(deposits, currency)}</dd></div>
      <div><dt>Retraits</dt><dd>{money(-withdrawals || 0, currency)}</dd></div>
      <div><dt>Gain hors apports nets</dt><dd className={trend(gain)}>{gain > 0 && '+'}{money(gain, currency)}</dd></div>
      <div className="amount-total"><dt>Valeur au {date(end)}</dt><dd>{money(endValue, currency)}</dd></div>
    </dl>
    <p className="muted">Les mouvements du premier jour sont déjà compris dans la valeur de départ. Le gain inclut les dividendes encaissés sur la période.</p>
  </details>
}

function Observations({ result, currency, rates }: {
  result: Performance, currency: string,
  rates: Rates
}) {
  const risk = useHistoricalRisk(result.curve)
  const { stats } = risk
  if (!stats) return <p className="warning">Impossible de vérifier les valeurs de cette période.</p>
  return <>
    <p className="muted">{date(result.start)} – {date(result.end)} · {result.curve.length} relevés{result.rebuilt > 0 && ' · dont ' + result.rebuilt + (result.rebuilt === 1 ? ' reconstitué' : ' reconstitués')}</p>
    <HistoryGap result={result} />
    <ReviewChart key={result.start} result={result} stats={stats} />
    <dl className="review-metrics">
      <div><dt>Gain hors apports nets</dt><dd className={trend(result.gain)}>{money(result.gain, currency)}</dd></div>
      <div><dt>Repli au dernier relevé</dt><dd>{pct(stats.current)}</dd></div>
    </dl>
    <ValueChange result={result} currency={currency} />
    {stats.start ? <p>Pour {money(100, currency)} placés au sommet du <strong>{date(stats.start)}</strong>, il restait{' '}
      <strong>{money(100 * (1 + stats.worst), currency)}</strong> au creux du <strong>{date(stats.trough!)}</strong>.{' '}
      {stats.recovery ? <>Sommet retrouvé le {date(stats.recovery)}, {duration(stats.recoveryDays)} après le creux.</>
        : 'À la fin de la période, ce sommet n’a pas encore été retrouvé.'}</p>
      : <p>Aucune baisse observée entre les relevés de cette période.</p>}
    {stats.current != null && stats.current < 0 && <p>Le dernier relevé se situe {duration(stats.belowDays)} après le dernier sommet.{' '}
      {stats.rebound != null && <>Il faudrait une hausse de <strong>{pct(stats.rebound)}</strong> pour le retrouver.</>}</p>}
    {stats.missingDays > 0 && <p className="warning">{duration(stats.missingDays)} sans relevé. Les pointillés relient les dates connues. Une baisse intermédiaire a pu passer inaperçue.</p>}
    {result.corrected && <p className="muted">L’historique utilisable reprend après le dernier relevé modifié ou non vérifiable.</p>}
    <AnnualRisk {...risk} stats={stats} />
    <details>
      <summary>Rendement personnel annualisé</summary>
      <p>Le XIRR tient compte des montants et des dates des dépôts et retraits.
        {result.xirr == null ? ' Aucun taux unique vérifié sur cette période.' :
          <> Il s’élève à <strong>{pct(result.xirr)}</strong> par an.</>}</p>
      <p className="muted">Sur une courte durée, l’annualisation peut amplifier fortement une variation. Elle ne prédit pas le rendement futur.</p>
    </details>
    <ReferenceRates rates={rates} result={result} currency={currency} />
    <Benchmark curve={result.curve} currency={currency} followPeriod />
  </>
}

function HistoryReview({ items, data, capture, onCash, onPositions }: {
  items: Valuation[], data: Holdings,
  capture: React.ReactNode, onCash: () => void,
  onPositions: () => void
}) {
  const [days, setDays] = useState(0)
  const periods = assessmentPeriods(items, data)
  const { result, rates, loading, retry } = usePerformance(items, data, days)
  const noBalance = !data.cash.length || missingBalances(data).length > 0
  const undated = data.items.some(p => !p.purchase_date)
  return <>
    {periods.length > 1 && <SegmentedControl options={periods} value={days}
      onChange={setDays} label="Période du bilan" className="review-periods" />}
    {loading ? <Skeleton label="Chargement des taux de change…" /> : !result.curve ? <>
      <p>{result.reason}</p>
      {noBalance ? <button className="btn" onClick={onCash}>Ouvrir les liquidités</button>
        : undated ? <button className="btn" onClick={onPositions}>Vérifier mes positions</button>
        : result.missing ? <button className="btn" onClick={retry}>Réessayer le change</button> : capture}
    </> : <>
      <Observations result={result} rates={rates} currency={data.currency} />
      <details>
        <summary>Mettre à jour le relevé</summary>
        <p className="muted">Un relevé par jour UTC. Actualise celui du jour après une opération.</p>
        {capture}
      </details>
    </>}
  </>
}

export default function Assessment({ reconstruction, data, items, capture, status, onCash, onPositions }: {
  reconstruction: React.ReactNode, data: Holdings,
  items: Valuation[] | null, capture: React.ReactNode,
  status: React.ReactNode, onCash: () => void,
  onPositions: () => void
}) {
  const empty = !data.items.length && !data.cash.length
  return <>
    <Section className="review" title="Rendement et risque" actions={<InfoTip title="Comprendre le bilan">
      <p>Le rendement cumulé (TWR) neutralise les dépôts et les retraits. Le calcul inclut les liquidités et suppose les dépôts en début de journée et les retraits en fin de journée.</p>
      <p>Le drawdown maximal est la plus forte baisse observée entre un sommet et un creux ultérieur. Il ne fixe aucune limite aux pertes futures.</p>
      <p>Choisis un indicateur pour afficher sa courbe. Touche le tracé ou utilise les flèches pour lire chaque relevé. La période se termine au dernier relevé disponible.</p>
    </InfoTip>}>
      {empty ? <>
        <p>Commence par ajouter tes titres ou tes liquidités. Deux relevés complets à des dates différentes permettront de mesurer le rendement et la plus forte baisse.</p>
        <div className="chips"><button className="btn" onClick={onPositions}>Ajouter ou importer des titres</button>
          <button className="btn" onClick={onCash}>Saisir le solde initial</button></div>
      </> : items ? <HistoryReview items={items} data={data} capture={capture} onCash={onCash} onPositions={onPositions} /> : status}
      {reconstruction}
    </Section>
    <HoldingResults data={data} />
    <Concentration data={data} standalone />
  </>
}
