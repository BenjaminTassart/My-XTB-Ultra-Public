export const purchasesHeader = 'date;symbol;quantity;price;currency;fees'

export function previewPurchases(text: string, today = new Date().toISOString().slice(0, 10)) {
  const lines = text.trim().split(/\r?\n/)
  if (lines.shift() !== purchasesHeader || !lines.length || lines.length > 50)
    throw Error('En-tête incorrect ou nombre de lignes invalide. Choisis de 1 à 50 achats.')
  const seen = new Map()
  const duplicates: number[] = []
  const rows = lines.map((line, i) => {
    const n = i + 2
    const fields = line.split(';').map(v => v.trim())
    if (fields.length !== 6 || fields.some(v => !v)) throw Error('Ligne incomplète ' + n)
    const [purchase_date, ticker, qty, price, unit, fee] = fields
    const symbol = ticker.toUpperCase()
    const currency = unit.toUpperCase()
    const day = new Date(purchase_date + 'T00:00:00Z')
    if (!/^\d{4}-\d{2}-\d{2}$/.test(purchase_date) || !Number.isFinite(day.valueOf()) ||
        day.toISOString().slice(0, 10) !== purchase_date || purchase_date > today || day.getUTCFullYear() < 1)
      throw Error('Date invalide ou future à la ligne ' + n)
    if (!/^[A-Z0-9.^=-]{1,15}$/.test(symbol)) throw Error('Symbole invalide à la ligne ' + n)
    if (!['EUR', 'USD', 'CAD', 'GBP', 'GBX', 'CHF', 'JPY'].includes(currency))
      throw Error('Devise non prise en charge à la ligne ' + n)
    const [quantity, entry_price, fees] = [qty, price, fee].map(v => v.replace(',', '.'))
    if (![quantity, entry_price, fees].every(v => /^(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i.test(v) &&
        Number.isFinite(Number(v)) && Number(v) <= 1e12) || Number(quantity) <= 0)
      throw Error('Vérifie la quantité, le prix et les frais à la ligne ' + n)
    const key = [purchase_date, symbol, Number(quantity), Number(entry_price), currency, Number(fees)].join(';')
    duplicates.push(seen.get(key) ?? null)
    if (!seen.has(key)) seen.set(key, n)
    return { purchase_date, symbol, quantity, entry_price, currency, fees }
  })
  return { rows, duplicates, unique: seen.size }
}
