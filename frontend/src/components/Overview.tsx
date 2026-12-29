import type { Lot, Holdings, Valuation } from '../marketTypes.ts'
import { Empty, InfoTip } from './UI.tsx'
import { Concentration } from './Risk.tsx'
import Logo from './Logo.tsx'
import { useId, useState } from 'react'
import { allocation, dividends, timeline } from '../dashboard.ts'
import { money, pct } from '../format.ts'

function date(day: string, options: Intl.DateTimeFormatOptions = { dateStyle: 'medium' }) {
  return new Date(day).toLocaleDateString('fr-FR', { ...options, timeZone: 'UTC' })
}

export function Balance({ items, currency, onStart }: {
  items: Valuation[], currency: string,
  onStart?: () => void
}) {
  const id = useId()
  const [selected, select] = useState<string | null>(null)
  const [titlesOnly, setTitlesOnly] = useState(false)
  const totals = items.filter(i => i.net_value != null)
  const net = !titlesOnly && totals.length > 0
  const points = timeline(net ? totals.map(i => ({ ...i, value: i.net_value! })) : items)
  const point = points.find(p => p.day === selected) || points.at(-1)
  if (!point) return <div className="intro">
    <Empty action={onStart && 'Ouvrir l’historique'} onClick={onStart}>
      Enregistre un premier relevé en {currency} pour suivre ton portefeuille.
    </Empty>
  </div>
  const path = points.map(p => p.x + ',' + p.y).join(' ')
  return <>
    {totals.length > 0 && <button className="chip" onClick={() => setTitlesOnly(v => !v)}>
      {net ? 'Afficher les titres seuls' : 'Inclure les liquidités suivies'}
    </button>}
    <div className="price">{money(point.value, currency)}</div>
    <div className="muted">Relevé {point.source === 'reconstructed' ? 'reconstitué ' : point.source === 'close' ? 'de clôture ' : ''}du {date(point.day)} · {net ? 'avec liquidités suivies' : 'hors espèces'}</div>
    {points.length > 1 ? <>
      <svg className="balance" viewBox="0 0 500 126" preserveAspectRatio="none" aria-hidden="true">
        <defs><linearGradient id={id} x2="0" y2="1">
          <stop stopColor="currentColor" stopOpacity=".32" />
          <stop offset="1" stopColor="currentColor" stopOpacity="0" />
        </linearGradient></defs>
        <path d="M0 6H500 M0 60H500 M0 114H500" stroke="var(--border)" strokeDasharray="4 5"/>
        <polygon points={'0,126 ' + path + ' 500,126'} fill={'url(#' + id + ')'}/>
        <polyline points={path} fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinejoin="round" vectorEffect="non-scaling-stroke"/>
        <path d={`M${point.x} 0V126`} stroke="currentColor" strokeDasharray="3 4"/>
        <circle cx={point.x} cy={point.y} r="5" fill="currentColor" stroke="var(--surface)" strokeWidth="2"/>
      </svg>
      <label className="record">Relevé
        <select value={point.day} onChange={e => select(e.target.value)}>
          {points.slice().reverse().map(p => <option key={p.day} value={p.day}>{date(p.day)}</option>)}
        </select>
      </label>
      <InfoTip title="Lire la valorisation">
        <p>Les relevés commencent le {date(points[0].day)}. Les {net ? 'versements et retraits' : 'achats et ventes'} sont inclus.</p>
        <p>Retrouve les rendements dans l’onglet Activité du portefeuille.</p>
      </InfoTip>
    </> : <p className="muted">Le graphique apparaîtra au deuxième jour enregistré.</p>}
  </>
}

const colors = ['var(--text)', '#8299bc', '#a999cc', '#748586', '#aa91a0', '#7481aa']
export function Allocation({ data }: {
  data: Holdings
}) {
  const rows = allocation(data)
  if (!rows.length) return null
  let offset = 0
  const stops = rows.map(({ weight }, i) => {
    const start = offset
    offset += weight * 100
    return colors[i % colors.length] + ' ' + start + '% ' + offset + '%'
  })
  return <section className="distribution">
    <h2>Répartition par titre</h2>
    <div className="split">
      <div className="ring" aria-hidden="true" style={{ background: 'conic-gradient(' + stops.join(',') + ')' }}>
        <strong>{rows.length}<small>{rows.length === 1 ? 'titre' : 'titres'}</small></strong>
      </div>
      <div>{rows.map((row, i) => <div className="detail" key={row.symbol}>
        <i style={{ background: colors[i % colors.length] }}/><Logo symbol={row.symbol} compact /><b>{row.symbol}</b>
        <span>{money(row.value, data.currency)}</span>{pct(row.weight, 1)}
      </div>)}</div>
    </div>
    <Concentration data={data} />
  </section>
}

export function Calendar({ items }: {
  items: Lot[]
}) {
  const today = new Date().toISOString().slice(0, 7)
  const [month, setMonth] = useState(today)
  const { events, totals } = dividends(items, month)
  const first = month + '-01'
  function move(delta: number) {
    const d = new Date(first)
    d.setUTCMonth(d.getUTCMonth() + delta)
    setMonth(d.toISOString().slice(0, 7))
  }
  return <section className="card pad calendar">
    <h2>Dividendes encaissés</h2>
    <div className="head-row">
      <button className="chip" aria-label="Mois précédent" onClick={() => move(-1)}>‹</button>
      <strong aria-live="polite">{date(first, { month: 'long', year: 'numeric' })}</strong>
      <button className="chip" aria-label="Mois suivant" disabled={month >= today} onClick={() => move(1)}>›</button>
    </div>
    {events.length ? <>
      <strong>{Array.from(totals, ([c, v]) => money(v, c)).join(' · ')}</strong>
      <small className="muted"> après frais</small>
      {events.map((e, i) => <div key={i} className="detail">
        <time dateTime={e.day}>{date(e.day, { day: 'numeric', month: 'short' })}</time>
        <Logo symbol={e.symbol} compact /><b>{e.symbol}</b><span>{money(e.net, e.currency)}</span>
      </div>)}
    </> : <p className="muted">Aucun dividende saisi dans le journal ce mois-ci.</p>}
    {month !== today && <button className="link" onClick={() => setMonth(today)}>Revenir au mois en cours</button>}
  </section>
}
