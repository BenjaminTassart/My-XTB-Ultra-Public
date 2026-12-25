import { missingBalances } from './dashboard.js'

// Les flux sont signés du point de vue de l’investisseur.
// Un seul changement de signe garantit une solution unique dans la plage testée.
function annualReturn(flows) {
  const values = [...flows].filter(([, amount]) => amount !== 0)
  const firstPositive = values.findIndex(([, value]) => value > 0)
  if (firstPositive < 1 || values.slice(firstPositive).some(([, v]) => v < 0)) return null
  const start = Date.parse(values[0][0])
  const terms = values.map(([day, value]) => [(Date.parse(day) - start) / 31536000000, value])
  const npv = rate => terms.reduce((sum, [years, amount]) => sum + amount / (1 + rate) ** years, 0)
  let low = -0.999999, high = 1000
  if (!(npv(low) >= 0 && npv(high) <= 0)) return null
  for (let i = 0; i < 80; i++) {
    const mid = (low + high) / 2
    const value = npv(mid)
    if (!Number.isFinite(value)) return null
    if (value > 0) low = mid
    else high = mid
  }
  return Math.abs(high) < 1e-12 ? 0 : high
}

export function performance(items, data, rates = {}) {
  const openings = data.cash.filter(e => e.kind === 'OPEN')
  if (!openings.length || missingBalances(data).length)
    return { reason: 'Dans « Liquidités », saisis le solde initial de chaque devise pour chaque portefeuille concerné, même si ce solde était nul.' }
  if (data.items.some(p => !p.purchase_date))
    return { reason: 'Renseigne la date de chaque achat pour calculer la performance.' }
  const since = openings.map(e => e.day).sort().at(-1)
  const ordered = items.filter(i => i.day >= since).sort((a, b) => a.day.localeCompare(b.day))
  const lastInvalid = ordered.findLastIndex(i => i.verified === false || i.verified === null)
  const rows = ordered.slice(lastInvalid + 1)
  if (!rows.length)
    return { reason: lastInvalid >= 0
      ? 'Deux relevés vérifiés sont nécessaires après une correction ou un ancien relevé non vérifiable.'
      : 'Il faut deux relevés avec liquidités à des dates différentes depuis le dernier solde initial.' }
  if (rows.some(i => !Number.isFinite(i.net_value)))
    return { reason: 'Un relevé ne contient pas les liquidités. Vérifie le solde initial et les dates des relevés.' }
  const first = rows[0], last = rows.at(-1)
  if (first.net_value <= 0 || rows.some(r => r.net_value < 0))
    return { reason: 'Le capital initial doit être positif et les relevés sans solde total négatif.' }
  if (rows.length === 1) {
    const day = first.day.split('-').reverse().join('/')
    const midnight = new Date(Date.parse(first.day + 'T00:00:00Z') + 86400000)
    const next = first.day === data.today
      ? 'Un nouvel enregistrement remplacera ce relevé jusqu’au ' +
        midnight.toLocaleString('fr-FR', { dateStyle: 'long', timeStyle: 'short' }) + ' (heure locale).'
      : 'Un deuxième relevé à une autre date est nécessaire pour calculer le rendement.'
    return { reason: 'Premier relevé avec liquidités le ' + day + '. ' + next }
  }
  const dates = new Map(rows.map(r => [r.day, { incoming: 0, outgoing: 0 }]))
  for (const e of data.cash) {
    if (e.kind === 'OPEN' || e.day <= first.day || e.day > last.day) continue
    const key = e.currency + ':' + e.day
    const rate = e.currency === data.currency ? 1 : rates[key]?.rate
    if (!Number.isFinite(rate) || rate <= 0)
      return { reason: 'Taux historique requis pour le ' + e.day + ' (' + e.currency + ').', missing: key }
    if (!dates.has(e.day))
      return { reason: 'Un relevé manque le jour d’un dépôt ou d’un retrait.' }
    const daily = dates.get(e.day)
    if (e.kind === 'DEPOSIT') daily.incoming += Number(e.amount) * rate
    else daily.outgoing += Number(e.amount) * rate
  }
  let factor = 1, net = 0
  const curve = [{ day: first.day, value: 100 }]
  const flows = new Map([[first.day, -first.net_value]])
  for (let i = 1; i < rows.length; i++) {
    const row = rows[i]
    const { incoming, outgoing } = dates.get(row.day)
    const capital = rows[i - 1].net_value + incoming
    if (capital <= 0) return { reason: 'Capital nul sur une partie de la période.' }
    factor *= (row.net_value + outgoing) / capital
    curve.push({ day: row.day, value: factor * 100 })
    net += incoming - outgoing
    flows.set(row.day, outgoing - incoming)
  }
  flows.set(last.day, flows.get(last.day) + last.net_value)
  return { curve, start: first.day, end: last.day, gain: last.net_value - first.net_value - net,
    twr: Number.isFinite(factor) ? factor - 1 : null, xirr: annualReturn(flows) }
}

// Décomposition du gain latent du lot restant au taux d’achat, frais inclus.
export function attribution(p, rate) {
  if (!(Number.isFinite(rate) && rate > 0 && p.quantity > 0 && Number.isFinite(p.value)
    && Number.isFinite(p.price) && Number.isFinite(p.remaining_cost)) || p.stale) return null
  const constant = p.price * p.quantity * rate
  const cost = p.remaining_cost * rate
  if (!Number.isFinite(constant + cost)) return null
  return { market: constant - cost, exchange: p.value - constant, total: p.value - cost }
}
