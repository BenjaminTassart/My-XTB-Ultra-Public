import type { Lot } from '../marketTypes.ts'
import { useState } from 'react'
import { api } from '../api.ts'
import { dividendForecast } from '../dividendForecast.ts'
import { money, pct } from '../format.ts'
import { Skeleton } from './UI.tsx'
import Logo from './Logo.tsx'

function Announcements({ symbols }: {
  symbols: string[]
}) {
  const [selected, select] = useState('')
  const [result, setResult] = useState<{symbol: string, error?: string, items: {payment: string, declared: string}[]} | null>(null)
  const [loading, setLoading] = useState(false)
  const symbol = symbols.includes(selected) ? selected : symbols[0]
  if (!symbol) return null
  async function load() {
    setLoading(true)
    setResult(null)
    try {
      setResult(await api.request('/dividends/' + encodeURIComponent(symbol)))
    } catch (e) { if (!(e instanceof Error)) throw e;
      setResult({ symbol, items: [], error: e.message })
    } finally {
      setLoading(false)
    }
  }
  const formatDay = (day: string) => day.split('-').reverse().join('/')
  return <details>
    <summary>Paiements annoncés selon FMP</summary>
    <p className="muted">Consultation sur demande, en cache pendant 24 h. Ces dates ne garantissent pas un versement sur ton compte et ne modifient ni les estimations ni le journal.</p>
    <label>Titre détenu<select className="input" disabled={loading} value={symbol}
      onChange={e => { select(e.target.value); setResult(null) }}>
      {symbols.map(s => <option key={s}>{s}</option>)}
    </select></label>
    <button type="button" className="btn" disabled={loading} onClick={load}>
      {loading ? 'Recherche…' : 'Consulter les annonces'}
    </button>
    {loading && <Skeleton label="Chargement des annonces…" />}
    <div aria-live="polite">{result?.symbol === symbol && (result.error
      ? <p className="down">{result.error}</p>
      : result.items.length ? result.items.map((row) =>
        <p key={row.payment + row.declared}>Paiement prévu le <strong>{formatDay(row.payment)}</strong> · annoncé le {formatDay(row.declared)}</p>)
        : <p>Aucune annonce à venir avec des dates complètes pour {symbol}.</p>)}</div>
  </details>
}

function label(month: string) {
  return new Date(month + '-01T00:00:00Z').toLocaleDateString('fr-FR', {
    month: 'short', year: 'numeric', timeZone: 'UTC'
  })
}

export default function DividendForecast({ items, today }: {
  items: Lot[], today: string
}) {
  const groups = dividendForecast(items, today)
  const [unit, setUnit] = useState('')
  const group = groups.find(g => g.currency === unit) || groups[0]
  if (!group) return null
  const { currency, active, covered, excluded, annual, monthly, positions, years } = group
  const peak = Math.max(...monthly.map(m => m.total))
  return <section className="card pad forecast">
    <h2>Dividendes prévisionnels</h2>
    {groups.length > 1 && <div className="chips">{groups.map(g =>
      <button key={g.currency} className="chip" aria-pressed={g.currency === currency}
        onClick={() => setUnit(g.currency)}>{g.currency}</button>)}</div>}
    {covered > 0 ? <>
      <p className="muted">Estimation nette · {label(monthly[0].month)} – {label(monthly[11].month)}</p>
      <strong className="price">{money(annual, currency)}</strong>
      <p>Soit {money(annual / 12, currency)} par mois en moyenne.</p>
      <p className="muted">{covered} lot(s) sur {active} avec versements utilisables. Montants estimés à partir du journal, sans confirmation des entreprises.</p>
      <details>
        <summary>Calendrier estimé sur 12 mois</summary>
        {monthly.map(({ month, total, entries }) => <div key={month} className="forecast-month">
          <div className="head-row"><time dateTime={month}>{label(month)}</time>
            <strong>{entries.size ? money(total, currency) : '—'}</strong></div>
          <div className="meter" aria-hidden="true"><i style={{ width: (peak ? total / peak * 100 : 0) + '%' }} /></div>
          {entries.size > 0 && <small className="muted">{[...entries].map(([symbol, value]) =>
            symbol + ' ' + money(value, currency)).join(' · ')}</small>}
        </div>)}
        <small className="muted">Un tiret indique un mois sans versement de référence.</small>
      </details>
      <details>
        <summary>Rendement estimé sur coût d’achat</summary>
        {positions.map(p => <p key={p.symbol}>
          <strong className="ticker"><Logo symbol={p.symbol} compact />{p.symbol} · {pct(p.yieldOnCost)}</strong>
          {money(p.amount, currency)} estimés pour {money(p.cost, currency)} de coût restant.</p>)}
        <small className="muted">Seuls les lots ayant un versement de référence sont inclus. Le coût restant comprend les frais d’achat.</small>
      </details>
      <p className="muted">Chaque paiement net des 12 derniers mois, mois en cours inclus, est reporté un an plus tard au prorata des titres restants. Un paiement exceptionnel peut surestimer le résultat. Le dernier mois projeté a une base encore incomplète.</p>
    </> : <p className="muted">Estimation indisponible en {currency}. Il faut un lot ouvert avec un achat daté et un dividende saisi au cours des 12 derniers mois.</p>}
    {excluded > 0 && <p className="muted">{excluded} versement(s) écarté(s) car la quantité détenue à la date du versement est incertaine.</p>}
    {years.length > 0 && <details>
      <summary>Évolution des encaissements nets</summary>
      {years.map(({ year, net, change }) => <p key={year}><strong>{year}</strong> · {money(net, currency)}
        {change != null && ' · ' + (change > 0 ? '+' : '') + pct(change)}</p>)}
      <small className="muted">Années civiles terminées, lots clôturés inclus. Les variations dépendent des quantités détenues et des paiements saisis. Elles ne mesurent pas la croissance du dividende par action.</small>
    </details>}
    <Announcements key={currency} symbols={[...new Set(items.filter(lot => lot.quantity > 0 && lot.currency === currency).map(lot => lot.symbol))].sort()} />
  </section>
}
