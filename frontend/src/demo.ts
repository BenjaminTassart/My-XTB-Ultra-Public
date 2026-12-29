import type { Candle } from './marketTypes.ts'
export const assets = [
  { name: 'Aurore · Action', units: 12, base: 82 },
  { name: 'Rivage · Action', units: 7, base: 134 },
  { name: 'Horizon · ETF', units: 25, base: 45 },
]

export function market(scenario: 'up' | 'down' | 'volatile' | 'gap' | 'outage', count = 320) {
  if (scenario === 'outage' || !Number.isInteger(count) || count < 1 || count > 5000) return []
  return assets.map(({ name, units, base }, index) => {
    const points: Candle[] = []
    const day = new Date('2025-01-02T00:00:00Z')
    let price = base
    for (let i = 0; i < count; day.setUTCDate(day.getUTCDate() + 1)) {
      if ([0, 6].includes(day.getUTCDay())) continue
      const drift = scenario === 'down' ? -.0016 : scenario === 'volatile' ? 0 : .0013
      const wave = Math.sin(i * .29 + index) + Math.cos(i * 1.7 + index)
      const open = price
      price *= Math.exp(drift * (1 + index / 5) + wave * (scenario === 'volatile' ? .045 : .007))
      if (scenario !== 'gap' || i < 270 || i > 289)
        points.push([day.toISOString().slice(0, 10), open, Math.max(open, price), Math.min(open, price), price, 10000 + i])
      i++
    }
    const last = points.at(-1)![4]
    const before = points.at(-22)?.[4]
    return { name, units, points, last, value: last * units, momentum: before ? last / before - 1 : null }
  })
}

export function crossings(points: Candle[], level: number) {
  if (!Number.isFinite(level) || level <= 0) return null
  return points.filter((p, i) => i > 0 && points[i - 1][4] < level && p[4] >= level).map(p => p[0])
}
