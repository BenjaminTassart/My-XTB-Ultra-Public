import { useEffect, useState } from 'react'
import { api } from '../api.ts'

const messages: Record<string, string> = {
  sending: 'Envoi de la notification…',
  waiting: 'Envoi accepté. Garde cette page ouverte pour confirmer la réception.',
  received: 'Réception confirmée par ce navigateur. Si rien ne s’affiche, vérifie les réglages de ton appareil.',
  late: 'Envoi accepté, réception non confirmée. Vérifie les autorisations du navigateur et le mode Ne pas déranger.',
}

export default function NotificationTest({ disabled, onStart }: {
  disabled: boolean, onStart: () => void
}) {
  const [test, setTest] = useState<{phase?: string, error?: string, id?: string} | null>(null)
  const [cooldown, setCooldown] = useState(false)
  useEffect(() => {
    function confirm({ data }: MessageEvent<{ type: string, testId?: string }>) {
      if (data?.type !== 'xtb-notification-received' || !data.testId) return
      setTest(current => current && current.id === data.testId ? { id: current.id, phase: 'received' } : current)
    }
    navigator.serviceWorker.addEventListener('message', confirm)
    return () => navigator.serviceWorker.removeEventListener('message', confirm)
  }, [])
  useEffect(() => {
    if (!cooldown) return
    const timeout = setTimeout(() => setCooldown(false), 60000)
    return () => clearTimeout(timeout)
  }, [cooldown])
  useEffect(() => {
    if (test?.phase !== 'waiting') return
    const timeout = setTimeout(() => setTest(old => old === test ? { ...old, phase: 'late' } : old), 20000)
    return () => clearTimeout(timeout)
  }, [test])

  async function send() {
    if (disabled || cooldown || test?.phase === 'sending') return
    onStart()
    if (!globalThis.crypto?.randomUUID) {
      setTest({ error: 'Le test nécessite un navigateur récent et une connexion sécurisée.' })
      return
    }
    const id = crypto.randomUUID()
    setTest({ id, phase: 'sending' })
    try {
      if (Notification.permission !== 'granted') throw new Error('Autorise les notifications dans les réglages de ton navigateur.')
      const registration = await navigator.serviceWorker.getRegistration()
      const sub = await registration?.pushManager.getSubscription()
      if (!sub) throw new Error('Inscription introuvable. Désactive puis réactive les notifications.')
      setCooldown(true)
      const result = await api.request('/push/test', { method: 'POST', body: { subscription: sub.toJSON(), test_id: id } })
      if (!result?.accepted) throw new Error('Envoi non confirmé. Réessaie dans une minute.')
      // La notification peut arriver avant la réponse du serveur.
      setTest(old => old?.phase === 'received' ? old : { id, phase: 'waiting' })
    } catch (error) { if (!(error instanceof Error)) throw error;
      setTest(old => old?.phase === 'received' ? old : { id, error: error.message })
    }
  }

  return <div className="notification-test">
    <button className="btn" type="button" disabled={disabled || cooldown || test?.phase === 'sending'} onClick={send}>
      Tester les notifications
    </button>
    <small className="muted">Sur cet appareil uniquement · un essai par minute</small>
    {test && <p role={test.error ? 'alert' : 'status'} className="banner">{test.error || messages[test.phase ?? '']}</p>}
  </div>
}
