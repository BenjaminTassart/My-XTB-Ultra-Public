import React, { useEffect, useState } from 'react'
import { api } from '../api.js'
import { InfoTip, Section, Skeleton } from './UI.jsx'

export default function SearchSettings({ onRefresh, revision }) {
  const [meta, setMeta] = useState(null)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  useEffect(() => {
    let active = true
    setError('')
    api.request('/screener?compact=true').then(d => { if (active) setMeta(d) }).catch(e => { if (active) setError(e.message) })
    return () => { active = false }
  }, [revision])
  async function refresh() {
    setBusy(true); setNotice(''); setError('')
    try {
      const d = await api.request('/screener/refresh', { method: 'POST' })
      setNotice(d.busy ? 'Une actualisation est déjà en cours.' :
        [d.updated + ' titre(s) actualisé(s) sur ' + d.attempted + ' tentative(s) · ' + d.calls + ' appel(s).',
          d.denied ? d.denied + ' refus de l’offre gratuite.' : '', d.warnings.at(-1)].filter(Boolean).join(' '))
      onRefresh()
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  return <Section plain title="Données de recherche" actions={<InfoTip title="Budget de recherche">
    <p>Les listes utilisent les données enregistrées. Une actualisation traite au plus cinq titres et peut durer plusieurs minutes.</p>
    <p>Le serveur tient compte du cache et réserve une partie du quota aux autres fonctions. Le budget quotidien est compté en UTC.</p>
  </InfoTip>}>
    {!meta && !error && <Skeleton />}
    {meta && <>
      <div className="setting"><span>Titres actualisés en 24 h</span><strong>{meta.fresh ?? 0} / {meta.universe_size}</strong></div>
      {meta.daily_budget != null && <div className="setting"><span>Appels de recherche du jour</span><strong>{meta.daily_calls} / {meta.daily_budget}</strong></div>}
      {meta.paused > 0 && <p className="muted">{meta.paused} titre(s) hors offre gratuite. Nouvel essai 30 jours après chaque refus, ou plus tôt si la fiche est disponible en cache.</p>}
      {meta.failed > (meta.paused || 0) && <p className="warning">{meta.failed - (meta.paused || 0)} autre(s) échec(s) lors de la dernière tentative.</p>}
    </>}
    <button className="btn" disabled={busy || !meta} onClick={refresh}>{busy ? 'Actualisation…' : 'Actualiser jusqu’à 5 titres'}</button>
    {notice && <p role="status">{notice}</p>}
    {error && <p role="alert">{error}</p>}
  </Section>
}
