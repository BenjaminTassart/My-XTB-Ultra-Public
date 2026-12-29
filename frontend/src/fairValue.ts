import type { FinancialStatement } from './marketTypes.ts'
export type ValuationModel = {
  listedCurrency: string, minimum: number, peers: {symbol: string, pe: number, source: string, date: string}[],
  reason?: string, blocked?: string | null, asOf: number, multiples?: number[] | null,
  quote?: {source: string, market_time: string, fx?: {currency: string, price: number, rate: number, date: string}, currency: string, price: number, expires: number} | null
}
// Le prix n'intervient que dans la marge observée, jamais dans l'estimation.
const EXAMPLE = [10, 15, 20]
const positive = (value: unknown): value is number => typeof value === "number" && Number.isFinite(value) && value > 0

export function initialAssumptions(multiples?: number[] | null) {
  return {
    pe: (multiples ?? EXAMPLE).map(value => String(value).replace('.', ',')),
    discount: '20', price: '',
  }
}

function decimal(text: string) {
  if (typeof text !== 'string' || !/^\d+(?:[.,]\d+)?$/.test(text.trim())) return NaN
  return Number(text.trim().replace(',', '.'))
}

export function fairValue(row: FinancialStatement, model: ValuationModel, input: ReturnType<typeof initialAssumptions>, now: number) {
  if (model.blocked || row.period !== 'FY' || !positive(row.eps) || !positive(row.netIncome) ||
      !['EUR', 'USD'].includes(row.currency)) return { error: 'Bénéfice annuel inexploitable.' }
  const pe = input.pe.map(decimal)
  if (pe.length !== 3 || !pe.every(positive) || !(pe[0] < pe[1] && pe[1] < pe[2]) || pe[2] > 1000)
    return { error: 'Saisis trois PER positifs et strictement croissants, jusqu’à 1 000.' }
  const discount = decimal(input.discount)
  if (!(discount >= 0 && discount < 100))
    return { error: 'La marge souhaitée doit être comprise entre 0 % inclus et 100 % exclu.' }

  const simulated = input.price.trim() !== ''
  const quote = model.quote
  const usable = quote?.currency === row.currency && positive(quote.price) &&
    Number.isFinite(quote.expires) && now < quote.expires * 1000 && model.asOf * 1000 <= now
  const price = simulated ? decimal(input.price) : usable ? quote.price : null
  if (simulated && !positive(price)) return { error: 'Indique un prix positif ou vide le champ.' }
  const scenarios = pe.map(multiple => {
    const value = row.eps! * multiple
    const threshold = value * (1 - discount / 100)
    const margin = price == null ? null : (value - price) / value
    return { multiple, value, threshold, margin }
  })
  if (scenarios.some(s => !positive(s.value) || !positive(s.threshold) ||
      (s.margin != null && !Number.isFinite(s.margin * 100)))) return { error: 'Valeurs hors limites.' }
  const reference = model.multiples ?? EXAMPLE
  return { scenarios, price, discount, simulated, custom: pe.some((v, i) => v !== reference[i]) }
}
