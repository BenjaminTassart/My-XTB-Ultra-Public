type Trade = {
  reference: string, symbol: string, quantity: number, entry_price: number, purchase_date: string,
  fees: number, sales?: {day: string, price: number, quantity: number}[], close_date?: string, close_price?: number
}
type Payment = { reference: string, day: string, amount: number, kind: string, symbol: string }
const normalize = (value: unknown) => String(value ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '')
  .toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim()

const aliases = {
  id: ['id', 'operation id', 'transaction id', 'identifiant', 'numero d operation'],
  ref: ['position', 'position id', 'position number', 'numero de position', 'n de position'],
  symbol: ['symbol', 'symbole', 'instrument'],
  kind: ['type', 'direction'],
  qty: ['volume', 'quantity', 'quantite'],
  open: ['open time', 'opening time', 'date ouverture', 'date d ouverture', 'heure d ouverture'],
  price: ['open price', 'opening price', 'prix ouverture', 'prix d ouverture'],
  close: ['close time', 'closing time', 'date de cloture', 'heure de cloture', 'date de fermeture'],
  exit: ['close price', 'closing price', 'prix de cloture', 'prix de fermeture'],
  fee: ['commission', 'commissions'],
  swap: ['swap', 'swaps'],
  amount: ['amount', 'montant'],
  time: ['time', 'date', 'heure', 'date et heure']
}

function dateOf(value: unknown) {
  if (value instanceof Date && Number.isFinite(value.getTime())) return value.toISOString().slice(0, 10)
  const raw = String(value).trim().split(/[ T]/)[0].replace(/[./]/g, '-')
  const day = /^\d{2}-\d{2}-\d{4}$/.test(raw) ? raw.split('-').reverse().join('-') : raw
  if (!/^\d{4}-\d{2}-\d{2}$/.test(day) || !Number.isFinite(Date.parse(day))
      || new Date(day).toISOString().slice(0, 10) !== day) throw Error('Date non reconnue')
  return day
}

function amount(value: unknown) {
  if (typeof value === 'number' && Number.isFinite(value)) return value
  const raw = String(value ?? '').trim().replace(/[\u00a0\u202f ]/g, '').replace(',', '.')
  if (!/^[+-]?\d+(\.\d+)?$/.test(raw) || !Number.isFinite(Number(raw))) throw Error('Nombre absent ou ambigu')
  return Number(raw)
}

function ticker(value: unknown) {
  const match = String(value).trim().toUpperCase().match(/^([A-Z0-9-]{1,10})\.(US|FR|DE|NL|IT|ES)$/)
  if (!match) throw Error('Place ou symbole non reconnu')
  const suffix = { US: '', FR: '.PA', DE: '.DE', NL: '.AS', IT: '.MI', ES: '.MC' }[match[2]]
  return match[1] + suffix
}

function position(cell: (field: string) => unknown, closed: boolean, account: string) {
  const reference = String(cell('ref') ?? '').trim()
  if (!/^\d{1,24}$/.test(reference) || (typeof cell('ref') === 'number' && !Number.isSafeInteger(cell('ref'))))
    throw Error('Identifiant de position invalide')
  if (!['buy', 'achat'].includes(normalize(cell('kind')))) throw Error('Seules les positions acheteuses sont prises en charge')
  const symbol = ticker(cell('symbol'))
  const currency = symbol.includes('.') ? 'EUR' : 'USD'
  if (cell('swap') != null && amount(cell('swap')) !== 0) throw Error('Swap non nul')
  const fees = Math.abs(amount(cell('fee')))
  if (fees && account !== currency) throw Error('Commission à convertir dans la devise du titre')
  const row: Trade = { reference, symbol, quantity: amount(cell('qty')), entry_price: amount(cell('price')),
    purchase_date: dateOf(cell('open')), fees }
  if (closed) {
    row.close_date = dateOf(cell('close'))
    row.close_price = amount(cell('exit'))
    if (row.close_date < row.purchase_date || row.close_price <= 0) throw Error('Clôture invalide')
  }
  if (row.quantity <= 0 || row.entry_price <= 0) throw Error('Prix ou quantité invalide')
  return row
}

export function preview(sheets: { sheet: string, data: unknown[][] }[], account: string) {
  const lots: Trade[] = [], ignored: string[] = [], cash: Payment[] = []
  const invalid = new Set()
  let uncertainTax = false
  for (const { sheet, data } of sheets) {
    const name = normalize(sheet)
    const closed = /closed positions?|positions? (cloturees?|fermees?)/.test(name)
    const opened = /open positions?|positions? ouvertes?/.test(name)
    const treasury = /cash operation|operations? de tresorerie/.test(name)
    if (!closed && !opened && !treasury) { ignored.push(sheet + ' · feuille non reconnue'); continue }
    let columns: Record<string, number>
    const index = data.slice(0, 50).findIndex(row => {
      const keys = row.map(normalize)
      columns = Object.fromEntries(Object.entries(aliases).map(([field, names]) =>
        [field, keys.findIndex(key => names.includes(key))]))
      const required = treasury ? ['kind', 'amount', 'time'] : ['symbol', 'kind', 'ref', 'qty', 'open', 'price', 'fee']
      if (closed) required.push('close', 'exit')
      return required.every(key => columns[key] >= 0)
    })
    if (index < 0) { ignored.push(sheet + ' · colonnes non reconnues'); continue }
    data.slice(index + 1).forEach((row, i) => {
      if (!row.some(v => v != null && v !== '')) return
      const cell = (field: string) => row[columns[field]]
      try {
        if (treasury) {
          const id = cell('id')
          const reference = typeof id === 'number' && !Number.isSafeInteger(id) ? '' : String(id ?? '').trim()
          cash.push({ reference, day: dateOf(cell('time')), kind: String(cell('kind') ?? ''), symbol: String(cell('symbol') ?? ''), amount: amount(cell('amount')) })
        } else lots.push(position(cell, closed, account))
      } catch (e) {
        if (treasury && kinds.get(normalize(cell('kind'))) === 'TAX') uncertainTax = true
        if (!treasury) invalid.add(String(cell('ref') ?? '').trim())
        ignored.push(sheet + ' · ligne ' + (index + i + 2) + ' · ' + (e instanceof Error ? e.message : String(e)))
      }
    })
  }
  const accepted = []
  for (const [ref, group] of groups(lots, l => l.reference)) {
    const lot = groupedLot(group)
    if (!lot || invalid.has(ref)) ignored.push('Position ' + ref + ' · ventilation ambiguë ou ligne invalide')
    else accepted.push(lot)
  }
  const flows = movements(cash, account)
  if (uncertainTax) ignored.push('Dividendes exclus car une retenue est illisible.')
  return { lots: accepted, ignored, cash, flows: uncertainTax ? flows.filter(f => f.kind !== 'DIVIDEND') : flows }
}

function groups<T>(rows: T[], key: (row: T) => string) {
  const result = new Map<string, T[]>()
  for (const row of rows) {
    const id = key(row)
    if (!result.has(id)) result.set(id, [])
    result.get(id)!.push(row)
  }
  return result
}

function groupedLot(group: Trade[]): Trade | null {
  if (group.length === 1) return group[0]
  const first = group[0]
  if (group.some(r => r.symbol !== first.symbol || r.entry_price !== first.entry_price ||
    r.purchase_date !== first.purchase_date || r.fees !== 0)) return null
  const sales = group.filter(r => r.close_date).map(r =>
    ({ day: r.close_date!, price: r.close_price!, quantity: r.quantity }))
  if (group.length - sales.length > 1 || new Set(sales.map(s => JSON.stringify(s))).size !== sales.length) return null
  const qty = group.reduce((sum, r) => sum + r.quantity, 0)
  return { reference: first.reference, symbol: first.symbol, purchase_date: first.purchase_date,
    entry_price: first.entry_price, quantity: Number(qty.toPrecision(15)), fees: 0, sales }
}

const kinds = new Map([
  ['deposit', 'DEPOSIT'], ['depot', 'DEPOSIT'], ['versement', 'DEPOSIT'],
  ['withdrawal', 'WITHDRAW'], ['withdraw', 'WITHDRAW'], ['retrait', 'WITHDRAW'],
  ['dividend', 'DIVIDEND'], ['dividende', 'DIVIDEND'],
  ['withholding tax', 'TAX'], ['retenue a la source', 'TAX']
])

function movements(cash: Payment[], currency: string) {
  const byId = groups(cash, r => r.reference)
  const byDay = groups(cash, r => r.day + ':' + r.symbol.trim().toUpperCase())
  const flows = []
  for (const entry of cash) {
    const { reference, day, amount, symbol } = entry
    const kind = kinds.get(normalize(entry.kind))
    if (!kind || kind === 'TAX' || !/^[0-9]{1,24}$/.test(reference) || byId.get(reference)!.length !== 1) continue
    if (kind === 'WITHDRAW' ? amount >= 0 : amount <= 0) continue
    const row: Omit<Payment, "symbol"> & { currency: string, symbol?: string, tax?: number } = { reference, day, amount: Math.abs(amount), currency, kind }
    if (kind === 'DIVIDEND') {
      try { row.symbol = ticker(symbol) } catch { continue }
      if (currency !== (row.symbol.includes('.') ? 'EUR' : 'USD')) continue
      const same = byDay.get(day + ':' + symbol.trim().toUpperCase())!
      const taxes = same.filter(e => kinds.get(normalize(e.kind)) === 'TAX')
      if (same.filter(e => kinds.get(normalize(e.kind)) === 'DIVIDEND').length !== 1 ||
        taxes.length > 1 || taxes.some(e => e.amount > 0 || -e.amount > amount)) continue
      row.tax = Math.abs(taxes[0]?.amount || 0)
    }
    flows.push(row)
  }
  return flows
}
