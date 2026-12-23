const normalize = value => String(value ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '')
  .toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim()

const aliases = {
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

function dateOf(value) {
  if (value instanceof Date && Number.isFinite(value.getTime())) return value.toISOString().slice(0, 10)
  const raw = String(value).trim().split(/[ T]/)[0].replace(/[./]/g, '-')
  const day = /^\d{2}-\d{2}-\d{4}$/.test(raw) ? raw.split('-').reverse().join('-') : raw
  if (!/^\d{4}-\d{2}-\d{2}$/.test(day) || !Number.isFinite(Date.parse(day))
      || new Date(day).toISOString().slice(0, 10) !== day) throw Error('Date non reconnue')
  return day
}

function amount(value) {
  if (typeof value === 'number' && Number.isFinite(value)) return value
  const raw = String(value ?? '').trim().replace(/[\u00a0\u202f ]/g, '').replace(',', '.')
  if (!/^[+-]?\d+(\.\d+)?$/.test(raw) || !Number.isFinite(Number(raw))) throw Error('Nombre absent ou ambigu')
  return Number(raw)
}

function position(cell, closed, account) {
  const reference = String(cell('ref') ?? '').trim()
  if (!/^\d{1,24}$/.test(reference) || (typeof cell('ref') === 'number' && !Number.isSafeInteger(cell('ref'))))
    throw Error('Identifiant de position invalide')
  if (!['buy', 'achat'].includes(normalize(cell('kind')))) throw Error('Seules les positions acheteuses sont prises en charge')
  const match = String(cell('symbol')).trim().toUpperCase().match(/^([A-Z0-9-]{1,10})\.(US|FR|DE|NL|IT|ES)$/)
  if (!match) throw Error('Place ou symbole non reconnu')
  const suffix = { US: '', FR: '.PA', DE: '.DE', NL: '.AS', IT: '.MI', ES: '.MC' }[match[2]]
  const symbol = match[1] + suffix
  const currency = suffix ? 'EUR' : 'USD'
  if (cell('swap') != null && amount(cell('swap')) !== 0) throw Error('Swap non nul')
  const fees = Math.abs(amount(cell('fee')))
  if (fees && account !== currency) throw Error('Commission à convertir dans la devise du titre')
  const row = { reference, symbol, quantity: amount(cell('qty')), entry_price: amount(cell('price')),
    purchase_date: dateOf(cell('open')), fees }
  if (closed) {
    row.close_date = dateOf(cell('close'))
    row.close_price = amount(cell('exit'))
    if (row.close_date < row.purchase_date || row.close_price <= 0) throw Error('Clôture invalide')
  }
  if (row.quantity <= 0 || row.entry_price <= 0) throw Error('Prix ou quantité invalide')
  return row
}

export function preview(sheets, account) {
  const lots = [], ignored = [], cash = []
  for (const { sheet, data } of sheets) {
    const name = normalize(sheet)
    const closed = /closed positions?|positions? (cloturees?|fermees?)/.test(name)
    const opened = /open positions?|positions? ouvertes?/.test(name)
    const treasury = /cash operation|operations? de tresorerie/.test(name)
    if (!closed && !opened && !treasury) { ignored.push(sheet + ' · feuille non reconnue'); continue }
    let columns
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
      const cell = field => row[columns[field]]
      try {
        if (treasury) {
          cash.push({ day: dateOf(cell('time')), kind: String(cell('kind') ?? ''), symbol: String(cell('symbol') ?? ''), amount: amount(cell('amount')) })
        } else lots.push(position(cell, closed, account))
      } catch (e) { ignored.push(sheet + ' · ligne ' + (index + i + 2) + ' · ' + e.message) }
    })
  }
  const seen = new Set(), repeated = new Set()
  for (const lot of lots) {
    if (seen.has(lot.reference)) repeated.add(lot.reference)
    seen.add(lot.reference)
  }
  if (repeated.size) ignored.push('Références multiples ou clôtures partielles exclues : ' + repeated.size)
  return { lots: lots.filter(l => !repeated.has(l.reference)), ignored, cash }
}
