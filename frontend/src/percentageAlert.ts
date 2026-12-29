export type Condition = { currency: string, direction: string, threshold: number, daily?: boolean }
export function percentageAlert(entry: number, percent: number | string, direction: string) {
  const change = Number(percent)
  if (!Number.isFinite(entry) || entry <= 0 || !Number.isFinite(change) || change <= 0) return null
  if (direction !== 'above' && direction !== 'below') return null
  const factor = direction === 'above' ? 100 + change : 100 - change
  const price = Number((entry * factor / 100).toFixed(8))
  if (!(price > 0 && price <= 1e12)) return null
  if (direction === 'above' ? price <= entry : price >= entry) return null
  return price
}

export function alertPrice(price: number, currency: string) {
  return price.toLocaleString('fr-FR', { maximumFractionDigits: 8 }) + ' ' + currency
}

export function alertCondition(a: Condition) {
  const above = a.direction === 'above'
  const value = a.daily ? alertPrice(above ? a.threshold : -a.threshold, '%') : alertPrice(a.threshold, a.currency)
  return (a.daily ? 'Jour ' : '') + (above ? '≥ ' : '≤ ') + value
}
