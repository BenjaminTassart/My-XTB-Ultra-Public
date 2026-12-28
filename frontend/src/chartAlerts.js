export function alertState(alert) {
  if (alert.enabled === false || alert.disabled === true) return 'disabled'
  if (alert.triggered_at == null) return 'armed'
  return alert.recurring ? 'triggered' : 'spent'
}

export function priceAlerts(alerts, currency) {
  return (alerts || []).filter(a => !a.daily && a.basis == null && a.percent == null &&
    a.currency === currency && Number.isFinite(a.threshold) && a.threshold > 0)
}

export function nativeThreshold(displayed, factor) {
  if (!Number.isFinite(factor) || factor <= 0 || !Number.isFinite(displayed)) return null
  const value = Number((displayed / factor).toFixed(8))
  return value > 0 && value <= 1e12 ? value : null
}

export function thresholdRequest(symbol, currency, draft) {
  const threshold = Number(draft.value)
  if (!(threshold > 0 && threshold <= 1e12)) return null
  const { original, recurring, direction } = draft
  const body = { symbol, currency, threshold, direction, recurring, daily: false }
  if (!original) return { path: '/alerts', method: 'POST', body }
  if (!original.id || original.threshold === threshold || alertState(original) !== 'armed' ||
      !priceAlerts([original], currency).length || original.direction !== direction ||
      original.recurring !== recurring) return null
  return { path: '/alerts/' + encodeURIComponent(original.id) + '/threshold',
    method: 'PATCH', body: { ...body, previous: original.threshold } }
}
