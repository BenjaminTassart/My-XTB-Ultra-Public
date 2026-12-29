// Les fonctions d'analyse n'utilisent que la date et la clôture validées.
export type ClosePoint = [string, unknown, unknown, unknown, number, ...unknown[]]
export type Candle = [string, number, number, number, number, number | null]
export type PriceHistory = {
  symbol: string
  source: 'fmp' | 'alphavantage' | 'twelvedata' | 'demo'
  stale: boolean
  points: Candle[]
}
