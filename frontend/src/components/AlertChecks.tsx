type Check = { at: number, overdue?: boolean, status: string }
export type Checks = Partial<Record<'scheduled' | 'last' | 'fallback' | 'checked', Check>>
import React, { useState } from 'react'
import { recoveryKey } from '../alertRecovery.ts'

const states: Record<string, string> = { ok: 'terminé', warning: 'avec avertissements', error: 'en échec', unknown: 'état inconnu' }
const backup: Record<string, string> = { ...states, idle: 'aucune alerte active', recent: 'contrôle récent déjà enregistré',
  busy: 'contrôle déjà en cours', pending: 'en attente de réponse', timeout: 'réponse non confirmée' }
const time = (seconds: number) => new Date(seconds * 1000).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })

export default function AlertChecks({ checks, active }: {
  checks?: Checks, active: boolean
}) {
  const [enabled, setEnabled] = useState(() => localStorage.getItem(recoveryKey) === '1')
  const [error, setError] = useState('')
  function change(event: React.ChangeEvent<HTMLInputElement>) {
    const next = event.target.checked
    try {
      if (next) localStorage.setItem(recoveryKey, '1')
      else localStorage.removeItem(recoveryKey)
      setEnabled(next)
      setError('')
    } catch { setError('Impossible de conserver ce choix sur cet appareil.') }
  }
  const { scheduled, last, fallback, checked } = checks || {}
  const delayed = !scheduled || scheduled.overdue
  const covered = checked?.status === 'ok' && !checked.overdue
  const manual = last && last.at > Math.max(scheduled?.at || 0, checked?.at || 0)
  return <section className="card pad">
    <strong>Suivi des vérifications</strong>
    <p className={active && !covered && (delayed || scheduled.status !== 'ok') ? 'warning' : 'muted'} role="status">
      {scheduled ? 'GitHub · ' + time(scheduled.at) + ' · ' + states[scheduled.status]
        : 'Aucun passage GitHub enregistré.'}
      {active && scheduled?.overdue && ' Retard supérieur à 90 min.'}
      {active && delayed && !covered && ' Tu peux vérifier les alertes maintenant.'}
    </p>
    {fallback && <p className={['warning', 'error', 'timeout', 'unknown'].includes(fallback.status) || (active && fallback.overdue) ? 'warning' : 'muted'}>
      Secours Supabase · {time(fallback.at)} · {backup[fallback.status] || backup.unknown}
      {active && fallback.overdue && ' · passage attendu en retard'}
    </p>}
    {checked && checked.at < (fallback?.at || 0) - 5 &&
      <p className="muted">Dernière vérification par le secours le {time(checked.at)} · {states[checked.status]}</p>}
    {manual && <p className={last.status === 'ok' ? 'muted' : 'warning'}>
      Dernier contrôle hors planning le {time(last.at)} · {states[last.status]}
    </p>}
    <label><input type="checkbox" checked={enabled} onChange={change} />Rattraper les contrôles à l’ouverture</label>
    <p className="muted">Sur cet appareil, à l’ouverture ou au retour dans l’application, en semaine et seulement si le contrôle planifié manque. Le rattrapage utilise les quotas habituels et peut déclencher les notifications activées.</p>
    {error && <p role="alert">{error}</p>}
  </section>
}
