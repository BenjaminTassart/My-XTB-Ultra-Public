import type { IChartApi, ISeriesApi, MouseEventParams } from 'lightweight-charts'
import type { PriceAlert } from '../chartAlerts.ts'
import type { ChartControl } from '../contracts.ts'
import type { Candle, ChartRow, Marker } from '../marketTypes.ts'
import React, { useEffect, useRef, useState } from 'react'
import { candleData, groupEvents, lineData, zoomRange } from '../chartData.ts'
import { num, quantity } from '../format.ts'
import ChartAlerts from './ChartAlerts.tsx'

const labels = { BUY: 'Achat', SELL: 'Vente', DIVIDEND: 'Dividende' }

export default function InteractiveChart({ rows, points, markers, candles, showSma, showRsi,
  symbol, currency, native, factor, alerts, allowAlerts, hover, setHover, navigate, price, onFailure }: {
  rows: ChartRow[], points: Candle[],
  markers: Marker[], candles: boolean,
  showSma: boolean, showRsi: boolean,
  symbol: string, currency: string,
  native: string, factor: number,
  alerts?: PriceAlert[], allowAlerts: boolean,
  hover: number | null, setHover: (index: number | null) => void,
  navigate: (event: React.KeyboardEvent) => void, price: (value: number) => string,
  onFailure: () => void
}) {
  const frame = useRef<HTMLDivElement>(null)
  const [controller, setController] = useState<ChartControl | null>(null)
  const mount = useRef<HTMLDivElement>(null)
  const active = useRef<ChartControl | null>(null)
  const keyboard = useRef(true)
  const [ready, setReady] = useState(false)
  const [volumes, toggleVolumes] = useState(true)
  const [journal, toggleJournal] = useState(true)
  const [exportError, setExportError] = useState(false)
  const hasVolume = rows.some(r => r.volume != null)
  const volumePane = hasVolume && volumes
  const events = React.useMemo(() => groupEvents(rows, points, markers), [rows, points, markers])
  const selected = rows[hover ?? rows.length - 1]
  const n = rows.length

  useEffect(() => {
    let disposed = false
    let chart: IChartApi, observer: MutationObserver
    const node = mount.current!
    setReady(false)
    async function render() {
      const lib = await import('lightweight-charts')
      if (disposed) return
      const color = (key: string) => getComputedStyle(node).getPropertyValue('--' + key).trim()
      const theme = () => ({
        layout: { background: { type: lib.ColorType.Solid, color: color('surface') },
          textColor: color('muted'), attributionLogo: true },
        grid: { horzLines: { color: color('border') }, vertLines: { visible: false } },
      })
      chart = lib.createChart(node, {
        ...theme(), autoSize: true, localization: { locale: 'fr-FR' },
        timeScale: { minBarSpacing: 0.05, fixLeftEdge: true, fixRightEdge: true },
        handleScroll: { vertTouchDrag: false }, crosshair: { mode: lib.CrosshairMode.Normal },
      })
      const priceFormat = { type: 'custom' as const, minMove: 1e-8, formatter: price }
      const main = chart.addSeries(candles ? lib.CandlestickSeries : lib.LineSeries,
        { priceFormat, priceLineVisible: false, lineWidth: 2 })
      main.setData(candles ? candleData(rows) : lineData(rows, 'c'))
      const averages: [ISeriesApi<'Line'>, string][] = []
      if (showSma) {
        for (const [key, token] of [['s50', 'line-1'], ['s200', 'line-2']] as const) {
          if (!rows.some(row => row[key] != null)) continue
          const line = chart.addSeries(lib.LineSeries, { priceFormat, lineWidth: 1, priceLineVisible: false, lastValueVisible: false })
          line.setData(lineData(rows, key))
          averages.push([line, token])
        }
      }
      const bars = volumePane && chart.addSeries(lib.HistogramSeries,
        { priceFormat: { type: 'volume' }, priceLineVisible: false, lastValueVisible: false }, 1)
      if (bars) bars.setData(lineData(rows, 'volume'))
      const rsi = showRsi && chart.addSeries(lib.LineSeries,
        { title: 'RSI 14', lineWidth: 1, priceLineVisible: false }, bars ? 2 : 1)
      if (rsi) {
        rsi.setData(lineData(rows, 'rsi'))
        for (const level of [30, 70]) rsi.createPriceLine({ price: level, color: '#888', lineWidth: 1 })
      }
      chart.panes()[0].setStretchFactor(3)
      const plugin = journal && lib.createSeriesMarkers(main, [])
      function applyColors() {
        chart.applyOptions(theme())
        const up = color('up'), down = color('down')
        main.applyOptions(candles
          ? { upColor: up, downColor: down, wickUpColor: up, wickDownColor: down, borderVisible: false }
          : { color: rows.at(-1)!.c >= rows[0].c ? up : down })
        for (const [line, token] of averages) line.applyOptions({ color: color(token) })
        if (bars) bars.applyOptions({ color: color('line-2') })
        if (rsi) rsi.applyOptions({ color: color('text') })
        if (plugin) plugin.setMarkers(events.flatMap((list, i) =>
          [...new Set(list.map(e => e.kind))].map(kind => ({
            time: rows[i].date, position: kind === 'SELL' ? 'aboveBar' : 'belowBar',
            shape: kind === 'BUY' ? 'arrowUp' : kind === 'SELL' ? 'arrowDown' : 'circle',
            color: kind === 'BUY' ? up : kind === 'SELL' ? down : color('line-1'),
          }))))
      }
      applyColors()
      observer = new MutationObserver(applyColors)
      observer.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })
      const scale = chart.timeScale()
      scale.fitContent()
      const controller: ChartControl = { chart, main, scale, pointer: null, disposed: false }
      active.current = controller
      setController(controller)
      function selectPoint(e: MouseEventParams) {
        if (disposed) return
        const index = e.logical
        controller.pointer = index != null && Number.isInteger(index) && rows[index] ? index : null
        setHover(controller.pointer)
      }
      chart.subscribeClick(selectPoint)
      chart.subscribeCrosshairMove(e => {
        if (!keyboard.current && e.sourceEvent && e.logical != null) selectPoint(e)
      })
      setReady(true)
    }
    render().catch(() => { if (!disposed) onFailure() })
    return () => {
      disposed = true
      observer?.disconnect()
      if (active.current) active.current.disposed = true
      active.current = null
      chart?.remove()
    }
    // Le format de prix est recalculé avec la série et les options du graphique.
  }, [rows, candles, showSma, showRsi, volumePane, events, journal])

  useEffect(() => {
    const c = active.current
    if (!ready || !c || c.pointer === hover) return
    c.pointer = null
    if (hover == null) {
      c.chart.clearCrosshairPosition()
      return
    }
    const range = c.scale.getVisibleLogicalRange()
    if (range && (hover < range.from || hover > range.to)) {
      const half = (range.to - range.from) / 2
      c.scale.setVisibleLogicalRange(zoomRange({ from: hover - half, to: hover + half }, n, 1))
    }
    c.chart.setCrosshairPosition(selected.c, selected.date, c.main)
  }, [hover, selected, ready, n])

  function zoom(factor: number) {
    const scale = active.current?.scale
    const range = scale?.getVisibleLogicalRange()
    if (scale && range) scale.setVisibleLogicalRange(zoomRange(range, n, factor))
  }

  function download() {
    try {
      const a = document.createElement('a')
      a.href = active.current!.chart.takeScreenshot(true, false).toDataURL('image/png')
      a.download = symbol + '-' + rows.at(-1)!.date + '.png'
      a.click()
    } catch { setExportError(true) }
  }

  return <section className="interactive-chart">
    <div className="chips">
      <button className="chip" aria-label="Zoom arrière" disabled={!ready} onClick={() => zoom(1.6)}>−</button>
      <button className="chip" aria-label="Zoom avant" disabled={!ready} onClick={() => zoom(0.625)}>+</button>
      <button className="chip" disabled={!ready} onClick={() => active.current?.scale.fitContent()}>Recadrer</button>
      <button className="chip" disabled={!ready} onClick={download}>PNG</button>
    </div>
    {!ready && <p role="status">Chargement du graphique interactif…</p>}
    <div className="chart-frame" ref={frame}>
    <div className="interactive-plot" ref={mount} style={{ height: 260 + (volumePane ? 84 : 0) + (showRsi ? 90 : 0) }}
      role="slider" tabIndex={0} aria-label={'Graphique interactif de ' + symbol}
      aria-valuemin={1} aria-valuemax={n} aria-valuenow={(hover ?? n - 1) + 1}
      aria-valuetext={selected.date + ' · ' + price(selected.c)}
      onPointerDownCapture={() => { keyboard.current = false }}
      onPointerMoveCapture={e => { if (e.movementX || e.movementY) keyboard.current = false }}
      onKeyDown={e => { keyboard.current = true; navigate(e) }} />
    </div>
    <div className="session-detail" role="status">
      <strong>{selected.begin !== selected.date && selected.begin + ' – '}{selected.date} · {currency}</strong>
      <div>O {price(selected.o)} · H {price(selected.h)} · B {price(selected.l)} · C {price(selected.c)}</div>
      {showSma && <div>MM50 {selected.s50 == null ? '—' : price(selected.s50)} · MM200 {selected.s200 == null ? '—' : price(selected.s200)}</div>}
      {showRsi && <div>RSI 14 · {num(selected.rsi, 1)}</div>}
      {volumes && <div>Volume · {quantity(selected.volume)}</div>}
      {journal && events[hover ?? n - 1].map((e, i) => <div key={i}>{labels[e.kind]} · {e.day}</div>)}
    </div>
    <div className="chips">
      <button className="chip" disabled={!hasVolume} aria-pressed={volumes && hasVolume} onClick={() => toggleVolumes(v => !v)}>Volumes</button>
      <button className="chip" disabled={!markers} aria-pressed={journal && !!markers} onClick={() => toggleJournal(v => !v)}>Journal</button>
    </div>
    {journal && markers && <small className="muted">↑ Achat · ↓ Vente · ● Dividende · dates cotées uniquement</small>}
    <ChartAlerts controller={controller} frame={frame} selected={selected} symbol={symbol}
      currency={currency} native={native} factor={factor} alerts={alerts} allowAlerts={allowAlerts} />
    {volumes && rows.some(r => r.volume == null) && <p className="muted">Volume indisponible sur certaines périodes.</p>}
    {exportError && <p role="alert">Export PNG indisponible.</p>}
    <p className="muted">TradingView Lightweight Charts™ · Copyright (с) 2025 <a href="https://www.tradingview.com/" target="_blank" rel="noreferrer">TradingView, Inc.</a>
      {' · '}<a href="/lightweight-charts-license.txt" target="_blank" rel="noreferrer">Apache 2.0</a>
      {' · '}<a href="/fancy-canvas-license.txt" target="_blank" rel="noreferrer">Fancy Canvas MIT</a></p>
  </section>
}
