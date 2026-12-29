import { useEffect, useState } from 'react'
import { api } from '../api.ts'
import type { Stock } from '../contracts.ts'
import { money, signedPct } from '../format.ts'
import { compareQuotes, type Peer } from '../quoteComparison.ts'

const clock = (stamp: number) => new Date(stamp).toLocaleTimeString('fr-FR')
const timing = 'Horaires trop éloignés ou cours à actualiser.'

export function Difference({ stock, peer }: { stock: Stock, peer: Peer }) {
  const [, refresh] = useState(0)
  useEffect(() => {
    const id = setInterval(() => refresh(n => n + 1), 15000)
    return () => clearInterval(id)
  }, [])
  const result = compareQuotes(stock, peer)
  const source = peer.source === 'iex' ? 'Alpaca IEX' : 'Twelve Data'
  const reference = stock.quote_source === 'fmp' ? 'FMP' : 'Twelve Data'
  if (!result) return <small className="muted">{source} · {timing}</small>
  return <details>
    <summary className={result.warning ? 'warning' : 'muted'}>
      {result.warning ? 'Écart à vérifier' : 'Écart de cours'} · {signedPct(result.gap)} · {source} / {reference}
    </summary>
    <small>
      {reference} · {money(stock.price, 'USD', 4)} à {clock(result.primary)}<br />
      {source} · {money(peer.price, 'USD', 4)} à {clock(result.secondary)}<br />
      Écart relatif au cours {reference}, signalé dès 1 % en valeur absolue.
      Les horaires et les marchés peuvent différer. Aucun changement du portefeuille ou des alertes.
    </small>
  </details>
}

type Reply = (Peer & { status: 'ok' }) | { status: 'quota' | 'timing' | 'unavailable' }

export default function QuoteComparison({ stock }: { stock: Stock }) {
  const [reply, setReply] = useState<Reply | null>(null)
  useEffect(() => {
    let current = true
    api.request('/stock/' + encodeURIComponent(stock.symbol) + '/peer')
      .then(data => { if (current) setReply(data ?? { status: 'unavailable' }) })
      .catch(() => { if (current) setReply({ status: 'unavailable' }) })
    return () => { current = false }
  }, [stock.symbol])
  if (reply?.status === 'ok' && reply.source === 'twelvedata') return <Difference stock={stock} peer={reply} />
  return <small className="muted" role="status">Twelve Data · {!reply ? 'Comparaison en cours…' :
    reply.status === 'quota' ? 'Budget de comparaison indisponible.' :
    reply.status === 'timing' ? timing : 'Comparaison indisponible.'}</small>
}
