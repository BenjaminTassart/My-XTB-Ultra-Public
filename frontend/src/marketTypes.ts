// Les fonctions d'analyse n'utilisent que la date et la clôture validées.
export type ClosePoint = [string, unknown, unknown, unknown, number, ...unknown[]]
export type Candle = [string, number, number, number, number, number | null]
export type PriceHistory = {
  symbol: string
  source: 'fmp' | 'alphavantage' | 'twelvedata' | 'demo'
  stale: boolean
  points: Candle[]
}

export type ChartRow = {
  date: string, begin: string, o: number, h: number, l: number, c: number,
  s50: number | null, s200: number | null, rsi: number | null, volume: number | null
}
export type Marker = { day: string, kind: 'BUY' | 'SELL' | 'DIVIDEND', price: number, quantity: number }
export type ValuePoint = { day: string, value: number }
export type Valuation = ValuePoint & { currency?: string, cash?: number, net_value: number | null, verified?: boolean | null, source?: string }
export type Movement = {
  id: string, day: string, kind: string, price: number, quantity: number, fees: number
}
export type CashEntry = { id: string, day: string, currency: string, amount: string, kind: string, portfolio_name?: string }
export type Lot = {
  id: string, symbol: string, name?: string, currency: string, quantity: number, portfolio_name?: string,
  fees: number, initial_quantity: number, entry_price: number, purchase_date?: string, value: number | null,
  unrealized: number | null, realized: number, dividends: number, gain_pct: number | null,
  error?: string, movements: Movement[], fx_date?: string, fx_stale?: boolean, stale?: boolean,
  quote_stale?: boolean, price: number | null, remaining_cost: number
}
export type Holdings = {
  items: Lot[], currency: string, complete: boolean, stale: boolean, today: string,
  cash: CashEntry[], total: number | null, subtotal?: number, cash_total: number | null,
  net_value: number | null, cash_stale?: boolean, history_names?: string[],
  balances?: Record<string, number>, accounts?: { portfolio_name: string, cash_total: number | null, net_value: number | null }[]
}
export type FinancialStatement = {
  date: string, period: string, currency: string, yearAgoDate?: string, revenue: number | null,
  netIncome: number | null, eps: number | null
}
