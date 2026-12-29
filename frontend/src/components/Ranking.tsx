type Track = {source: string, start: number, finish: number, change: number}
type Ranked = {
  symbol: string, name: string, sector?: string, date: string, source: string, price: number, ratios_at?: number,
  scores: Record<string, number>, profiles: Record<string, number>, facts: Record<string, number | null>
}
type Batch = {
  at: number, day: string, method: string, due: number[],
  items: (Ranked & {results: Record<number, {date: string, relative: number, stock: Track, index: Track}>})[]
}
type RankingData = {items: Ranked[], as_of: string, method: string, universe: number, past: Batch[]}
import { useEffect, useState } from 'react'
import { api } from '../api.ts'
import { num, pct, quantity } from '../format.ts'

const scores = {
  valuation: 'Valorisation', growth: 'Croissance estimée (PEG et ROE)', momentum: 'Momentum',
  risk: 'Risque (élevé si proche de 100)', liquidity: 'Liquidité', quality: 'Couverture des données',
}
const profiles: Record<string, string[]> = {
  value: ['Décote et croissance', 'Moyenne des scores de valorisation et de croissance. Les quatre ratios doivent être positifs et collectés depuis moins de 24 h.'],
  trend: ['Amélioration de tendance', 'Clôture au-dessus de la MM20 en hausse. Le score augmente avec l’écart à cette moyenne.'],
  compression: ['Compression de volatilité', 'Baisse relative de la volatilité sur 20 séances par rapport aux 20 précédentes.'],
  volume: ['Volume inhabituel', 'Volume au moins égal à 1,5 fois la moyenne des 20 séances précédentes. Quatre fois la moyenne donne 100.'],
  rebound: ['Rebond technique', 'Séance positive après un recul d’au moins 5 % depuis le sommet des 20 clôtures précédentes. Le score combine recul et rebond.'],
}
const facts: Record<string, string> = {
  per: 'PER', pb: 'Cours / actif net', roe: 'ROE', peg: 'PEG', return21: 'Variation sur 21 séances',
  volatility20: 'Volatilité annualisée sur 20 séances', previousVol: 'Volatilité précédente',
  mm20: 'MM20', previous20: 'MM20 précédente', turnover: 'Volume moyen en USD sur 20 séances',
  volumeRatio: 'Volume / moyenne', draw: 'Recul avant rebond', bounce: 'Rebond',
}
const percentages = ['roe', 'return21', 'volatility20', 'previousVol', 'draw', 'bounce']
const stamp = (t: number) => new Date(t * 1000).toLocaleString('fr-FR')

function Evidence({ row }: {
  row: Ranked
}) {
  return <>
    <p>{row.name} · {row.sector || 'Secteur inconnu'}</p>
    <p className="muted">{row.date ? row.date + ' · ' + row.source + ' · ' + quantity(row.price) + ' USD' : 'Clôture indisponible'}
      <br />{row.ratios_at ? 'Ratios FMP collectés le ' + stamp(row.ratios_at) : 'Ratios récents indisponibles'}</p>
    <dl>{Object.entries(scores).map(([id, label]) => <div key={id}><dt>{label}</dt><dd>{num(row.scores[id], 1)}</dd></div>)}</dl>
    <h4>Chiffres utilisés</h4>
    <dl>{Object.entries(row.facts).map(([key, value]) => <div key={key}>
      <dt>{facts[key]}</dt><dd>{percentages.includes(key) ? pct(value) : num(value)}</dd>
    </div>)}</dl>
  </>
}

function Results({ past }: {
  past: Batch[]
}) {
  if (!past.length) return <p>Aucune sélection enregistrée. La rotation en séance attend au moins un titre admissible.</p>
  return <>
    <p>Les résultats comparent les clôtures en USD à partir de la clôture du jour de sélection. Une séance absente suspend la mesure. Écarts en points de pourcentage, hors frais et dividendes.</p>
    {[1, 5, 21].map(n => {
      const due = past.filter(b => b.due.includes(n)).flatMap(b => b.items)
      const measured = due.map(r => r.results[n]).filter(Boolean)
      const wins = measured.filter(r => r.relative > 0).length
      return <p key={n}><strong>J+{n} · {measured.length}/{due.length} mesurés</strong>
        {!!measured.length && <> · {pct(wins / measured.length, 1)} devant SPY · {measured.length - wins} à égalité ou derrière · écart moyen {num(100 * measured.reduce((s, r) => s + r.relative, 0) / measured.length)} pts</>}</p>
    })}
    {past.map(batch => <details key={batch.day}>
      <summary>{batch.day} · {batch.method} · {batch.items.map(r => r.symbol).join(', ')}</summary>
      <p>Tendance · classement du {stamp(batch.at)}</p>
      {batch.items.map(row => <div key={row.symbol}>
        <details><summary>{row.symbol} · {num(row.profiles.trend, 1)}/100</summary><Evidence row={row} /></details>
        {[1, 5, 21].map(n => {
          const r = row.results[n]
          return <p key={n}><strong>J+{n}</strong> · {r
            ? <>{r.date} · {num(100 * r.relative)} pts<br />
              {row.symbol} ({r.stock.source}) · {quantity(r.stock.start)} → {quantity(r.stock.finish)} · {pct(r.stock.change)}<br />
              SPY ({r.index.source}) · {quantity(r.index.start)} → {quantity(r.index.finish)} · {pct(r.index.change)}</>
            : batch.due.includes(n) ? 'Données incomplètes' : 'En attente'}</p>
        })}
      </div>)}
    </details>)}
  </>
}

function Research({ data, onOpen }: {
  data: RankingData, onOpen: (value: string) => void
}) {
  const [profile, setProfile] = useState('trend')
  const [limit, setLimit] = useState(10)
  const value = (r: Ranked) => r.profiles[profile] ?? r.scores[profile]
  const rows = data.items.filter(r => Number.isFinite(value(r))).sort((a, b) =>
    (profile === 'risk' ? 1 : -1) * (value(a) - value(b)) || a.symbol.localeCompare(b.symbol, 'en'))
  return <>
    <p className="muted">{data.as_of} · {data.method} · Actions américaines en USD. Classement descriptif sans recommandation.</p>
    <label>Profil de recherche<select className="input" value={profile} onChange={e => { setProfile(e.target.value); setLimit(10) }}>
      <optgroup label="Profils">{Object.entries(profiles).map(([id, [label]]) => <option key={id} value={id}>{label}</option>)}</optgroup>
      <optgroup label="Scores">{Object.entries(scores).map(([id, label]) => <option key={id} value={id}>{label}</option>)}</optgroup>
    </select></label>
    <p>{profiles[profile]?.[1] || 'Scores sur 100. Le risque est trié du plus faible au plus élevé. Chaque dimension disponible ajoute 20 points de couverture.'}</p>
    <p role="status">{rows.length} sur {data.universe} titres · données absentes ou périmées exclues du calcul concerné.</p>
    {rows.slice(0, limit).map(row => <details key={profile + row.symbol}>
      <summary><span>{row.symbol} · {row.name}</span><strong>{num(value(row), 1)}/100</strong></summary>
      <Evidence row={row} />
      <button className="btn" onClick={() => onOpen(row.symbol)}>Voir la fiche de {row.symbol}</button>
    </details>)}
    {rows.length > limit && <button className="btn" onClick={() => setLimit(limit + 10)}>Afficher la suite</button>}
    <h3>Sélections quotidiennes</h3>
    <p>Première rotation admissible en séance. Trois titres en tendance au maximum, hors favoris, un par secteur. Seuls les historiques déjà en mémoire sont analysés. Jusqu’à 90 sélections récentes.</p>
    <Results past={data.past} />
  </>
}

export default function Ranking({ onOpen }: {
  onOpen: (value: string) => void
}) {
  const [open, setOpen] = useState(false)
  const [attempt, retry] = useState(0)
  const [data, setData] = useState<RankingData | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    if (!open) return
    let active = true
    setError('')
    setData(null)
    api.request('/screener/ranking').then(d => { if (active) setData(d) })
      .catch(e => { if (active) setError(e.message) })
    return () => { active = false }
  }, [open, attempt])
  return <details className="card pad ranking" onToggle={e => setOpen(e.currentTarget.open)}>
    <summary>Screener intelligent</summary>
    {open && (error ? <p role="alert">{error}</p> : data ? <Research data={data} onOpen={onOpen} /> : <p>Calcul du classement…</p>)}
    {open && <button className="btn" onClick={() => retry(n => n + 1)}>Relire les données locales</button>}
  </details>
}
