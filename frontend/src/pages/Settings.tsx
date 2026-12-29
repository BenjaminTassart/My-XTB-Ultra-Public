type Task = {
  status: string, at: number, overdue?: boolean, day?: string, trigger?: string,
  counts?: Record<string, number>
}
type Health = { tasks?: Record<string, Task>, automated_tasks?: Record<string, Task> }
type Provider = {
  provider: string, name: string, exhausted: boolean, used: number, limit: number,
  reset_at: string, provider_blocked: boolean, retry_at?: number, last_refusal?: string, last_refusal_at: number
}
type Diagnostics = Health & {
  providers: Provider[],
  runtime?: { cache: Record<string, number>, providers: Record<string, { calls: number, mean_ms: number, errors: number }> }
}

import React, { useEffect, useState } from 'react'
import NotificationSettings from '../components/NotificationSettings.jsx'
import Channels from '../components/Channels.jsx'
import DataSettings from '../components/DataSettings.jsx'
import SearchSettings from '../components/SearchSettings.jsx'
import { InfoTip, Section, SegmentedControl, Skeleton } from '../components/UI.tsx'
import { getTheme, setTheme } from '../theme.js'
import { api } from '../api.js'

const taskNames = {
  alerts: 'Vérification des alertes',
  screener: 'Actualisation de la recherche',
  valuation: 'Valorisation quotidienne',
}
const states: Record<string, string> = { closed: 'Marché fermé, aucun appel de recherche', deferred: 'Reporté au prochain budget UTC', ok: 'Terminé', warning: 'Terminé avec avertissements', error: 'Échec' }
const localTime = (seconds: number) => new Date(seconds * 1000).toLocaleString('fr-FR')

function lastRun(task?: Task) {
  return task ? (states[task.status] || 'État inconnu') + ' · ' + localTime(task.at) : 'Aucune exécution enregistrée'
}

function Tasks({ tasks = {}, automated_tasks: automated = {} }: Health) {
  return <Section plain title="Santé des traitements">
    {Object.entries(taskNames).map(([id, name]) => {
      const auto = automated[id]
      const counts = auto?.counts
      return <div key={id} className="task">
        <strong>{name}</strong>
        <p>{lastRun(tasks[id])}</p>
        <p className="muted">{id === 'alerts' ? 'Dernier passage GitHub' : 'Dernier passage planifié'} · {lastRun(auto)}</p>
        {auto?.overdue && <p className="warning">Aucun appel enregistré depuis le créneau attendu (marge de 90 min).{id === 'alerts' && ' Le suivi du secours se trouve dans Portefeuille → Alertes.'}</p>}
        {id === 'valuation' && auto?.day && <p className="muted">Journée du {auto.day.split('-').reverse().join('/')} UTC · {auto.trigger === 'supabase' ? 'Secours Supabase' : 'GitHub'}</p>}
        {id === 'valuation' && counts?.updated === 0 && auto.status === 'ok' &&
          <p className="muted">Aucun relevé créé. Il n’y avait ni position ni solde à enregistrer lors du dernier passage.</p>}
        {id === 'valuation' && counts?.updated === 0 && auto.status === 'warning' &&
          <p className="warning">Aucun relevé global complet. Vérifie les cours et les taux de change. Les relevés individuels disponibles restent consultables.</p>}
        {id === 'valuation' && counts && counts.updated > 0 &&
          <p className="muted">{counts.updated === 1 ? 'Relevé global enregistré dans une devise.' : 'Relevés globaux enregistrés en EUR et en USD.'}</p>}
        {counts?.attempted != null && <p className="muted">
          {counts.updated} titre(s) actualisé(s) sur {counts.attempted} · {counts.denied} refus · {counts.calls} appel(s) FMP
          {counts.stale_quotes > 0 && ' · ' + counts.stale_quotes + ' cours anciens ou sans date vérifiable'}
          {counts.remaining != null && ' · ' + counts.remaining + ' restant(s) après ce passage'}
        </p>}
      </div>
    })}
  </Section>
}

function Quotas({ providers }: { providers: Provider[] }) {
  return <Section plain title="Quotas du jour" actions={<InfoTip title="Comment lire les compteurs ?">
    <p>Ces compteurs sont tenus par l’application. Le solde chez le fournisseur peut différer.</p>
    <p>Un ancien refus a pu être compté comme une limite atteinte. La remise à zéro locale ne garantit pas la reprise des appels.</p>
    <p>Les horaires sont affichés dans le fuseau de cet appareil.</p>
  </InfoTip>}>
    {!providers.length && <p className="muted">Aucun compteur disponible.</p>}
    {providers.map(q => <div className="quota" key={q.provider}>
      <div className="setting">
        <strong>{q.name}</strong>
        <span className={q.exhausted ? 'warning' : 'muted'}>{q.used} / {q.limit}</span>
      </div>
      <div className={'meter' + (q.exhausted ? ' full' : '')}>
        <div style={{ width: (q.limit > 0 ? Math.min(100, q.used / q.limit * 100) : 0) + '%' }} />
      </div>
      <p className="muted">Remise à zéro locale le {new Date(q.reset_at).toLocaleString('fr-FR')}</p>
      {q.exhausted && <p className="warning">{q.provider_blocked ? 'Appels suspendus par le fournisseur.' : 'Limite locale atteinte.'} Les données en cache restent affichées.</p>}
      {q.provider_blocked && q.retry_at && <p className="muted">Nouvel essai possible après le {localTime(q.retry_at)}, dans la limite du compteur local.</p>}
      {q.last_refusal && <p className="muted">Dernier refus le {localTime(q.last_refusal_at)} · {q.last_refusal}</p>}
    </div>)}
  </Section>
}

function AdvancedSettings() {
  const [revision, update] = useState(0)
  const [data, setData] = useState<Diagnostics | null>(null)
  const [error, setError] = useState('')
  const refresh = () => update(v => v + 1)
  useEffect(() => {
    let active = true
    setData(null)
    setError('')
    api.quota().then(d => { if (active) setData(d) }).catch(e => { if (active) setError(e.message) })
    return () => { active = false }
  }, [revision])
  const runtime = data?.runtime
  return <div className="stack">
    <SearchSettings revision={revision} onRefresh={refresh} />
    <button className="btn" disabled={!data && !error} onClick={refresh}>Actualiser les états et les compteurs</button>
    {error && <p role="alert">{error}</p>}
    {!data && !error && <Skeleton label="Chargement des traitements et des quotas…" />}
    {data && <>
      <Tasks tasks={data.tasks} automated_tasks={data.automated_tasks} />
      <Quotas providers={data.providers} />
    </>}
    {runtime && <details>
      <summary>Performances depuis le démarrage du serveur</summary>
      <p>Cache · {runtime.cache.hit || 0} lectures directes · {runtime.cache.miss || 0} recherches sans donnée fraîche · {runtime.cache.stale || 0} recours à une valeur périmée</p>
      {Object.entries(runtime.providers).filter(([, p]) => p.calls).map(([name, p]) =>
        <p key={name}>{name} · {p.calls} appels · {p.mean_ms} ms en moyenne · {p.errors} erreurs HTTP ou réseau</p>)}
      <p className="muted">Mesures locales au processus. Une réponse HTTP réussie peut contenir un refus du fournisseur.</p>
    </details>}
  </div>
}

export default function Settings({ onLogout, onDataChanged }: { onLogout: () => void, onDataChanged: () => void }) {
  const [theme, chooseTheme] = useState(getTheme)
  const [notificationVersion, setNotificationVersion] = useState(0)
  const [advancedLoaded, setAdvancedLoaded] = useState(false)
  const [error, setError] = useState('')

  async function logout() {
    try { await api.logout(); onLogout() }
    catch (e) { setError(e instanceof Error ? e.message : String(e)) }
  }

  return <>
    <h1>Paramètres</h1>
    <div className="settings stack">
      <Section title="Thème de cet appareil">
        <SegmentedControl label="Thème de cet appareil" value={theme} className="tabs"
          options={[['dark', 'Sombre'], ['light', 'Clair'], ['system', 'Système']]}
          onChange={(value: string) => { chooseTheme(value); setTheme(value) }} />
      </Section>
      <NotificationSettings key={notificationVersion} />
      <DataSettings onDeleted={() => { setNotificationVersion(v => v + 1); onDataChanged?.() }} />
      <details className="card pad advanced" onToggle={e => { if (e.currentTarget.open) setAdvancedLoaded(true) }}>
        <summary><span>Avancé<small className="muted">Discord, ntfy, recherche et quotas</small></span></summary>
        <a className="btn" href="#demo">Essayer la démo</a>
        <Channels key={'channels-' + notificationVersion} />
        {advancedLoaded && <AdvancedSettings />}
      </details>
      <div className="card pad">
        <div className="setting">
          <span>Session</span>
          <button className="btn" onClick={logout}>Se déconnecter</button>
        </div>
        {error && <p role="alert">{error}</p>}
      </div>
    </div>
  </>
}
