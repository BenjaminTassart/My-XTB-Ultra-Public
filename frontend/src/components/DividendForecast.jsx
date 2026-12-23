import React, { useState } from 'react'
import { dividendForecast } from '../dividendForecast.js'
import { money, pct } from '../format.js'

function label(month) {
  return new Date(month + '-01T00:00:00Z').toLocaleDateString('fr-FR', {
    month: 'short', year: 'numeric', timeZone: 'UTC'
  })
}

export default function DividendForecast({ items, today }) {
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
        {positions.map(p => <p key={p.symbol}><strong>{p.symbol} · {pct(p.yieldOnCost)}</strong><br />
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
  </section>
}
