import type { ChartRow } from '../marketTypes.ts'
import type { ApiError } from '../api.ts'
import type { PriceAlert } from '../chartAlerts.ts'
import type { PriceHistory, Marker } from '../marketTypes.ts'
import React, { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api.ts'
import { num, signedPct } from '../format.ts'
import { InfoTip, SegmentedControl, Skeleton } from './UI.tsx'
import { dailyIndicators, priceWindow, windows } from '../historyWindow.ts'
import Icon from './Icon.tsx'
import Quantitative from './Quantitative.tsx'
import Backtest from './Backtest.tsx'
import ProbabilityCone from './ProbabilityCone.tsx'
import InteractiveChart from './InteractiveChart.tsx'
import { path } from '../chartPath.ts'
import { alertState, priceAlerts } from '../chartAlerts.ts'

const sources: Record<string, string> = { fmp: 'FMP', twelvedata: 'Twelve Data', alphavantage: 'Alpha Vantage' }
const W = 360, PH = 160, RH = 64, L = 6, T = 10, B = 22
const COLORS = { sma50: 'var(--line-1)', sma200: 'var(--line-2)' }

const fmtDate = (d: string, long?: boolean) =>
  new Date(d + 'T00:00:00').toLocaleDateString('fr-FR',
    long ? { day: '2-digit', month: 'short', year: 'numeric' } : { day: '2-digit', month: 'short', year: '2-digit' })

export default function PriceChart({ symbol, factor, currency, shownCurrency, markers, alerts, allowAlerts, onHistory }: {
  symbol: string, factor: number,
  currency: string, shownCurrency: string | null,
  markers?: Marker[], alerts?: PriceAlert[],
  allowAlerts: boolean, onHistory: (history: PriceHistory) => void
}) {
  const [interactive, setInteractive] = useState(false)
  const [failed, setFailed] = useState(false)
  const [attempt, retry] = useState(0)
  const [hist, setHist] = useState<PriceHistory | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  const [range, setRange] = useState('3M')
  const [candles, setCandles] = useState(false)
  const [showSma, setShowSma] = useState(false)
  const [showRsi, setShowRsi] = useState(false)
  const [hover, setHover] = useState<number | null>(null)
  const ref = useRef<SVGSVGElement>(null)

  useEffect(() => {
    let alive = true
    setHist(null); setError(null); setHover(null)
    api.history(symbol).then((d) => {
      if (!alive) return
      const options = windows(d.points)
      const preferred = d.source === 'alphavantage' ? 'Tout' : '3M'
      setRange(options.find(r => r.id === preferred)?.id || options.at(-1)?.id || preferred)
      setHist(d)
      onHistory?.(d)
    }).catch((e) => alive && setError(e))
    return () => { alive = false }
  }, [symbol, attempt, onHistory])

  const ranges = useMemo(() => hist ? windows(hist.points) : [], [hist])
  const indicators = useMemo(() => hist ? dailyIndicators(hist.points) : null, [hist])
  const view = useMemo(() => {
    const selection = ranges.find(r => r.id === range)
    return hist && indicators && selection && priceWindow(hist.points, selection, factor, indicators)
  }, [hist, ranges, range, factor, indicators])
  const rows = view?.rows

  if (error) return <div className="banner" role="alert">{error.message}<button className="link" onClick={() => retry(n => n + 1)}>Réessayer</button></div>
  if (!hist) return <Skeleton label="Chargement du graphique…" />
  if (!view || !rows || rows.length < 2) return <div className="banner">Historique insuffisant pour ce titre.</div>

  const n = rows.length
  const vals: number[] = []
  rows.forEach((r) => {
    if (candles) vals.push(r.h, r.l); else vals.push(r.c)
    if (showSma) { if (r.s50 != null) vals.push(r.s50); if (r.s200 != null) vals.push(r.s200) }
  })
  let min = Math.min(...vals), max = Math.max(...vals)
  const pad = (max - min || 1) * 0.06
  min -= pad; max += pad
  // La précision suit la graduation pour distinguer aussi les cours sous le centime.
  const interval = (max - min) / 3
  const digits = Math.max(2, 1 - Math.floor(Math.log10(interval)))
  const price = (v: number) => digits > 9 || Math.abs(v) >= 1e9
    ? v.toExponential(3).replace('.', ',') : num(v, digits)
  const ticks = [0, 1, 2, 3].map(k => price(min + interval * k))
  const R = Math.max(44, 8 + 7 * Math.max(...ticks.map(label => label.length)))
  const step = (W - L - R) / n
  const x = (i: number) => L + (i + 0.5) * step
  const y = (v: number) => T + (1 - (v - min) / (max - min)) * (PH - T - B)
  const y2 = (v: number) => 4 + (1 - v / 100) * (RH - 8)

  const { first, last, high, low, count, firstDate, weekly } = view
  const level = high > low ? (last - low) * 100 / (high - low) : 50
  const trendColor = last >= first ? 'var(--up)' : 'var(--down)'
  const line = path(rows, x, y, 'c')
  const area = `${line}L${x(n - 1).toFixed(1)},${PH - B}L${x(0).toFixed(1)},${PH - B}Z`
  const labelIdx = n === 2 ? [0, 1] : [0, Math.floor((n - 1) / 2), n - 1]
  const longRange = range === '1A' || weekly || firstDate.slice(0, 4) !== rows.at(-1)!.date.slice(0, 4)

  function onMove(e: React.PointerEvent<SVGSVGElement>) {
    const box = ref.current!.getBoundingClientRect()
    const px = ((e.clientX - box.left) / box.width) * W
    setHover(Math.max(0, Math.min(n - 1, Math.round((px - L) / step - 0.5))))
  }

  function leave(e: React.PointerEvent<SVGSVGElement>) {
    // Le doigt quitte l’écran dès la fin de l’appui. Garder la séance sélectionnée.
    if (e.pointerType !== 'touch') setHover(null)
  }

  function navigate(e: React.KeyboardEvent) {
    const current = hover ?? n - 1
    const index = { ArrowLeft: current - 1, ArrowRight: current + 1, Home: 0, End: n - 1 }[e.key]
    if (typeof index !== 'number') return
    e.preventDefault()
    setHover(Math.max(0, Math.min(n - 1, index)))
  }

  const h = hover != null ? rows[hover] : null
  const current = hover ?? n - 1
  const dateLabel = (row: ChartRow) => row.begin === row.date ? fmtDate(row.date, true)
    : fmtDate(row.begin, true) + ' – ' + fmtDate(row.date, true)

  return (
    <div className="chart-section">
      <div className="chart-info">
        {h ? (
          <>
            <span className="muted">{dateLabel(h)}</span>{' '}
            {candles
              ? <span>O {price(h.o)} · H {price(h.h)} · B {price(h.l)} · C <b>{price(h.c)}</b></span>
              : <b>{price(h.c)}</b>}
            {showRsi && h.rsi != null && <span className="muted"> · RSI {num(h.rsi, 0)}</span>}
          </>
        ) : (
          <>
            <b>{price(last)}</b>{' '}
            <span className={last >= first ? 'up' : 'down'}>{signedPct(((last / first) - 1) * 100)}</span>
            <span className="muted"> sur la période</span>
          </>
        )}
      </div>

      {failed && <p role="alert" className="warning">Vue interactive indisponible. Le graphique classique reste accessible.</p>}
      {interactive ? <InteractiveChart rows={rows} points={hist.points} markers={markers ?? []}
        alerts={alerts} allowAlerts={allowAlerts} native={currency} factor={factor}
        candles={candles} showSma={showSma} showRsi={showRsi} symbol={symbol} currency={shownCurrency || currency}
        hover={hover} setHover={setHover} price={price} navigate={navigate}
        onFailure={() => { setInteractive(false); setFailed(true) }} /> : <>
      <svg ref={ref} viewBox={`0 0 ${W} ${PH}`} className="chart" role="slider" tabIndex={0}
           aria-valuemin={1} aria-valuemax={n} aria-valuenow={(hover ?? n - 1) + 1}
           aria-valuetext={dateLabel(h || rows[n - 1]) + ' · ' + price(h?.c ?? last)}
           onKeyDown={navigate} onBlur={e => { if (!e.relatedTarget?.closest('.session-nav')) setHover(null) }}
           aria-label={`Graphique du cours de ${symbol}`} onPointerDown={onMove} onPointerMove={onMove} onPointerLeave={leave} onPointerCancel={() => setHover(null)}>
        {ticks.map((label, k) => (
          <g key={k}>
            <line x1={L} x2={W - R} y1={y(min + k * interval)} y2={y(min + k * interval)} className="grid-line" />
            <text x={W - 3} textAnchor="end" y={y(min + k * interval) + 4} className="axis">{label}</text>
          </g>
        ))}
        {labelIdx.map((i, k) => (
          <text key={k} x={k === 0 ? L : k === labelIdx.length - 1 ? W - R : (L + W - R) / 2} y={PH - 6} className="axis" textAnchor={k === 0 ? 'start' : k === labelIdx.length - 1 ? 'end' : 'middle'}>
            {fmtDate(rows[i].date, longRange)}
          </text>
        ))}
        {!candles && <path d={area} fill={trendColor} opacity="0.08" />}
        {!candles && <path d={line} fill="none" stroke={trendColor} strokeWidth="1.8" strokeLinejoin="round" />}
        {candles && rows.map((r, i) => {
          const up = r.c >= r.o
          const col = up ? 'var(--up)' : 'var(--down)'
          const bw = Math.max(1.2, step * 0.62)
          return (
            <g key={i}>
              <line x1={x(i)} x2={x(i)} y1={y(r.h)} y2={y(r.l)} stroke={col} strokeWidth="1" />
              <rect x={x(i) - bw / 2} y={Math.min(y(r.o), y(r.c))} width={bw}
                    height={Math.max(1, Math.abs(y(r.o) - y(r.c)))} fill={col} />
            </g>
          )
        })}
        {showSma && <path d={path(rows, x, y, 's50')} fill="none" stroke={COLORS.sma50} strokeWidth="1.3" />}
        {showSma && <path d={path(rows, x, y, 's200')} fill="none" stroke={COLORS.sma200} strokeWidth="1.3" />}
        {priceAlerts(alerts, currency).map((a, i) => {
          const value = a.threshold * factor
          if (value < min || value > max) return null
          const state = alertState(a)
          return <line key={a.id || i} x1={L} x2={W - R} y1={y(value)} y2={y(value)}
            className={'alert-line ' + state} />
        })}
        {h && <line x1={x(hover!)} x2={x(hover!)} y1={T} y2={PH - B} className="cross" />}
        {!candles && <circle cx={x(current)} cy={y(rows[current].c)} r={h ? 3.6 : 2.8}
          fill={h ? 'var(--text)' : trendColor} stroke="var(--surface)" strokeWidth="1.2" />}
      </svg>

      {showRsi && (
        <svg viewBox={`0 0 ${W} ${RH}`} className="chart rsi" role="img" aria-label="RSI 14 périodes"
             onPointerDown={onMove} onPointerMove={onMove} onPointerLeave={leave} onPointerCancel={() => setHover(null)}>
          {[30, 70].map((v) => (
            <g key={v}>
              <line x1={L} x2={W - R} y1={y2(v)} y2={y2(v)} className="grid-line dashed" />
              <text x={W - R + 6} y={y2(v) + 4} className="axis">{v}</text>
            </g>
          ))}
          <path d={path(rows, x, y2, 'rsi')} fill="none" stroke="var(--text)" strokeWidth="1.3" />
          {h && <line x1={x(hover!)} x2={x(hover!)} y1={4} y2={RH - 4} className="cross" />}
        </svg>
      )}

      </>}
      <button type="button" className="chip chart-mode" aria-pressed={interactive}
        onClick={() => { setInteractive(!interactive); setHover(null); setFailed(false) }}>
        {interactive ? 'Revenir au graphique classique' : 'Graphique interactif'}
      </button>
      <SegmentedControl label="Période" className="periods" value={range}
        options={ranges.map(r => [r.id, r.id])} onChange={value => { setRange(value); setHover(null) }} />
      <div className="session-nav">
        <button type="button" className="icon-btn" aria-label={weekly ? 'Semaine précédente' : 'Séance précédente'}
          disabled={current === 0} onClick={() => setHover(current - 1)}><Icon name="arrow" /></button>
        <button type="button" className="session-value" aria-live="polite" aria-atomic="true"
          aria-label={h ? 'Revenir à la variation sur la période' : 'Afficher la dernière clôture'}
          onClick={() => setHover(h ? null : n - 1)}>
          <span>{h ? dateLabel(h) : count + ' séances'}</span>
          <strong>{h ? 'Clôture · ' + price(h.c) : fmtDate(firstDate, false) + ' – ' + fmtDate(rows.at(-1)!.date, false)}</strong>
        </button>
        <button type="button" className="icon-btn" aria-label={weekly ? 'Semaine suivante' : 'Séance suivante'}
          disabled={current === n - 1} onClick={() => setHover(current + 1)}><Icon name="arrow" /></button>
      </div>
      <div className="price-band" aria-label="Fourchette de la période">
        <div><small>Plus bas</small><strong>{price(low)}</strong></div>
        <div><small>Plus haut</small><strong>{price(high)}</strong></div>
        <div className="band-track" aria-hidden="true"><i style={{ left: level + '%' }} /></div>
        <small>Dernière clôture · {price(last)}</small>
      </div>
      <div className="chart-controls">
        <details>
          <summary>Options du graphique</summary>
          <div className="chips">
            <button className="chip" aria-pressed={candles} onClick={() => setCandles(!candles)}>Chandeliers</button>
            <button className="chip" disabled={hist.points.length < 50} aria-pressed={showSma} onClick={() => setShowSma(!showSma)}>
              Moyennes mobiles <span style={{ color: COLORS.sma50 }}>50</span> {hist.points.length >= 200 && <span style={{ color: COLORS.sma200 }}>/ 200</span>}
            </button>
            <button className="chip" disabled={hist.points.length < 15} aria-pressed={showRsi} onClick={() => setShowRsi(!showRsi)}>RSI 14</button>
          </div>
          {hist.points.length < 50 && <small className="muted">Les moyennes mobiles nécessitent 50 ou 200 séances. Le RSI en nécessite 15.</small>}
        </details>
        <InfoTip title="Source et période du graphique">
          <p>Dernière séance du graphique · {hist.points.at(-1)![0]} · {sources[hist.source] || 'Source inconnue'}</p>
          {hist.source === 'alphavantage' && <p>{hist.points.length} séances · cours non ajustés des divisions et dividendes.</p>}
          {hist.source === 'twelvedata' && <p>Historique quotidien fourni par Twelve Data, jusqu’à 5 ans.</p>}
          <p>Cours journaliers{factor !== 1 ? ', convertis au taux du jour' : ''}.
            {weekly ? ' Chaque point représente la fin d’une semaine civile de cotation.' : ''}</p>
          <p>La variation compare la première et la dernière clôture disponibles sur la période. La fourchette inclut les extrêmes de toutes les séances affichées.</p>
        </InfoTip>
      </div>
      {hist.stale && <p className="warning">Historique en cache. Le fournisseur est momentanément indisponible.</p>}
      <Quantitative history={hist} />
      <ProbabilityCone history={hist} currency={currency} source={sources[hist.source]} />
      <Backtest history={hist} currency={currency} source={sources[hist.source]} />
    </div>
  )
}
