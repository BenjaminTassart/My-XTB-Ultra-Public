export type Rate = { rate: number, date: string, stale: boolean }

export function readRate(raw: unknown, from: string, to: string): Rate {
  const invalid = new Error('Taux de change invalide')
  if (!raw || typeof raw !== 'object') throw invalid
  const data = raw as Record<string, unknown>
  const { rate, date, stale = false } = data
  if (typeof rate !== 'number' || !Number.isFinite(rate) || rate <= 0 ||
      typeof stale !== 'boolean' || typeof date !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(date) ||
      !Number.isFinite(Date.parse(date)) || new Date(date).toISOString().slice(0, 10) !== date ||
      Date.parse(date) > Date.now() ||
      ('from' in data && data.from !== from) || ('to' in data && data.to !== to)) throw invalid
  return { rate, date, stale }
}

export function historicalRate(raw: unknown, from: string, to: string, day: string) {
  const fx = readRate(raw, from, to)
  const age = Date.parse(day) - Date.parse(fx.date)
  if (fx.stale || !Number.isFinite(age) || age < 0 || age > 7 * 86400000 ||
      new Date(day).toISOString().slice(0, 10) !== day ||
      !raw || typeof raw !== 'object' || !('from' in raw) || !('to' in raw)) {
    throw new Error('Taux historique incompatible avec la date ou les devises demandées.')
  }
  return fx
}
