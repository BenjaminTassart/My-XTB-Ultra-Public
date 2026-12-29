import type { MarketSession, SearchBudget } from '../contracts.ts'
import { useEffect, useState } from 'react'
import { api } from '../api.ts'
import { InfoTip, Section, Skeleton } from './UI.tsx'

function MarketHours({ session }: {
  session: MarketSession
}) {
  const isOpen = session.open
  const date = new Date(1000 * (isOpen ? session.closes_at : session.opens_at))
  return <div className="market-hours" role="status">
    <strong>{isOpen ? 'Marché américain ouvert' : 'Marché américain fermé'}</strong>
    <div>{isOpen ? (session.short ? 'Clôture anticipée' : 'Clôture') : 'Prochaine ouverture'} · <time dateTime={date.toISOString()}>
      {date.toLocaleString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' })}
    </time></div>
    {!isOpen && <small className="muted">Les fiches enregistrées restent consultables. Aucun appel de recherche hors séance.</small>}
    {session.calendar_known === false && <small className="warning">Horaires indicatifs, jours fériés à vérifier.</small>}
  </div>
}

export default function SearchSettings({ onRefresh, revision }: {
  onRefresh: () => void, revision: number
}) {
  const [meta, setMeta] = useState<(SearchBudget & { loaded: number, fresh: number, universe_size: number, paused: number, failed: number }) | null>(null)
  const [tick, reload] = useState(0)
  const session = meta?.session
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  useEffect(() => {
    let active = true
    setError('')
    api.request('/screener?compact=true').then(d => { if (active) setMeta(d) }).catch(e => { if (active) setError(e.message) })
    return () => { active = false }
  }, [revision, tick])
  useEffect(() => {
    if (!session) return
    const boundary = (session.open ? session.closes_at : session.opens_at) * 1000
    const refresh = () => reload(n => n + 1)
    const timer = setTimeout(refresh, Math.max(30000, boundary - Date.now() + 1000))
    const resume = () => {
      if (!document.hidden && Date.now() >= boundary) refresh()
    }
    document.addEventListener('visibilitychange', resume)
    return () => { clearTimeout(timer); document.removeEventListener('visibilitychange', resume) }
  }, [session])
  async function refresh() {
    setBusy(true); setNotice(''); setError('')
    try {
      const d = await api.request('/screener/refresh', { method: 'POST' })
      setNotice(d.market_closed ? 'La séance est terminée. Aucun appel consommé.' :
        d.busy ? 'Une actualisation est déjà en cours.' :
        [d.updated + ' titre(s) actualisé(s) sur ' + d.attempted + ' tentative(s) · ' + d.calls + ' appel(s).',
          d.denied ? d.denied + ' refus de l’offre gratuite.' : '', d.warnings.at(-1)].filter(Boolean).join(' '))
      onRefresh()
    } catch (e) { if (!(e instanceof Error)) throw e; setError(e.message) } finally { setBusy(false) }
  }
  return <Section plain title="Données de recherche" actions={<InfoTip title="Budget de recherche">
    <p>Les listes utilisent les données enregistrées. Une actualisation traite au plus cinq titres et peut durer plusieurs minutes.</p>
    <p>Les horaires de la séance américaine sont affichés à l’heure de cet appareil. Les fermetures anticipées et jours fériés sont intégrés pour 2026 à 2028.</p>
    <p>Le serveur tient compte du cache et réserve une partie du quota aux autres fonctions. Le budget quotidien est compté en UTC.</p>
  </InfoTip>}>
    {!meta && !error && <Skeleton />}
    {meta && <>
      {session && <MarketHours session={session} />}
      {meta.loaded != null && <div className="setting"><span>Actions classées en USD</span><strong>{meta.loaded} / {meta.universe_size}</strong></div>}
      <div className="setting"><span>Classements de moins de 24 h</span><strong>{meta.fresh ?? 0} / {meta.universe_size}</strong></div>
      {meta.daily_budget != null && <div className="setting"><span>Appels de recherche FMP</span><strong>{meta.daily_calls} / {meta.daily_budget}</strong></div>}
      {meta.av_daily_budget != null && <div className="setting"><span>Cours sur demande · Alpha Vantage</span><strong>{meta.av_daily_calls} / {meta.av_daily_budget}</strong></div>}
      {meta.paused > 0 && <p className="muted">{meta.paused} titre(s) hors offre gratuite. Nouvel essai 30 jours après chaque refus, ou plus tôt si la fiche est disponible en cache.</p>}
      {meta.failed > (meta.paused || 0) && <p className="warning">{meta.failed - (meta.paused || 0)} autre(s) échec(s) lors de la dernière tentative.</p>}
    </>}
    <button className="btn" disabled={busy || !meta || session?.open === false} onClick={refresh}>{busy ? 'Actualisation…' : 'Actualiser jusqu’à 5 titres'}</button>
    {notice && <p role="status">{notice}</p>}
    {error && <p role="alert">{error}</p>}
  </Section>
}
