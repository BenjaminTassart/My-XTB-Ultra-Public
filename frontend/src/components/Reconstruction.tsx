import type { Work } from '../contracts.ts'
import type { Holdings, Valuation } from '../marketTypes.ts'
import React, { useState } from 'react'
import { api } from '../api.ts'
import { coverage, previousDay } from '../reconstruction.ts'
import { missingBalances } from '../dashboard.ts'
import { SegmentedControl } from './UI.tsx'

const date = (d: string) => d.split('-').reverse().join('/')
const causes: Record<string, string> = { cours: 'clôture absente', change: 'taux de change absent', devise: 'devise incohérente', montant: 'valeur invalide' }
const windows: [number, string][] = [[90, '90 jours'], [365, '1 an'], [1826, '5 ans']]

export default function Reconstruction({ data, items, selected, busy, action, refresh }: {
  data: Holdings, items: Valuation[] | null,
  selected: string, busy: boolean,
  action: (work: Work) => void, refresh: () => void
}) {
  const yesterday = previousDay(data.today || new Date().toISOString().slice(0, 10))
  const [end, setEnd] = useState(yesterday)
  const [days, setDays] = useState(1826)
  const [result, setResult] = useState<{ preserved: number, skipped: Record<string, number>, added: number, revised: number } | null>(null)
  const [pending, setPending] = useState(false)
  const plan = coverage(data, items, days, end)
  const partial = !data.cash.length || missingBalances(data).length > 0
  const disabled = busy || !items
  function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (disabled || !(plan?.missing || plan?.revised)) return
    const params = new URLSearchParams({ currency: data.currency, days: String(days), end })
    if (selected) params.set('portfolio_name', selected)
    action(async () => {
      setPending(true)
      setResult(null)
      try {
        const response = await api.request('/valuations/rebuild?' + params, { method: 'POST' })
        setResult(response)
        refresh()
      } finally { setPending(false) }
    })
  }
  return <details className="rebuild">
    <summary>Reconstruire l’historique</summary>
    <form className="portfolio-form" onSubmit={submit}>
      <p>{selected || 'Tous les portefeuilles'} · {data.currency}</p>
      <div className="rebuild-controls">
        <SegmentedControl options={windows} label="Durée à reconstruire" value={days}
          disabled={disabled} onChange={v => { setDays(v); setResult(null) }} />
        <label>Jusqu’au
          <input type="date" className="input" min="1999-01-04" max={yesterday} required
            disabled={disabled} value={end} onChange={e => { setEnd(e.target.value); setResult(null) }} />
        </label>
      </div>
      {plan?.undated ? <p className="warning">Renseigne la date de chaque achat dans Positions.</p>
        : plan?.empty ? <p className="muted">Aucune opération enregistrée jusqu’à cette date.</p>
        : plan?.start && <>
          <div className="history-coverage">
            <span>Du {date(plan.start)} au {date(end)}</span>
            <strong>{plan.covered} / {plan.total} jours couverts</strong>
            <progress aria-label="Jours couverts" max={plan.total} value={plan.covered} />
          </div>
          {(plan.protectedCount ?? 0) > 0 && <p className="warning">Relevés d’origine à vérifier dans Activité · {plan.protectedCount}. Ils restent inchangés.</p>}
          {partial && <p className="warning">Pour calculer le rendement, saisis un solde initial par devise et par portefeuille. Tu peux déjà reconstruire la valeur des titres.</p>}
          {plan.missing + (plan.revised ?? 0) > 0 && <>
            <p className="muted">Le calcul reprend les opérations du journal, les clôtures disponibles et les taux de change historiques. Il utilise le quota de marché et conserve les relevés d’origine. Les fractionnements peuvent modifier les cours fournis.</p>
            <button type="submit" className="btn primary" disabled={disabled}>
              {pending ? 'Calcul en cours…' : 'Compléter ' + (plan.missing + plan.revised) + ' jour' + (plan.missing + (plan.revised ?? 0) > 1 ? 's' : '')}
            </button>
          </>}
        </>}
      {result && <div role="status" className="history-report">
        <strong>{result.added} ajout{result.added === 1 ? '' : 's'} · {result.revised} recalcul{result.revised === 1 ? '' : 's'}</strong>
        <p>{result.preserved} relevé{result.preserved === 1 ? ' conservé' : 's conservés'}</p>
        {Object.entries(result.skipped).map(([reason, count]) => <p key={reason} className="warning">
          {count} jour{count === 1 ? ' exclu' : 's exclus'} · {causes[reason] || 'donnée indisponible'}
        </p>)}
      </div>}
    </form>
  </details>
}
