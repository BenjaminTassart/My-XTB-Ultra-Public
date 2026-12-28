export function path(rows, x, y, key) {
  let d = ''
  rows.forEach((r, i) => {
    if (r[key] == null) return
    d += (d ? 'L' : 'M') + x(i).toFixed(1) + ',' + y(r[key]).toFixed(1)
  })
  return d
}
