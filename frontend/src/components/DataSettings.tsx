import { orderKey } from '../dashboard.ts'
import React, { useState } from 'react'
import { api } from '../api.ts'
import { InfoTip, Section, Sheet } from './UI.tsx'

const options: Record<string, [string, string]> = {
  favorites: ['Les favoris', 'Les favoris seront supprimés sur tous tes appareils.'],
  positions: ['Les positions', 'Les positions, leurs opérations, les liquidités et les valorisations seront supprimées. Les alertes seront conservées.'],
  alerts: ['Les alertes', 'Toutes les alertes et leurs historiques de déclenchement et d’envoi seront supprimés.'],
  personal: ['Toutes les données personnelles', 'Favoris, positions, opérations, liquidités, valorisations, alertes, résumés IA et abonnements aux notifications seront supprimés sur tous tes appareils. Les quotas et les données de marché sont conservés.'],
}
export default function DataSettings({ onDeleted }: {
  onDeleted: () => void
}) {
  const [scope, setScope] = useState('favorites')
  const [confirm, setConfirm] = useState('')
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  async function exportData() {
    setBusy(true); setMessage('')
    try {
      const data = await api.request('/data/export')
      const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }))
      const a = document.createElement('a'); a.href = url; a.download = 'my-xtb-ultra-' + new Date().toISOString().slice(0, 10) + '.json'
      document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 60000)
      setMessage('Export préparé. Vérifie que le fichier est enregistré dans tes téléchargements.')
    } catch (e) { if (!(e instanceof Error)) throw e; setMessage(e.message) } finally { setBusy(false) }
  }
  async function erase(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (busy || confirm !== 'SUPPRIMER') return
    setBusy(true); setMessage('')
    try {
      await api.request('/data/delete', { method: 'POST', body: { scope, confirmation: confirm } })
      if (scope === 'favorites' || scope === 'personal') {
        try { localStorage.removeItem(orderKey) } catch { /* stockage local inaccessible */ }
      }
      setConfirm(''); setOpen(false); setMessage('Suppression effectuée.'); onDeleted()
    } catch (e) { if (!(e instanceof Error)) throw e; setMessage(e.message) } finally { setBusy(false) }
  }
  function close() {
    setOpen(false)
    setConfirm('')
    setMessage('')
  }
  return <Section title="Mes données" actions={<InfoTip title="Que contient l’export ?">
    <p>Le fichier JSON contient tes favoris, positions, opérations, liquidités, valorisations, alertes, déclenchements et résumés IA. Il exclut les clés API et le code d’accès.</p>
    <p>Garde cette copie en lieu sûr. L’application ne propose pas de restauration automatique de cet export.</p>
  </InfoTip>}>
    <div className="choices">
      <button className="btn" disabled={busy} onClick={exportData}>Exporter mes données</button>
      <button className="btn danger" aria-haspopup="dialog" disabled={busy}
        onClick={() => { setOpen(true); setMessage(''); setScope('favorites') }}>Supprimer des données…</button>
    </div>
    {open && <Sheet title="Supprimer des données" onClose={close} busy={busy}>
      <form className="portfolio-form" onSubmit={erase}>
        <label>Données à supprimer
          <select className="input" value={scope} disabled={busy}
            onChange={e => { setScope(e.target.value); setConfirm(''); setMessage('') }}>
            {Object.entries(options).map(([id, [label]]) => <option key={id} value={id}>{label}</option>)}
          </select>
        </label>
        <p className="banner">{options[scope][1]} Cette action est irréversible. Exporte tes données avant de continuer.</p>
        <label>Saisir SUPPRIMER pour confirmer
          <input className="input" value={confirm} disabled={busy} autoComplete="off" onChange={e => setConfirm(e.target.value)} />
        </label>
        {message && <p role="alert">{message}</p>}
        <div className="chips">
          <button type="button" className="btn" disabled={busy} onClick={close}>Annuler</button>
          <button className="btn danger" disabled={busy || confirm !== 'SUPPRIMER'}>Confirmer la suppression</button>
        </div>
      </form>
    </Sheet>}
    {!open && message && <p className="banner" role="status">{message}</p>}
  </Section>
}
