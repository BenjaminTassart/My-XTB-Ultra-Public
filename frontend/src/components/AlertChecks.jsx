import React, { useState } from 'react'
import { recoveryKey } from '../alertRecovery.js'

const states = { ok: 'terminé', warning: 'avec avertissements', error: 'en échec', unknown: 'état inconnu' }
const time = seconds => new Date(seconds * 1000).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })

export default function AlertChecks({ checks, active }) {
  const [enabled, setEnabled] = useState(() => localStorage.getItem(recoveryKey) === '1')
  const [error, setError] = useState('')
  function change(event) {
    const next = event.target.checked
    try {
      if (next) localStorage.setItem(recoveryKey, '1')
      else localStorage.removeItem(recoveryKey)
      setEnabled(next)
      setError('')
    } catch { setError('Impossible de conserver ce choix sur cet appareil.') }
  }
  const { scheduled, last } = checks || {}
  const delayed = !scheduled || scheduled.overdue
  return <section className="card pad">
    <strong>Suivi des vérifications</strong>
    <p className={active && (delayed || scheduled.status !== 'ok') ? 'warning' : 'muted'} role="status">
      {scheduled ? 'Dernier passage planifié le ' + time(scheduled.at) + ' · ' + states[scheduled.status]
        : 'Aucun passage planifié enregistré.'}
      {active && scheduled?.overdue && ' Retard supérieur à 90 min. Tu peux vérifier les alertes maintenant.'}
    </p>
    {last && (!scheduled || last.at > scheduled.at) && <p className={last.status === 'ok' ? 'muted' : 'warning'}>
      Dernier contrôle hors planning le {time(last.at)} · {states[last.status]}
    </p>}
    <label><input type="checkbox" checked={enabled} onChange={change} />Rattraper les contrôles à l’ouverture</label>
    <p className="muted">Sur cet appareil, à l’ouverture ou au retour dans l’application, en semaine et seulement si le contrôle planifié manque. Le rattrapage utilise les quotas habituels et peut déclencher les notifications activées.</p>
    {error && <p role="alert">{error}</p>}
  </section>
}
