import { Difference } from './QuoteComparison.tsx'
import type { Stock } from '../contracts.ts'
import { useEffect, useState } from 'react'
import { money } from '../format.ts'

const messages = {
  waiting: 'En attente d’une transaction récente sur IEX.',
  expired: 'Session expirée. Reconnecte-toi pour reprendre le suivi.',
  refused: 'Alpaca a refusé la connexion ou le titre. Vérifie les clés et les droits IEX.',
  busy: 'Un autre suivi IEX est déjà ouvert.',
  unavailable: 'Flux indisponible. Le cours habituel reste affiché.',
}

export default function IexQuote({ stock }: { stock: Stock }) {
  const { symbol } = stock
  const [active, setActive] = useState(false)
  const [message, setMessage] = useState('')
  const [tick, setTick] = useState<{ price: number, time: number } | null>(null)

  useEffect(() => {
    if (!active) return
    let source: EventSource | undefined
    let expiry: ReturnType<typeof setTimeout>
    let retry: ReturnType<typeof setTimeout>
    let attempts = 0
    let latest = 0
    function close() {
      source?.close()
      source = undefined
      clearTimeout(expiry)
      clearTimeout(retry)
    }
    function stop(reason: string) {
      close()
      setActive(false)
      setTick(null)
      setMessage(reason)
    }
    function connect() {
      const feed = source = new EventSource('/api/iex/' + encodeURIComponent(symbol))
      feed.onmessage = event => {
        if (feed !== source) return
        let row
        try { row = JSON.parse(event.data) } catch { return stop(messages.unavailable) }
        switch (row?.state) {
          case 'waiting': return setMessage(messages.waiting)
          case 'busy': return stop(messages.busy)
          case "finished": return stop("Suivi terminé après cinq minutes.")
          case 'expired': return stop(messages.expired)
          case 'refused': return stop(messages.refused)
          case 'trade': break
          default: return stop(messages.unavailable)
        }
        const stamp = row.time * 1000
        const age = Date.now() - stamp
        if (!Number.isFinite(row.price) || row.price <= 0 || !Number.isFinite(row.time) ||
            stamp <= latest || age > 30000 || age < -2000) return
        latest = stamp
        attempts = 0
        setTick({ price: row.price, time: stamp })
        setMessage(messages.waiting)
        clearTimeout(expiry)
        expiry = setTimeout(() => setTick(null), 30000 - age)
      }
      feed.onerror = () => {
        if (feed !== source) return
        close()
        setTick(null)
        if (++attempts > 3) return stop(messages.unavailable)
        setMessage('Connexion interrompue. Nouvelle tentative…')
        retry = setTimeout(connect, 1000 * 2 ** attempts + Math.random() * 500)
      }
    }
    const hide = () => { if (document.hidden) stop('Suivi arrêté en arrière-plan.') }
    document.addEventListener('visibilitychange', hide)
    const limit = setTimeout(() => stop('Suivi terminé après cinq minutes.'), 300000)
    connect()
    return () => {
      clearTimeout(limit)
      document.removeEventListener('visibilitychange', hide)
      close()
    }
  }, [symbol, active])

  return <section aria-label="Alpaca IEX" className="stack">
    <button className="btn" aria-pressed={active} onClick={() => {
      setTick(null)
      setMessage(active ? '' : 'Connexion à Alpaca…')
      setActive(!active)
    }}>{active ? 'Arrêter le suivi IEX' : 'Suivre sur IEX pendant 5 min'}</button>
    {tick ? <div>Alpaca IEX · <strong>{money(tick.price, 'USD', 4)}</strong> · {new Date(tick.time).toLocaleTimeString('fr-FR')}</div>
      : message && <small role="status">{message}</small>}
    {tick && <Difference stock={stock} peer={{ symbol, source: "iex", currency: "USD", price: tick.price, market_time: new Date(tick.time).toISOString() }} />}
    {active && <small className="muted">Transactions IEX uniquement, en USD. Sans effet sur les alertes et le portefeuille.</small>}
  </section>
}
