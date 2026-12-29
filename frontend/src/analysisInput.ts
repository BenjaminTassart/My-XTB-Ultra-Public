import type { PriceHistory } from './marketTypes.ts'
import { analyzeQuantitative } from './quantitative.ts'

// Liste fermée de mesures publiques. Ne pas sérialiser la fiche ou le portefeuille.
export function technicalInput(history: PriceHistory | null) {
  if (!history || history.stale || !['fmp', 'twelvedata', 'alphavantage'].includes(history.source)) return null
  const metrics = analyzeQuantitative(history.points)
  if (!metrics || metrics.gap || metrics.observations < 15) return null
  return {
    date: metrics.date, source: history.source, close: history.points.at(-1)![4],
    rsi14: metrics.rsi14, return21: metrics.returns[21], drawdown63: metrics.drawdown[63],
    volatility20: metrics.volatility[20], distance50: metrics.distance50,
    distance200: metrics.distance200, trend: metrics.trend,
  }
}
