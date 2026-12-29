import type { SearchBudget } from '../contracts.ts'
import type { Listing } from '../catalog.ts'
import { useState } from 'react'
import { api } from '../api.ts'
import { compact, money, num, pct, signedPct, trend } from '../format.ts'
import QuoteInfo from './QuoteInfo.tsx'
import Icon from './Icon.tsx'

const indicators: Record<string, [string, (v: number) => string]> = {
  per: ['PER', num], pb: ['P/B', num], peg: ['PEG', num], roe: ['ROE', pct],
  netMargin: ['Marge nette', pct], dividendYield: ['Dividende', pct],
}
const priority: Record<string, string[]> = {
  value: ['per', 'pb'], growth: ['peg', 'roe'], margin: ['netMargin'], dividend: ['dividendYield'],
}
const problems: Record<string, string> = {
  old: 'cours ancien', undated: 'cotation non vérifiable', payant: 'hors offre gratuite',
  quota: 'budget ou quota atteint', closed: 'séance terminée', config: 'fournisseur indisponible',
  reseau: 'réponse indisponible', inconnu: 'titre introuvable',
}
const day = (stamp: number) => new Date(stamp * 1000).toLocaleDateString('fr-FR')

export function MarketValue({ item }: {
  item: Listing
}) {
  const quote = item.quote
  if (quote) return <>
    {quote.price != null && <b>{money(quote.price, quote.currency)}</b>}
    {quote.changePercent != null && <small className={trend(quote.changePercent)}>{signedPct(quote.changePercent)}</small>}
  </>
  if (item.marketCap != null) return <><b>{compact(item.marketCap)} $</b><small className="muted">Capitalisation</small></>
  return <Icon name="arrow" />
}

export function MarketDetails({ item, preset }: {
  item: Listing, preset: string
}) {
  const { ratios, quote } = item
  const keys = ratios && (priority[preset] || Object.keys(indicators).filter(k => ratios[k] != null).slice(0, 2))
  const cap = item.marketCap != null && quote ? 'Capitalisation ' + compact(item.marketCap) + ' $' : ''
  return <>
    {quote && <QuoteInfo data={{ ...quote, quote_source: quote.source }} />}
    {(item.updated_at ?? 0) > 0 && <small className="muted">{[item.country && 'Siège ' + item.country, cap, day(item.updated_at!)].filter(Boolean).join(' · ')}</small>}
    {ratios && keys && keys.length > 0 && <small>
      {keys.map((k: string) => indicators[k][0] + ' ' + indicators[k][1](ratios[k])).join(' · ')}
      <span className={item.fiscal_end || item.ratios_fresh ? 'muted' : 'warning'}>
        {item.fiscal_end ? ' · Exercice ' + item.fiscal_end.slice(0, 4) + (item.income_basis ? ' · ' + item.income_basis : '')
          : ' · FMP ' + day(item.ratios_at!) + (item.ratios_fresh ? '' : ' · Ratios anciens')}
      </span>
    </small>}
    {(item.outdated || item.refresh_error) && <small className="warning">
      {item.refresh_error ? 'Actualisation du classement en échec' : 'Capitalisation à actualiser'}
    </small>}
  </>
}

export default function MarketPanel({ results, page, meta, reload }: {
  results: Listing[], page: Listing[],
  meta: SearchBudget, reload: () => void
}) {
  const [picked, pick] = useState<string[]>([])
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const symbols = picked.filter(s => page.some(r => r.symbol === s))
  const quotes = results.filter(r => r.quote).length
  const ratios = results.filter(r => r.ratios).length
  const session = meta.session!
  function toggle(symbol: string) {
    setNotice('')
    pick(symbols.includes(symbol) ? symbols.filter(s => s !== symbol) : [...symbols, symbol])
  }
  async function load() {
    setBusy(true); setNotice('')
    try {
      const result = await api.request('/screener/quotes', { method: 'POST', body: { symbols } })
      if (result.busy) return setNotice('Une actualisation est déjà en cours.')
      if (result.market_closed) setNotice('Séance terminée. Aucun appel consommé.')
      else {
        const failed = Object.entries(result.statuses).filter(([, status]) => status !== 'ok')
        setNotice([symbols.length - failed.length + ' sur ' + symbols.length + ' à jour',
          result.calls + (result.calls > 1 ? ' appels' : ' appel'),
          ...failed.map(([s, status]) => s + ' (' + (problems[String(status)] || 'indisponible') + ')')].join(' · '))
        pick([])
      }
      reload()
    } catch (e) { if (!(e instanceof Error)) throw e; setNotice(e.message) } finally { setBusy(false) }
  }
  return <details className="market-panel">
    <summary>{session.open ? 'Charger des cours' : 'Cours et ratios disponibles'}
      <small className="muted">{quotes} cotation{quotes > 1 ? 's' : ''} · {ratios} titre{ratios > 1 ? 's' : ''} avec ratios</small>
    </summary>
    <p>Les compteurs portent sur tous les résultats. Les cotations datées peuvent être anciennes. À Londres, seule la variation est affichée.</p>
    {session.open ? <>
      <p>Choisis jusqu’à cinq titres de cette page. Chaque cours utilise au maximum un appel, sans charger de ratios.</p>
      <p className="muted">Appels de recherche du jour · FMP {meta.daily_calls}/{meta.daily_budget} · Alpha Vantage {meta.av_daily_calls}/{meta.av_daily_budget}</p>
      <div className="chips" role="group" aria-label="Cours à charger">
        {page.map(({ symbol }) => <button key={symbol} className="chip" aria-pressed={symbols.includes(symbol)}
          disabled={busy || (symbols.length === 5 && !symbols.includes(symbol))} onClick={() => toggle(symbol)}>{symbol}</button>)}
      </div>
      <button className="btn primary" disabled={!symbols.length || busy} onClick={load}>
        {busy ? 'Chargement…' : 'Charger les cours (' + symbols.length + '/5)'}
      </button>
    </> : <p className="muted">Tu pourras charger jusqu’à cinq cours à partir du {new Date(session.opens_at * 1000).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })}. Tu peux déjà ouvrir une fiche.</p>}
    {notice && <p role="status">{notice}</p>}
  </details>
}
