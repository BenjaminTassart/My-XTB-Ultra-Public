// Les montants des soldes sont stockés avec quatre décimales. Éviter les sommes en flottants.
export function cashUnits(value: unknown) {
  const match = /^(\d{1,12})(?:[,.](\d{1,4}))?$/.exec(String(value).trim())
  if (!match) return null
  return BigInt(match[1]) * 10000n + BigInt((match[2] || '').padEnd(4, '0'))
}

export function remainingText(units: bigint) {
  const amount = units < 0n ? -units : units
  return (units < 0n ? '−' : '') + (amount / 10000n).toLocaleString('fr-FR') + ',' +
    String(amount % 10000n).padStart(4, '0')
}

export function assignCash(opening: { amount: string }, names: string[], required: Set<string>, amounts: Map<string, string>) {
  let remaining = cashUnits(opening.amount)
  if (remaining === null) return null
  const shares = []
  for (const name of names) {
    const input = (amounts.get(name) || '').trim()
    if (!input && !required.has(name)) continue
    const amount = cashUnits(input)
    if (amount === null) return null
    remaining -= amount
    shares.push({ name, amount: input.replace(',', '.') })
  }
  return { shares, remaining }
}
