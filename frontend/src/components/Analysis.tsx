import type { ResearchData, ResearchItem } from '../contracts.ts'
import type { PriceHistory } from '../marketTypes.ts'
import { useEffect, useMemo, useState } from 'react'
import { api } from '../api.ts'
import { technicalInput } from '../analysisInput.ts'
import { num, pct } from '../format.ts'

const roles: Record<string, string> = {
  technical: 'Technique', fundamental: 'Fondamentaux', news: 'Actualités',
  counter: 'Point de vue contradictoire', facts: 'Faits à vérifier',
  hypotheses: 'Hypothèses', uncertainties: 'Incertitudes',
}
const labels: Record<string, string> = {
  rsi14: 'RSI 14', return21: 'Variation sur 21 séances', volatility20: 'Volatilité annualisée sur 20 séances',
  drawdown63: 'Baisse maximale sur 63 séances', distance50: 'Écart à la MM50', distance200: 'Écart à la MM200',
  trend: 'Tendance', revenue: 'Chiffre d’affaires', netIncome: 'Résultat net', eps: 'Bénéfice par action',
  per: 'PER', pb: 'Cours / actif net', peg: 'PEG', roe: 'Rentabilité des capitaux propres',
  netMargin: 'Marge nette', dividendYield: 'Rendement du dividende',
}
const fractions = new Set(['return21', 'volatility20', 'drawdown63', 'distance50', 'distance200', 'roe', 'netMargin', 'dividendYield'])
const missing: Record<string, string> = {
  technical: 'Historique absent, incomplet ou trop ancien. Charge le graphique si disponible.',
  fundamental: 'Aucun compte annuel ni ratio disponible en cache. Consulte les résultats annuels si disponibles.',
  news: 'Aucun titre de presse exploitable en cache sur les sept derniers jours.',
}

function Evidence({ item, index }: {
  item: ResearchItem, index: number
}) {
  const title = item.title || item.source
  return <article>
    <strong>[{index + 1}] {item.url?.startsWith('https://')
      ? <a href={item.url} target="_blank" rel="noreferrer">{title}</a> : title}</strong>
    <p className="muted">{item.title && item.source + ' · '}{item.collected ? 'Collecte ' : item.currency ? 'Exercice ' : ''}
      {item.date}{item.currency && ' · ' + item.currency}{item.filed && ' · Dépôt ' + item.filed}
      {item.basis && ' · ' + item.basis}</p>
    {item.topics && <p>Thèmes détectés · {item.topics.join(', ')}</p>}
    {item.values && <dl>{Object.entries(item.values).map(([key, value]) => <div key={key}>
      <dt>{labels[key]}</dt><dd>{key === 'trend' ? String(value) : typeof value === 'number' ? (fractions.has(key) ? pct(value) : num(value)) : '—'}</dd>
    </div>)}</dl>}
  </article>
}

function Dossier({ symbol, history }: {
  symbol: string, history: PriceHistory | null
}) {
  const technical = useMemo(() => technicalInput(history), [history])
  const [data, setData] = useState<ResearchData | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [attempt, retry] = useState(0)
  const path = '/analysis/' + encodeURIComponent(symbol)
  useEffect(() => {
    let active = true
    setData(null)
    setError('')
    setBusy(true)
    api.request(path, { method: 'POST', body: { technical } })
      .then(d => { if (active) setData(d) })
      .catch(e => { if (active) setError(e.message) })
      .finally(() => { if (active) setBusy(false) })
    return () => { active = false }
  }, [path, technical, attempt])

  async function generate() {
    setBusy(true)
    setError('')
    try {
      setData(await api.request(path, { method: 'POST', body: {
        technical, generate: true, fingerprint: data?.fingerprint,
      } }))
    } catch (e) { if (!(e instanceof Error)) throw e;
      setError(e.message)
    } finally { setBusy(false) }
  }

  const analysis = data?.analysis
  return <>
    {busy && <p role="status">{data ? 'Analyse en cours…' : 'Lecture des données disponibles…'}</p>}
    {error && <p role="alert" className="warning">{error}</p>}
    {data && <>
      <h3>Chiffres et sources</h3>
      {Object.keys(missing).map(role => <details key={role}>
        <summary>{roles[role]} · {data.items.filter(item => item.role === role).length}</summary>
        {data.items.map((item, index) => item.role === role && <Evidence key={index} item={item} index={index} />)}
        {!data.items.some(item => item.role === role) && <p className="muted">{missing[role]}</p>}
      </details>)}
      {!data.items.length ? <p>Aucune donnée exploitable. Aucun appel IA.</p> : analysis ? <>
        <h3>Commentaires générés par IA</h3>
        <p>{analysis.model} · {new Date(analysis.generated_at * 1000).toLocaleString('fr-FR')}
          {analysis.cached && ' · Analyse enregistrée'}</p>
        <p className="muted">Vérifie les commentaires dans les sources. Les thèmes de presse sont déduits des titres uniquement. Aucune recommandation d’investissement.</p>
        {Object.entries(roles).map(([role, label]) => analysis.sections[role] && <article key={role}>
          {role === 'facts' && <h3>Synthèse</h3>}
          <strong>{label}</strong>
          <p>{analysis.sections[role]}</p>
          <small className="muted">Sources {data.items.map((item, i) => (!missing[role] || item.role === role) && '[' + (i + 1) + ']').filter(Boolean).join(' ')}</small>
        </article>)}
      </> : <>
        <p>Un appel à {data.model} pour tous les rôles disponibles. Seuls les indicateurs, chiffres publics, devises, dates et thèmes de presse sont transmis. Aucun montant du portefeuille.</p>
        <p className="muted">Budget Gemini partagé · {data.used}/{data.limit} appels utilisés aujourd’hui (UTC).</p>
        {!data.configured ? <p>Gemini non configuré. Les sources restent accessibles.</p>
          : data.used >= data.limit ? <p>Budget quotidien épuisé.</p>
          : <button className="btn primary" disabled={busy || !!error} onClick={generate}>Générer avec Gemini</button>}
      </>}
    </>}
    <button className="btn" disabled={busy} onClick={() => retry(n => n + 1)}>Relire les sources</button>
  </>
}

export default function Analysis({ symbol, history }: {
  symbol: string, history: PriceHistory | null
}) {
  const [open, setOpen] = useState(false)
  return <details className="multi-analysis" onToggle={e => setOpen(e.currentTarget.open)}>
    <summary>Analyse IA multi-rôles</summary>
    {open && <Dossier key={symbol + (history ? '-history' : '')} symbol={symbol} history={history} />}
  </details>
}
