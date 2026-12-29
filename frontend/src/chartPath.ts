export function path<K extends string>(rows: Record<K, number | null>[], x: (i: number) => number, y: (v: number) => number, key: K) {
  let d = ''
  rows.forEach((r, i) => {
    if (r[key] == null) return
    d += (d ? 'L' : 'M') + x(i).toFixed(1) + ',' + y(r[key]).toFixed(1)
  })
  return d
}
