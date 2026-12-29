import type { Holdings, Lot, Valuation } from './marketTypes.ts'
export type Rates = Record<string, { rate: number, date: string }>
import { missingBalances } from './dashboard.ts'

// Les flux sont signés du point de vue de l’investisseur.
// Un seul changement de signe garantit une solution unique dans la plage testée.
function annualReturn(flows: Map<string, number>) {
  const values = [...flows].filter(([, amount]) => amount !== 0)
  const firstPositive = values.findIndex(([, value]) => value > 0)
  if (firstPositive < 1 || values.slice(firstPositive).some(([, v]) => v < 0)) return null
  const start = Date.parse(values[0][0])
  const terms = values.map(([day, value]) => [(Date.parse(day) - start) / 31536000000, value])
  const npv = (rate: number) => terms.reduce((sum, [years, amount]) => sum + amount / (1 + rate) ** years, 0)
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

const DAY = 86400000

// Couper l'historique avant de proposer des périodes pour ne jamais remonter
// au-delà d'une correction ou de la dernière initialisation d'un solde.
function historyRows(items: Valuation[], data: Holdings) {
  const openings = data.cash.filter(e => e.kind === 'OPEN')
  if (!openings.length || missingBalances(data).length)
    return { reason: 'Dans « Liquidités », saisis le solde initial de chaque devise pour chaque portefeuille concerné, même si ce solde était nul.' }
  if (data.items.some(p => !p.purchase_date))
    return { reason: 'Renseigne la date de chaque achat pour calculer la performance.' }
  const since = openings.map(e => e.day).sort().at(-1)!
  if (items.some(i => !/^\d{4}-\d{2}-\d{2}$/.test(i.day) || !Number.isFinite(Date.parse(i.day))
    || new Date(i.day).toISOString().slice(0, 10) !== i.day))
    return { reason: 'Un relevé contient une date invalide.' }
  const ordered = items.filter(i => i.day >= since).sort((a, b) => a.day.localeCompare(b.day))
  const lastInvalid = ordered.findLastIndex(i => i.verified === false || i.verified === null)
  let rows = ordered.slice(lastInvalid + 1)
  if (!rows.length)
    return { reason: lastInvalid >= 0
      ? 'Deux relevés vérifiés sont nécessaires après une correction ou un ancien relevé non vérifiable.'
      : 'Il faut deux relevés avec liquidités à des dates différentes depuis le dernier solde initial.' }
  if (rows.some((r, i) => i > 0 && rows[i - 1].day === r.day))
    return { reason: 'Plusieurs relevés portent la même date. Vérifie ton historique.' }
  // Sans valeur le jour d'un flux, on ne peut pas séparer le mouvement du
  // rendement. Le premier relevé suivant intègre déjà ce flux.
  const known = new Set(rows.map(r => r.day))
  const gap = data.cash.filter(e => (e.kind === 'DEPOSIT' || e.kind === 'WITHDRAW')
    && e.day > rows[0].day && e.day < rows.at(-1)!.day && !known.has(e.day))
    .map(e => e.day).sort().at(-1)!
  if (gap) rows = rows.filter(r => r.day > gap)
  // Un compte ouvert à zéro n'a pas de rendement avant son premier financement.
  // Conserver les zéros ultérieurs, qui peuvent correspondre à une perte totale.
  const firstFunded = rows.findIndex(r => r.net_value !== 0)
  if (firstFunded > 0) rows = rows.slice(firstFunded)
  if (gap && rows.length < 2)
    return { reason: 'Un relevé manque le jour d’un dépôt ou d’un retrait (' + gap.split('-').reverse().join('/') +
      '). Il faut deux relevés complets à des dates différentes après ce mouvement pour reprendre le calcul.' }
  return { rows, gap, corrected: lastInvalid >= 0 }
}

function periodStart(rows: Valuation[], days: number) {
  const cutoff = Date.parse(rows.at(-1)!.day) - days * DAY
  return rows.findIndex(r => Date.parse(r.day) >= cutoff)
}

export function assessmentPeriods(items: Valuation[], data: Holdings): [number, string][] {
  const { rows } = historyRows(items, data)
  const options: [number, string][] = []
  if (rows) {
    let previous = rows.length - 1
    for (const days of [7, 30, 90, 365]) {
      const start = periodStart(rows, days)
      if (start > 0 && start < previous) {
        options.push([days, days + ' j'])
        previous = start
      }
    }
  }
  return [...options, [0, 'Tout']]
}

export function performance(items: Valuation[], data: Holdings, rates: Rates = {}, days = 0) {
  const history = historyRows(items, data)
  if (!history.rows) return { reason: history.reason }
  // Recalculer le gain, le TWR et le XIRR sur la même fenêtre. Les flux du
  // premier relevé sont déjà intégrés dans sa valeur de départ.
  const windowRows = days ? history.rows.slice(periodStart(history.rows, days)) : history.rows
  if (!windowRows.every((i): i is Valuation & { net_value: number } => i.net_value !== null && Number.isFinite(i.net_value)))
    return { reason: 'Un relevé ne contient pas les liquidités. Vérifie le solde initial et les dates des relevés.' }
  const rows = windowRows
  const first = rows[0], last = rows.at(-1)!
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
    if (!dates.has(e.day))
      return { reason: 'Un relevé manque le jour d’un dépôt ou d’un retrait (' + e.day + ').' }
    const amount = typeof e.amount === 'string' || typeof e.amount === 'number' ? Number(e.amount) : NaN
    if (!['DEPOSIT', 'WITHDRAW'].includes(e.kind) || !Number.isFinite(amount) || amount <= 0)
      return { reason: 'Vérifie le mouvement de liquidités du ' + e.day + '.' }
    const key = e.currency + ':' + e.day
    const rate = e.currency === data.currency ? 1 : rates[key]?.rate
    if (!Number.isFinite(rate) || rate <= 0)
      return { reason: 'Taux historique requis pour le ' + e.day + ' (' + e.currency + ').', missing: key }
    const daily = dates.get(e.day)!
    if (e.kind === 'DEPOSIT') daily.incoming += amount * rate
    else daily.outgoing += amount * rate
  }
  let factor = 1, deposits = 0, withdrawals = 0
  const curve = [{ day: first.day, value: 100 }]
  const flows = new Map([[first.day, -first.net_value]])
  for (let i = 1; i < rows.length; i++) {
    const row = rows[i]
    const { incoming, outgoing } = dates.get(row.day)!
    const capital = rows[i - 1].net_value + incoming
    if (capital <= 0) return { reason: 'Capital nul sur une partie de la période.' }
    factor *= (row.net_value + outgoing) / capital
    if (!Number.isFinite(factor * 100) || !Number.isFinite(capital) || !Number.isFinite(incoming + outgoing))
      return { reason: 'Le rendement dépasse la plage de calcul.' }
    curve.push({ day: row.day, value: factor * 100 })
    deposits += incoming
    withdrawals += outgoing
    flows.set(row.day, outgoing - incoming)
  }
  flows.set(last.day, flows.get(last.day)! + last.net_value)
  const gain = last.net_value - first.net_value - (deposits - withdrawals)
  if (![gain, deposits, withdrawals].every(Number.isFinite))
    return { reason: 'Les mouvements dépassent la plage de calcul.' }
  return { curve, start: first.day, end: last.day, gain, deposits, withdrawals,
    rebuilt: rows.filter(r => r.source === 'reconstructed').length,
    startValue: first.net_value, endValue: last.net_value,
    gap: first.day === history.rows[0].day ? history.gap : undefined,
    corrected: history.corrected, twr: factor - 1, xirr: annualReturn(flows) }
}

// Décomposition du gain latent du lot restant au taux d’achat, frais inclus.
export function attribution(p: Lot, rate: number) {
  if (p.price == null || p.value == null || !(Number.isFinite(rate) && rate > 0 && p.quantity > 0 && Number.isFinite(p.value)
    && Number.isFinite(p.price) && Number.isFinite(p.remaining_cost)) || p.stale) return null
  const constant = p.price * p.quantity * rate
  const cost = p.remaining_cost * rate
  if (!Number.isFinite(constant + cost)) return null
  return { market: constant - cost, exchange: p.value - constant, total: p.value - cost }
}
