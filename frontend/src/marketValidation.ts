import type { Candle, PriceHistory } from './marketTypes.ts'
import type { Stock } from './contracts.ts'

const positive = (n: unknown): n is number => typeof n === 'number' && Number.isFinite(n) && n > 0
const volume = (n: unknown) => n === null || n === 0 || positive(n)

function candle(row: unknown, previous: string, today: string): row is Candle {
  if (!Array.isArray(row) || row.length !== 6) return false
  const [day, open, high, low, close, size] = row
  return typeof day === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(day) &&
    day > previous && day <= today && Number.isFinite(Date.parse(day)) &&
    new Date(day).toISOString().slice(0, 10) === day &&
    positive(open) && positive(close) && positive(high) && positive(low) &&
    low <= Math.min(open, close) && high >= Math.max(open, close) && volume(size)
}

export function readHistory(raw: unknown, symbol: string): PriceHistory {
  const invalid = new Error('Historique invalide ou incompatible avec ce titre.')
  if (!raw || typeof raw !== 'object') throw invalid
  const { symbol: received, points, source, stale = false } = raw as Record<string, unknown>
  if (received !== symbol || typeof stale !== 'boolean' || !Array.isArray(points) || !points.length ||
      (source !== 'fmp' && source !== 'alphavantage' && source !== 'twelvedata')) throw invalid
  const today = new Date().toISOString().slice(0, 10)
  const checked: Candle[] = []
  for (const row of points) {
    if (!candle(row, checked.at(-1)?.[0] ?? '', today)) throw invalid
    checked.push(row)
  }
  return { symbol, source, stale, points: checked }
}

// Contrôle des champs utilisés pour la cotation, indépendamment du profil et des ratios.
export function readStock(data: Stock, symbol: string): Stock {
  if (!data || data.symbol !== symbol || !positive(data.price) ||
      (data.currency != null && (typeof data.currency !== 'string' || !/^[A-Z]{3}$/.test(data.currency))) ||
      (data.changePercent != null && (!Number.isFinite(data.changePercent) || data.changePercent <= -100)) ||
      (data.change != null && (!Number.isFinite(data.change) || data.change >= data.price)) ||
      (data.volume != null && !volume(data.volume))) throw new Error('Cotation invalide ou incompatible avec ce titre.')
  return data
}
