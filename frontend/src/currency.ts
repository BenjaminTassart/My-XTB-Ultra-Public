import { readRate, type Rate } from './exchange.ts'

type Cached = Rate & { expires: number }
type Result = Cached | { failed: true, expires: number }
import { useEffect, useState, useSyncExternalStore } from 'react'
import { api } from './api.ts'

// Devise d'affichage (euro par defaut), choisie sur l'accueil et la fiche, retenue sur l'appareil.
const KEY = 'xtb_currency'
const saved = localStorage.getItem(KEY)
let display = saved === 'USD' || saved === 'EUR' ? saved : 'EUR'
const listeners = new Set<() => void>()
const subscribe = (l: () => void) => { listeners.add(l); return () => listeners.delete(l) }

export function setDisplayCurrency(c: string) {
  display = c
  localStorage.setItem(KEY, c)
  listeners.forEach((l) => l())
}

export function useDisplayCurrency(): [string, typeof setDisplayCurrency] {
  const c = useSyncExternalStore(subscribe, () => display)
  return [c, setDisplayCurrency]
}

const rates = new Map<string, Cached>()
const pending = new Map<string, Promise<Cached>>()

function loadRate(from: string, to: string) {
  const key = from + '>' + to
  const current = pending.get(key)
  if (current) return current
  const task = api.fx(from, to).then(raw => {
    const data = readRate(raw, from, to)
    const rate = { ...data, expires: Date.now() + (data.stale ? 300000 : 3600000) }
    rates.set(key, rate)
    return rate
  }).finally(() => pending.delete(key))
  pending.set(key, task)
  return task
}

export function useRate(native: string | null | undefined) {
  const [shown] = useDisplayCurrency()
  const key = native + '>' + shown
  const [result, setResult] = useState<{ key: string, data: Result } | null>(null)
  const needed = Boolean(native) && native !== shown

  useEffect(() => {
    if (!needed || !native) return
    const from = native
    let alive = true
    let timer: ReturnType<typeof setTimeout>
    async function refresh() {
      clearTimeout(timer)
      let data: Result | undefined = rates.get(key)
      try {
        if (!data || data.expires <= Date.now()) data = await loadRate(from, shown)
      } catch {
        data = { failed: true, expires: Date.now() + 60000 }
      }
      if (!alive) return
      setResult({ key, data })
      timer = setTimeout(refresh, Math.max(1000, data.expires - Date.now()))
    }
    refresh()
    document.addEventListener('visibilitychange', refresh)
    return () => {
      alive = false
      clearTimeout(timer)
      document.removeEventListener('visibilitychange', refresh)
    }
  }, [needed, key, native, shown])

  const original: {rate: number, currency: string | null, stale?: boolean, note?: string} = { rate: 1, currency: native || null }
  if (!needed || result?.key !== key) return original
  const data = result.data
  if ('failed' in data) return { ...original, stale: true, note: 'Change indisponible · devise d’origine' }
  return { rate: data.rate, currency: shown, stale: data.stale,
    note: `Change ${native}/${shown} du ${data.date}${data.stale ? ' · taux périmé' : ''}` }
}
