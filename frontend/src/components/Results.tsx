import type { FundamentalsData } from '../contracts.ts'
type Statement = FinancialStatement & Partial<Record<`${'eps' | 'netIncome' | 'revenue'}${'Growth' | 'YoY'}`, number>>
type Earnings = { date: string } & Record<`${'eps' | 'revenue'}${'Actual' | 'Estimated' | 'Surprise'}`, number | null>
  & Record<'epsResult' | 'revenueResult', string>
type Reports = {
  rows: Statement[], earnings: Earnings[], stale: boolean, source: string, alternative_period?: string,
  consensus_stale?: boolean, consensus_warning?: string, summary_unavailable?: string,
  summary?: { model: string, publication: string, previous: string, generated_at: number, data_changed?: boolean, legacy_prompt?: boolean, text: string },
  fundamentals?: FundamentalsData, valuation: import('../fairValue.ts').ValuationModel | null,
  archive: {month_precision?: boolean, fallback?: boolean, filed?: string, provider: string, income_basis?: string,
    note?: string, automatic?: boolean, updated?: boolean, checked?: string, url: string} | null
}
import type { FinancialStatement } from '../marketTypes.ts'
import { useEffect, useState } from 'react'
import { api } from '../api.ts'
import { money, compactMoney, signedPct, trend, num } from '../format.ts'
import { useRate } from '../currency.ts'
import { InfoTip, SegmentedControl, Skeleton } from './UI.tsx'

import StatementChart from './StatementChart.tsx'
import Fundamentals from './Fundamentals.tsx'
import { netMargin, marginChange } from '../statements.ts'

function displayDate(value: string, archive?: {month_precision?: boolean} | null) {
  if (!value) return '—'
  return (archive?.month_precision ? value.slice(0, 7) : value).split('-').reverse().join('/')
}

function Publication({ row: r, delta, archive }: {
  row: Statement, delta: ReturnType<typeof marginChange>,
  archive: {month_precision?: boolean} | null
}) {
  const margin = netMargin(r)
  const fx = useRate(archive ? null : r.currency)
  const { rate, currency, note, stale } = archive ? { rate: 1, currency: r.currency } : fx
  return <div className="card pad portfolio-item">
    <strong>{r.period === 'FY' ? 'Exercice' : r.period.replace(/^Q/, 'T')} · {displayDate(r.date, archive)} · {currency || 'devise non renseignée'}</strong>
    {note && <p className={stale ? 'warning' : 'muted'}>{note} · pour la lecture uniquement.</p>}
    {([['revenue', 'Chiffre d’affaires'], ['netIncome', 'Résultat net'], ['eps', 'Bénéfice par action dilué']] as const).map(([key, label]) => <div className="setting" key={key}>
      <span>{label}</span><span title={r[key] == null ? 'Non fourni' : money(r[key] * rate, currency, key === 'eps' ? 4 : undefined)}>
        {r[key] == null ? 'Non fourni' : key === 'eps' ? money(r[key] * rate, currency, 4) : compactMoney(r[key] * rate, currency)}
        {Number.isFinite(r[`${key}Growth` as const]) && <small className={trend(r[`${key}Growth` as const])}>
          {r.period === 'FY' ? 'Sur un an' : 'Sur un trimestre'} · {signedPct(r[`${key}Growth` as const])}
        </small>}
        {Number.isFinite(r[`${key}YoY` as const]) && <small className={trend(r[`${key}YoY` as const])}>Sur un an · {signedPct(r[`${key}YoY` as const])}</small>}
      </span>
    </div>)}
    {margin != null && <div className="setting">
      <span>Marge nette</span>
      <span>{num(margin)} %
        {delta && <small className={trend(delta.points)}>
          {delta.annual ? 'Sur un an' : 'Sur un trimestre'} · {delta.points > 0 ? '+' : ''}{num(delta.points)} pt
        </small>}
      </span>
    </div>}
  </div>
}

function SummaryText({ text }: {
  text: string
}) {
  // Rendu limité : React échappe le texte, aucun HTML fourni par le modèle n’est interprété.
  return <div style={{ lineHeight: 1.6 }}>{text.split(/\n\s*\n/).map((p, i) => <p key={i} style={{ whiteSpace: 'pre-wrap' }}>
    {p.replace(/^#{1,6}\s+/gm, '').split(/(\*\*[^*]+\*\*)/g).map((part, j) =>
      part.startsWith('**') && part.endsWith('**') ? <strong key={j}>{part.slice(2, -2)}</strong> : part)}
  </p>)}</div>
}

const labels: Record<string, string> = { beat: 'Au-dessus du consensus', miss: 'Sous le consensus', inline: 'Conforme au consensus' }
export default function Results({ symbol, annualOnly = false, hasArchive = false, openArchive = false }: {
  symbol: string, annualOnly?: boolean,
  hasArchive?: boolean, openArchive?: boolean
}) {
  const [view, setView] = useState(annualOnly || openArchive ? 'archive' : 'quarter')
  const period = view === 'archive' ? 'annual' : view
  const options: [string, string][] = [['quarter', 'Trimestres'], ['annual', 'Années']]
  if (hasArchive) options.push(['archive', 'Archives'])
  const [data, setData] = useState<Reports | null>(null)
  const [error, setError] = useState('')
  const [summaryError, setSummaryError] = useState('')
  const [busy, setBusy] = useState(false)
  const [version, setVersion] = useState(0)
  useEffect(() => {
    let alive = true
    setData(null); setError(''); setSummaryError('')
    api.request(`/results/${encodeURIComponent(symbol)}?period=${period}${view === 'archive' ? '&archive=true' : ''}`)
      .then(d => alive && setData(d)).catch(e => alive && setError(e.message))
    return () => { alive = false }
  }, [symbol, period, view, version])
  async function summarize(refresh = false) {
    setBusy(true); setSummaryError('')
    try {
      const summary = await api.request(`/results/${encodeURIComponent(symbol)}/summary?period=${period}&refresh=${refresh}${data?.archive ? '&archive=true' : ''}`, { method: 'POST' })
      setData(d => d && ({ ...d, summary }))
    } catch (e) { if (!(e instanceof Error)) throw e; setSummaryError(e.message) } finally { setBusy(false) }
  }
  return <section>
    <div className="head-row">
      <h2>Résultats financiers</h2>
      {data && <InfoTip title="Source et calcul des variations">
        <p className="muted">Source · {data.source}. Montants abrégés en k, M et Md. Montant complet au survol. {data.archive ? 'Les montants conservent la devise des comptes.' : 'Conversion euro/dollar au taux indiqué si disponible, sinon devise publiée.'} Les variations restent calculées dans la devise publiée, par rapport {period === 'annual' ? 'à l’année précédente' : 'au trimestre précédent (saisonnalité possible)'}. Pour une base négative, le pourcentage utilise sa valeur absolue.</p>
        <p>La marge nette correspond au résultat net divisé par le chiffre d’affaires, exprimé en pourcentage. Sa variation est en points de pourcentage. Une base de chiffre d’affaires nulle ou négative empêche le calcul.</p>
        {data.archive?.month_precision && <p>Le bénéfice par action est celui publié par la société. Il peut différer du montant par certificat de dépôt coté.</p>}
        <p>Choisis une barre pour consulter une période. Le graphique garde la devise publiée. Les montants des autres devises sont écartés.</p>
        {data.source === 'Alpha Vantage' && data.rows.length > 0 && <p className="muted">Le bénéfice par action n’est pas fourni dans ces comptes. Le chiffre d’affaires et le résultat net peuvent suffire au résumé.</p>}
      </InfoTip>}
    </div>
    {!annualOnly && <SegmentedControl label="Période des résultats" value={view} disabled={busy} onChange={setView}
      options={options} />}
      {error && <div className="banner error" role="alert">{error}<button className="chip" disabled={busy} onClick={() => setVersion(v => v + 1)}>Réessayer</button></div>}
      {!data && !error && <Skeleton label="Chargement des résultats…" />}
      {data && <>
        {data.archive && <div className="archive-note">
          <strong>Comptes annuels · {data.rows.at(-1)!.date.slice(0, 4)}–{data.rows[0].date.slice(0, 4)}</strong>
          {data.archive.fallback && <p>Les données du fournisseur sont indisponibles. Voici les comptes archivés.</p>}
          {data.archive.filed && <p>Dépôt {data.archive.provider === 'amf' ? 'AMF' : 'SEC'} du {displayDate(data.archive.filed)}.
            {data.archive.month_precision && ' Clôtures indiquées au mois.'}</p>}
          <p>La marge utilise le résultat net {data.archive.income_basis || 'part du groupe'}. {data.archive.note}</p>
          <p>{data.archive.automatic
            ? (data.archive.updated ? 'Archive actualisée automatiquement.' : 'Suivi automatique des publications.')
            : 'Archive mise à jour manuellement.'}
            {data.archive.checked && ' Dernier contrôle le ' + displayDate(data.archive.checked) + '.'}</p>
          <a className="link" href={data.archive.url} target="_blank" rel="noopener noreferrer">
            {data.archive.provider === 'amf' ? 'Télécharger le rapport AMF (' + data.archive.url.split('.').at(-1)!.toUpperCase() + ')' : data.source + ' ↗'}
          </a>
        </div>}
        {data.archive && data.fundamentals && <Fundamentals key={symbol + data.rows[0].date}
          data={data.fundamentals} symbol={symbol} latest={data.rows[0]} valuation={data.valuation} />}
        {data.stale && <p className="banner">Résultats en cache périmés : le fournisseur est indisponible.</p>}
        {!data.rows.length && <div className="card pad">
          <p>Aucun compte {period === 'annual' ? 'annuel' : 'trimestriel'} disponible pour ce titre auprès des sources actuelles.</p>
          {data.alternative_period && <button className="btn" onClick={() => setView(data.alternative_period!)}>
            Afficher les comptes {data.alternative_period === 'annual' ? 'annuels' : 'trimestriels'} disponibles
          </button>}
        </div>}
        {data.rows.length > 1 && <StatementChart key={period + symbol} rows={data.rows} period={period} monthPrecision={data.archive?.month_precision} />}
        {data.rows[0] && <>
          <h3>{data.archive ? 'Dernier exercice de l’archive' : 'Dernière publication'}</h3>
          <Publication key={period + data.rows[0].date} row={data.rows[0]} archive={data.archive} delta={marginChange(data.rows, 0, period)} />
        </>}
        {data.rows.length > 1 && <details key={period}>
          <summary>{data.rows.length === 2 ? (period === 'annual' ? 'Voir l’année précédente' : 'Voir le trimestre précédent')
            : 'Voir les ' + (data.rows.length - 1) + (period === 'annual' ? ' années précédentes' : ' trimestres précédents')}</summary>
          {data.rows.slice(1).map((r, i) => <Publication key={r.date} row={r} archive={data.archive} delta={marginChange(data.rows, i + 1, period)} />)}
        </details>}
        {!data.archive && <><div className="head-row"><h2>Résultats face au consensus</h2>
          <InfoTip title="Comment lire le consensus ?"><p>Les dates d’annonce diffèrent des fins de période. FMP publie les montants sans préciser la devise. Les bénéfices ajustés du consensus peuvent différer des comptes.</p></InfoTip>
        </div>
        {!data.earnings.length && <p className="muted">{data.consensus_warning || 'Consensus indisponible.'} Cela n’empêche pas le résumé des comptes publiés.</p>}
        {data.consensus_stale && <p className="muted">Comparaisons aux estimations en cache périmé.</p>}
        {data.earnings.map((e, i) => <div className="card pad portfolio-item" key={e.date + i}>
          <strong>Annonce du {e.date}</strong>
          {([['eps', 'Bénéfice par action'], ['revenue', 'Chiffre d’affaires']] as const).map(([key, label]) => <p key={key}>{label} : {compactMoney(e[`${key}Actual` as const])} · attendu {compactMoney(e[`${key}Estimated` as const])}<br /><small className={trend(e[`${key}Surprise` as const])}>{labels[e[`${key}Result` as const]] || 'Comparaison indisponible'} · {signedPct(e[`${key}Surprise` as const])}</small></p>)}
        </div>)}
        </>}
        <h2>Lecture IA des résultats</h2>
        {summaryError && <p className="banner error" role="alert">{summaryError}</p>}
        {data.summary ? <div className="card pad">
          <p className="muted">{data.summary.model} · périodes comparées · {displayDate(data.summary.publication, data.archive)} et {displayDate(data.summary.previous, data.archive)}. Généré le {new Date(data.summary.generated_at * 1000).toLocaleString('fr-FR')}.</p>
          {data.summary.data_changed && <p className="banner">Les chiffres ont été révisés depuis ce résumé. Le texte conservé n’a pas été régénéré.</p>}
          {data.summary.legacy_prompt && <p className="muted">Résumé créé avec les anciennes consignes. Tu peux le refaire avec une comparaison plus précise.</p>}
          <SummaryText text={data.summary.text} />
          <p className="muted">Le résumé conserve la devise des comptes publiés ; il ne suit pas la conversion d’affichage.</p>
          <button className="btn" disabled={busy || data.stale} onClick={() => summarize(true)}>{busy ? 'Analyse en cours…' : 'Refaire le résumé IA'}</button>
          <p className="muted">Un nouvel appel Gemini sera compté. Le texte existant est conservé si l’essai échoue.</p>
          <p className="muted">Lecture automatique à vérifier avec les chiffres publiés. Ce texte ne constitue pas une recommandation d’investissement.</p>
        </div> : <>
          <p className="muted">{data.archive ? 'Analyse des deux derniers exercices de cette archive au clic uniquement.' : 'Analyse des deux dernières publications au clic uniquement.'} Seuls les chiffres publics sont transmis à Gemini, jamais ton portefeuille. Le texte est ensuite conservé.</p>
          {data.summary_unavailable && <p className="muted">{data.summary_unavailable}</p>}
          <button className="btn primary" disabled={busy || data.stale || data.rows.length < 2 || !!data.summary_unavailable} onClick={() => summarize()}>{busy ? 'Analyse en cours…' : summaryError ? 'Réessayer le résumé IA' : 'Générer le résumé IA'}</button>
        </>}
      </>}
  </section>
}
