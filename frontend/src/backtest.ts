import type { ClosePoint } from './marketTypes.ts'
type Strategy = keyof typeof strategies
type Options = { strategy?: Strategy, sessions?: number, capital?: number, fee?: number }
import { validSeries, hasGap } from './quantitative.ts'
import { rsi, sma } from './indicators.ts'

export const strategies = {
  trend: { label: 'Tendance · MM50', warmup: 50, enter: 'Cours > MM50', exit: 'Cours ≤ MM50' },
  momentum: { label: 'Momentum · 21 séances', warmup: 22, enter: 'Variation sur 21 séances > 0', exit: 'Variation sur 21 séances ≤ 0' },
  rsi: { label: 'RSI 14 · Wilder', warmup: 15, enter: 'RSI ≤ 30', exit: 'RSI ≥ 70' },
  hold: { label: 'Buy and Hold', warmup: 1, enter: 'Achat initial', exit: 'Conservation jusqu’à la fin' },
}

function signals(prices: number[], strategy: Strategy): (i: number, invested: boolean) => boolean {
  if (strategy === 'hold') return () => true
  if (strategy === 'momentum') return i => prices[i] > prices[i - 21]
  if (strategy === 'trend') {
    const average = sma(prices, 50)
    return i => prices[i] > average[i]! * (1 + 1e-12) // tolérance aux arrondis sur série plate
  }
  const values = rsi(prices)
  return (i, invested) => invested ? values[i]! < 70 : values[i]! <= 30
}

function simulate(points: ClosePoint[], start: number, strategy: Strategy, capital: number, fee: number) {
  const target = signals(points.map(p => p[4]), strategy)
  const curve = [{ date: points[start - 1][0], value: capital }]
  const trades = [], returns = []
  let cash = capital, units = 0, entry = 0, peak = capital, drawdown = 0
  let wins = 0, closed = 0, exposed = 0
  for (let i = start; i < points.length; i++) {
    // Le signal précède toujours le prix d’exécution d’une clôture.
    const invested = units > 0
    const buy = target(i - 1, invested)
    const [date, , , , price] = points[i]
    if (invested) exposed++
    if (buy !== invested) {
      const quantity = buy ? (cash - fee) / price : units
      if (buy) {
        entry = cash
        units = quantity
        cash = 0
      } else {
        cash = units * price - fee
        units = 0
        closed++
        if (cash > entry) wins++
      }
      if (!(quantity > 0) || cash < 0) return null
      trades.push({ signal: points[i - 1][0], date, buy, price, quantity, fee,
        reason: buy ? strategies[strategy].enter : strategies[strategy].exit })
    }
    const value = cash + units * price
    if (!Number.isFinite(value) || value <= 0) return null
    peak = Math.max(peak, value)
    drawdown = Math.min(drawdown, value / peak - 1)
    returns.push(value / curve.at(-1)!.value - 1)
    curve.push({ date, value })
  }
  const final = curve.at(-1)!.value
  const days = (Date.parse(curve.at(-1)!.date) - Date.parse(curve[0].date)) / 86400000
  const n = returns.length
  const mean = returns.reduce((a, b) => a + b, 0) / n
  const variance = returns.reduce((sum, r) => sum + (r - mean) ** 2, 0) / (n - 1)
  const stats = { final, total: final / capital - 1,
    annual: days >= 365 ? (final / capital) ** (365 / days) - 1 : null,
    drawdown, volatility: Math.sqrt(variance * 252), exposure: exposed / n,
    orders: trades.length, costs: trades.length * fee, closed, success: closed ? wins / closed : null }
  if (Object.values(stats).some(v => v !== null && !Number.isFinite(v))) return null
  return { curve, trades, stats }
}

export function backtest(points: unknown, { strategy = 'trend', sessions, capital = 10000, fee = 0 }: Options = {}) {
  if (!validSeries(points)) return { error: 'Dates ou clôtures invalides.' }
  if (!Object.hasOwn(strategies, strategy)) return { error: 'Stratégie inconnue.' }
  if (!Number.isFinite(capital) || !Number.isFinite(fee) || fee < 0 || capital <= fee)
    return { error: 'Saisissez un capital positif et des frais positifs ou nuls inférieurs au capital.' }
  const { warmup } = strategies[strategy]
  const n = sessions ?? points.length - warmup
  if (!Number.isInteger(n) || n < 2 || points.length < n + warmup)
    return { error: 'Historique insuffisant. Il faut ' + warmup + ' clôture(s) avant les séances simulées (minimum 2).' }
  const start = points.length - n
  // Le lissage de Wilder dépend de tout le préhistorique.
  const from = strategy === 'rsi' ? 0 : start - warmup
  if (hasGap(points, points.length - from - 1)) return { error: 'Historique incomplet (interruption supérieure à 7 jours).' }
  const selected = simulate(points.slice(from), start - from, strategy, capital, fee)
  const benchmark = strategy === 'hold' ? selected : simulate(points, start, 'hold', capital, fee)
  if (!selected || !benchmark) return { error: 'Capital insuffisant pour les frais ou valeurs hors limites.' }
  return { selected, benchmark }
}
