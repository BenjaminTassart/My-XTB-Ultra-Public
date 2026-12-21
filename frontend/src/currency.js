import { useEffect, useState, useSyncExternalStore } from 'react'
import { api } from './api.js'

// Devise d'affichage (euro par defaut), choisie sur l'accueil et la fiche, retenue sur l'appareil.
const KEY = 'xtb_currency'
const saved = localStorage.getItem(KEY)
let display = saved === 'USD' || saved === 'EUR' ? saved : 'EUR'
const listeners = new Set()
const subscribe = (l) => { listeners.add(l); return () => listeners.delete(l) }

export function setDisplayCurrency(c) {
  display = c
  localStorage.setItem(KEY, c)
  listeners.forEach((l) => l())
}

export function useDisplayCurrency() {
  const c = useSyncExternalStore(subscribe, () => display)
  return [c, setDisplayCurrency]
}

const rates = new Map()
const pending = new Map()

function loadRate(from, to) {
  const key = from + '>' + to
  if (!pending.has(key)) {
    const task = api.fx(from, to).then(data => {
      const rate = { ...data, expires: Date.now() + (data.stale ? 300000 : 3600000) }
      rates.set(key, rate)
      return rate
    }).finally(() => pending.delete(key))
    pending.set(key, task)
  }
  return pending.get(key)
}

export function useRate(native) {
  const [shown] = useDisplayCurrency()
  const key = native + '>' + shown
  const [result, setResult] = useState(null)
  const needed = Boolean(native) && native !== shown

  useEffect(() => {
    if (!needed) return
    let alive = true
    let timer
    async function refresh() {
      clearTimeout(timer)
      let data = rates.get(key)
      try {
        if (!data || data.expires <= Date.now()) data = await loadRate(native, shown)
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

  const original = { rate: 1, currency: native || null }
  if (!needed || result?.key !== key) return original
  const data = result.data
  if (data.failed) return { ...original, stale: true, note: 'Change indisponible · devise d’origine' }
  return { rate: data.rate, currency: shown, stale: data.stale,
    note: `Change ${native}/${shown} du ${data.date}${data.stale ? ' · taux périmé' : ''}` }
}
