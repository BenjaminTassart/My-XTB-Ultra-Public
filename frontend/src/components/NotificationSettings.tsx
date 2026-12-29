import { useEffect, useState } from 'react'
import { api } from '../api.ts'
import NotificationTest from './NotificationTest.tsx'
import { InfoTip, Section, Skeleton } from './UI.tsx'

export default function NotificationSettings() {
  const [config, setConfig] = useState<{enabled: boolean, publicKey: string} | null>(null)
  const [loading, setLoading] = useState(true)
  const [subscribed, setSubscribed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const supported = 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window
  const [permission, setPermission] = useState(() => supported ? Notification.permission : null)
  const blocked = permission === 'denied' || (subscribed && permission !== 'granted')
  const removeOnly = subscribed && (blocked || !config?.enabled)
  useEffect(() => {
    if (!supported) return
    const sync = () => {
      if (permission !== Notification.permission) {
        setPermission(Notification.permission)
        setMessage('')
      }
    }
    window.addEventListener('focus', sync)
    document.addEventListener('visibilitychange', sync)
    return () => {
      window.removeEventListener('focus', sync)
      document.removeEventListener('visibilitychange', sync)
    }
  }, [supported, permission])
  useEffect(() => {
    let alive = true
    async function load() {
      try {
        const c = await api.request('/push/config')
        if (alive) setConfig(c)
        if (!supported) return
        const reg = await navigator.serviceWorker.getRegistration()
        const sub = await reg?.pushManager.getSubscription()
        if (sub) {
          const status = await api.request('/push/status', { method: 'POST', body: sub.toJSON() })
          if (alive) setSubscribed(status.subscribed)
        }
      } catch (e) { if (!(e instanceof Error)) throw e; if (alive) setMessage(e.message) }
    }
    load().finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [])
  async function toggle() {
    setBusy(true); setMessage('')
    try {
      if (!subscribed) {
        const value = await Notification.requestPermission()
        setPermission(value)
        if (value === 'denied') return
        if (value !== 'granted') throw new Error('Autorisation non accordée. Tu peux réessayer depuis cet écran.')
      }
      await navigator.serviceWorker.register('/sw.js')
      const reg = await navigator.serviceWorker.ready
      let sub = await reg.pushManager.getSubscription()
      if (subscribed) {
        if (sub) {
          await api.request('/push/unsubscribe', { method: 'POST', body: sub.toJSON() })
          await sub.unsubscribe()
        }
        setSubscribed(false); setMessage('Notifications désactivées sur cet appareil.')
      } else {
        if (!config?.publicKey) throw new Error("Clé push manquante.")
      const key = config.publicKey.replace(/-/g, '+').replace(/_/g, '/')
        const bytes = Uint8Array.from(atob(key + '='.repeat((4 - key.length % 4) % 4)), c => c.charCodeAt(0))
        sub = sub || await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: bytes })
        await api.request('/push/subscribe', { method: 'POST', body: sub.toJSON() })
        setSubscribed(true); setMessage('Notifications activées sur cet appareil.')
      }
    } catch (e) { if (!(e instanceof Error)) throw e; setMessage(e.message) } finally { setBusy(false) }
  }
  return <Section title="Notifications" actions={<InfoTip title="Recevoir une notification">
    <p>Crée tes alertes dans le portefeuille. Les notifications dépendent des vérifications programmées sur le serveur.</p>
    <p>Sur iPhone, ouvre l’application depuis l’écran d’accueil avant d’autoriser les notifications.</p>
  </InfoTip>}>
    {loading ? <Skeleton label="Vérification des notifications…" /> : <>
      {!supported && <p className="muted">Ce navigateur ne propose pas les notifications.</p>}
      {supported && config && !config.enabled &&
        <p className="muted">Les notifications doivent être configurées sur le serveur.</p>}
      {supported && config?.enabled && blocked && <p className="warning">Autorise les notifications dans les réglages du navigateur, puis reviens ici.</p>}
      {supported && (config?.enabled || subscribed) && <div className="setting">
          <span>{blocked ? 'Bloquées' : subscribed && config?.enabled ? 'Activées' : 'Désactivées'} sur cet appareil</span>
          <button className="btn" disabled={busy || (blocked && !subscribed)} onClick={toggle}
            aria-label={removeOnly ? 'Désinscrire cet appareil' : subscribed ? 'Désactiver sur cet appareil' : 'Activer sur cet appareil'}>
            {busy ? 'En cours…' : removeOnly ? 'Désinscrire' : subscribed ? 'Désactiver' : 'Activer'}
          </button>
        </div>}
      {supported && !blocked && config?.enabled && subscribed && <NotificationTest disabled={busy} onStart={() => setMessage('')} />}
      {message && <p role="status" className="banner">{message}</p>}
    </>}
  </Section>
}
