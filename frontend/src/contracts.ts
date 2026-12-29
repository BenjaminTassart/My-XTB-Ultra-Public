import type { ReactNode } from 'react'
import type { IChartApi, ISeriesApi, ITimeScaleApi, Time } from 'lightweight-charts'

export type ChartControl = {
  chart: IChartApi, main: ISeriesApi<'Line' | 'Candlestick'>, scale: ITimeScaleApi<Time>,
  pointer: number | null, disposed: boolean
}
export type Work = () => Promise<void>
export type Confirm = (prompt: { title: string, label?: string, detail: ReactNode, danger?: boolean, work: Work }) => void
export type BacktestRun = NonNullable<ReturnType<typeof import('./backtest.ts').backtest>['selected']>
export type Stats = NonNullable<ReturnType<typeof import('./risk.ts').historicalRisk>>
export type Performance = Extract<ReturnType<typeof import('./performance.ts').performance>, {curve: unknown}>

export type Indicator = {
  label: string, key: string, value: number | null, kind?: string, source?: string, reason?: string
}
export type Stock = {
  symbol: string, name: string, price: number, currency: string | null, change: number | null,
  changePercent: number | null, quote_source: string, quote_stale?: boolean, market_time?: string,
  dayLow: number | null, dayHigh: number | null, yearLow: number | null, yearHigh: number | null,
  marketCap?: number, marketCapLabel?: string, volume?: number, favorite: boolean, iex_available?: boolean, comparison_available?: boolean,
  country?: string, description?: string, exchange?: string, industry?: string, sector?: string,
  instrument?: {name: string, kind: string, isin?: string, annual_archive?: boolean, has_archive?: boolean},
  indicators: Indicator[], indicators_note?: string, indicators_source?: string, indicators_stale?: boolean,
  indicators_url?: string, warnings?: {section?: string, message: string}[]
}
export type ComparisonRow = Partial<Stock> & {symbol: string, error?: string}
export type MarketSession = {
  open: boolean, closes_at: number, opens_at: number, short?: boolean, calendar_known?: boolean
}
export type SearchBudget = {
  session?: MarketSession, daily_calls?: number, daily_budget?: number,
  av_daily_calls?: number, av_daily_budget?: number
}
export type RatingPart = {
  score: number | null, count: number, beaten: number, tied: number, lower: boolean, reason?: string
}
export type Rating = {
  total: number | null, coverage: number, parts: Record<string, RatingPart>, minimum: number, version: string
}
type Metrics = Record<string, number | null>
export type Period = { date: string, amounts: Metrics, ratios: Metrics }
export type FundamentalsData = {
  periods: Period[], sector: string, minPeers: number, counts: Record<string, number>,
  medians: Metrics, links: Record<string, string>, rating?: Rating,
  peers: {date: string, symbol: string, name: string, ratios: Metrics}[]
}
export type ResearchItem = {
  role: string, title?: string, url?: string, basis?: string, currency?: string, date: string,
  filed?: string, collected?: boolean, source: string, topics?: string[], values?: Record<string, string | number | null>
}
export type ResearchData = {
  items: ResearchItem[], configured: boolean, fingerprint: string, limit: number, used: number, model: string,
  analysis?: {cached: boolean, generated_at: number, model: string, sections: Record<string, string>}
}
export type Holding = {
  symbol: string, lots: {portfolio: string, quantity: number}[], error?: string,
  alerts: import('./chartAlerts.ts').PriceAlert[], markers: import('./marketTypes.ts').Marker[]
}
