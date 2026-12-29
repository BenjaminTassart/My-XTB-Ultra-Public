export type QuoteMetadata = {
  market_time?: string | null, freshness?: string, quote_stale?: boolean, stale?: boolean, quote_source?: string
}
type Props = { data: QuoteMetadata, fx?: { rate: number, note?: string, stale?: boolean }, compact?: boolean }

import React, { useEffect, useState } from 'react'

const sources: Record<string, string> = { fmp: 'FMP', alphavantage: 'Alpha Vantage', twelvedata: 'Twelve Data' }

export default function QuoteInfo({ data, fx, compact = false }: Props) {
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    const refresh = () => setNow(Date.now())
    const timer = setInterval(refresh, 60000)
    document.addEventListener('visibilitychange', refresh)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', refresh)
    }
  }, [])

  const stamp = data.market_time
  const daily = stamp?.length === 10
  const expired = !stamp || data.freshness === 'unknown' || data.freshness === 'old' || (daily
    ? stamp !== new Date(now).toISOString().slice(0, 10)
    : now - Date.parse(stamp) > 1800000)
  const stale = expired || (data.quote_stale ?? data.stale)
  if (compact) return <>
    {stale && <small className="warning">Cours à actualiser</small>}
    {fx?.note && <small className={fx.stale ? 'warning' : 'muted'}>{fx.note}</small>}
  </>
  const date = !stamp ? 'Date inconnue' : daily ? 'Séance du ' + stamp : new Date(stamp).toLocaleString('fr-FR')
  return <small className={stale ? 'warning' : 'muted'} style={{ display: 'block' }}>
    {sources[data.quote_source ?? ''] || 'Source inconnue'} · {date}
    {stale && ' · Cours à actualiser'}
    {fx?.note && <span className={fx.stale ? 'warning' : 'muted'} style={{ display: 'block' }}>{fx.note}</span>}
  </small>
}
