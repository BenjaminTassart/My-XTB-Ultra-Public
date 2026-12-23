import SearchSettings from '../components/SearchSettings.jsx'
import React, { useEffect, useState } from 'react'
import NotificationSettings from '../components/NotificationSettings.jsx'
import DataSettings from '../components/DataSettings.jsx'
import { getTheme, setTheme } from '../theme.js'
import { api } from '../api.js'

export default function Settings({ onLogout, onDataChanged }) {
  const [theme, chooseTheme] = useState(getTheme)
  const [notificationVersion, setNotificationVersion] = useState(0)
  const [revision, update] = useState(0)
  const [runtime, setRuntime] = useState(null)
  const [tasks, setTasks] = useState({})
  const [automated, setAutomated] = useState({})
  const [quota, setQuota] = useState(null)
  const [error, setError] = useState('')
  const refresh = () => { update(v => v + 1); setError(''); return api.quota().then(d => { setQuota(d.providers); setTasks(d.tasks || {}); setAutomated(d.automated_tasks || {}); setRuntime(d.runtime) }).catch(e => setError(e.message)) }

  useEffect(() => { refresh() }, [])

  async function logout() {
    try { await api.logout(); onLogout() }
    catch (e) { setError(e.message) }
  }

  return (
    <>
      <h1>Paramètres</h1>
      <h2>Apparence</h2>
      <div className="card pad"><label>Thème de cet appareil<select className="input" value={theme} onChange={e => { chooseTheme(e.target.value); setTheme(e.target.value) }}><option value="dark">Sombre</option><option value="light">Clair</option><option value="system">Selon l’appareil</option></select></label><p className="muted">Ce choix est conservé sur cet appareil.</p></div>
      <h2>Notifications</h2>
      <NotificationSettings key={notificationVersion} />
      <h2>Mes données</h2>
      <DataSettings onDeleted={() => { setNotificationVersion(v => v + 1); onDataChanged?.() }} />

      <SearchSettings revision={revision} onRefresh={refresh} />
      <h2>Santé des traitements</h2>
      <div className="card pad">
        {Object.entries({ alerts: 'Vérification des alertes', screener: 'Actualisation de la recherche', valuation: 'Valorisation quotidienne' }).map(([id, label]) => {
          const task = tasks[id]
          const auto = automated[id]
          const state = { deferred: 'Reporté au prochain budget UTC', ok: 'Terminé', warning: 'Terminé avec avertissements', error: 'Échec' }
          return <p key={id}><strong>{label}</strong><br />{task
            ? state[task.status] + ' · ' + new Date(task.at * 1000).toLocaleString('fr-FR')
            : 'Aucune exécution enregistrée'}<br />
            <small>Dernier appel via la tâche planifiée · {auto
              ? state[auto.status] + ' · ' + new Date(auto.at * 1000).toLocaleString('fr-FR')
              : 'Aucun appel enregistré'}</small>
            {auto?.overdue && <><br /><strong className="down">Aucun appel enregistré depuis le créneau attendu (marge de 90 min).</strong></>}
            {auto?.counts?.attempted != null && <><br /><small>{auto.counts.updated} titre(s) actualisé(s) sur {auto.counts.attempted} · {auto.counts.denied} refus · {auto.counts.calls} appel(s) FMP{auto.counts.remaining != null && ' · ' + auto.counts.remaining + ' restant(s) après ce passage'}</small></>}
          </p>
        })}
      </div>
      <h2 style={{ marginTop: 6 }}>Quota des API gratuites (aujourd'hui)</h2>
      <button className="btn" onClick={refresh}>Actualiser les états et les compteurs</button>
      {error && <p className="down" role="alert">{error}</p>}
      <p className="muted">Compteurs locaux, pas le solde du compte fournisseur. Les anciennes valeurs peuvent inclure un refus compté comme un quota plein.</p>
      {!quota && !error && <div className="spinner">Chargement…</div>}
      {quota && quota.map((q) => (
        <div className="card pad" key={q.provider} style={{ marginBottom: 10 }}>
          <div className="setting" style={{ padding: 0, border: 0 }}>
            <span>{q.name}</span>
            <span className={q.exhausted ? 'down' : 'muted'}>{q.used} / {q.limit}</span>
          </div>
          <div className={'meter' + (q.exhausted ? ' full' : '')}>
            <div style={{ width: (q.limit > 0 ? Math.min(100, (q.used / q.limit) * 100) : 0) + '%' }} />
          </div>
          <p className="muted">Remise à zéro locale : {new Date(q.reset_at).toLocaleString('fr-FR')} (heure de cet appareil).</p>
          {q.exhausted && <p className="down">{q.provider_blocked ? 'Limite signalée par le fournisseur : les appels sont temporairement suspendus.' : 'Limite locale atteinte.'} Les données en cache restent affichées.</p>}
          {q.provider_blocked && q.retry_at && <p className="muted">Nouvel essai possible après {new Date(q.retry_at * 1000).toLocaleString('fr-FR')}, dans la limite du compteur quotidien local.</p>}
          {q.last_refusal && <p className="muted" style={{ overflowWrap: 'anywhere' }}>Dernier refus enregistré ({new Date(q.last_refusal_at * 1000).toLocaleString('fr-FR')}) : {q.last_refusal}</p>}
          {q.provider_blocked && <p className="muted">La remise à zéro locale ne garantit pas que le fournisseur autorisera de nouveaux appels.</p>}
        </div>
      ))}

      {runtime && <details className="card pad">
        <summary>Performances depuis le démarrage du serveur</summary>
        <p>Cache · {runtime.cache.hit || 0} lectures directes · {runtime.cache.miss || 0} recherches sans donnée fraîche · {runtime.cache.stale || 0} recours à une valeur périmée</p>
        {Object.entries(runtime.providers).filter(([, p]) => p.calls).map(([name, p]) =>
          <p key={name}>{name} · {p.calls} appels · {p.mean_ms} ms en moyenne · {p.errors} erreurs HTTP ou réseau</p>)}
        <p className="muted">Mesures locales au processus. Une réponse HTTP réussie peut contenir un refus du fournisseur.</p>
      </details>}
      <h2>Accès</h2>
      <div className="card pad">
        <div className="setting">
          <span>Session sur cet appareil</span>
          <button className="btn" onClick={logout}>Se déconnecter</button>
        </div>
      </div>


    </>
  )
}
