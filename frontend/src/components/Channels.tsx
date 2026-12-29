type Channel = {
  configured: boolean, enabled: boolean, details: boolean,
  last?: { ok: boolean, test: boolean, at: number, status: string }
}
import { useState } from 'react'
import { api } from '../api.ts'

const labels = { discord: 'Discord', ntfy: 'ntfy' }

export default function Channels() {
  const [channels, setChannels] = useState<Record<string, Channel> | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function request(name?: string, body?: object) {
    setBusy(true)
    setError('')
    try {
      if (!name) setChannels(await api.request('/channels'))
      else {
        const path = '/channels/' + name
        const updated = body
          ? await api.request(path, { method: 'PUT', body })
          : await api.request(path + '/test', { method: 'POST' })
        setChannels(current => ({ ...current, [name]: updated }))
      }
    } catch (e) { if (!(e instanceof Error)) throw e; setError(e.message) } finally { setBusy(false) }
  }

  return <details className="card pad advanced" onToggle={e => {
    if (e.currentTarget.open && !busy) request()
  }}>
    <summary><span>Discord et ntfy<small className="muted">Canaux facultatifs pour les alertes</small></span></summary>
    <p>Réglages communs à tous tes appareils. Le message indique uniquement qu’un seuil est atteint, sauf si tu ajoutes le symbole et le cours.</p>
    <p className="muted">Toute personne ayant accès au salon ou au sujet peut lire ces messages. Utilise un sujet ntfy privé ou difficile à deviner.</p>
    {Object.entries(labels).map(([name, label]) => {
      const item = channels?.[name]
      if (!item) return null
      const { configured, enabled, details, last } = item
      return <div className="task stack" key={name}>
        <div className="setting">
          <strong>{label}</strong>
          {configured && <button className="btn" disabled={busy}
            onClick={() => request(name, { enabled: !enabled })}>
            {enabled ? 'Désactiver' : 'Activer'} {label}
          </button>}
        </div>
        {!configured && <p className="muted">À configurer sur le serveur avec {name === 'discord'
          ? 'DISCORD_WEBHOOK_URL.' : 'NTFY_TOPIC et, si nécessaire, NTFY_TOKEN.'}</p>}
        {enabled && <>
          <label><input type="checkbox" checked={details} disabled={busy}
            onChange={() => request(name, { enabled, details: !details })} /> Inclure le symbole et le cours sur {label}</label>
          <button className="btn" disabled={busy} onClick={() => request(name)}>Tester {label}</button>
        </>}
        {last && <p role="status" className={last.ok ? 'muted' : 'warning'}>
          {last.test ? 'Test' : 'Alerte'} · {new Date(last.at * 1000).toLocaleString('fr-FR')} · {last.status}
        </p>}
      </div>
    })}
    {error && <p role="alert">{error}</p>}
    <button className="btn" disabled={busy} onClick={() => request()}>{busy ? 'En cours…' : 'Actualiser les statuts'}</button>
  </details>
}
