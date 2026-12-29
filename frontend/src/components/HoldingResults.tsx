import type { Holdings } from '../marketTypes.ts'
import { useState } from 'react'
import { holdingResults } from '../holdingResults.ts'
import { money, trend } from '../format.ts'
import { InfoTip, Section, SegmentedControl } from './UI.tsx'
import Logo from './Logo.tsx'

function Breakdown({ values, currency }: {
  values: Pick<ReturnType<typeof holdingResults>[number], 'dividends' | 'realized' | 'unrealized'>, currency: string
}) {
  return <dl className="amounts">
    <div><dt>Gain latent</dt><dd>{money(values.unrealized, currency)}</dd></div>
    <div><dt>Gain réalisé</dt><dd>{money(values.realized, currency)}</dd></div>
    <div><dt>Dividendes nets</dt><dd>{money(values.dividends, currency)}</dd></div>
  </dl>
}

const limit = 5

function ResultsList({ group }: {
  group: ReturnType<typeof holdingResults>[number]
}) {
  const [all, setAll] = useState(false)
  const { rows, currency, total } = group
  const max = Math.abs(rows[0].total ?? 0)
  return <>
    <div className="result-sum">
      <span>Total en {currency}</span>
      <strong className={trend(total)}>{total == null ? 'Indisponible' : money(total, currency)}</strong>
    </div>
    <Breakdown values={group} currency={currency} />
    {total == null && <p className="warning">Un cours récent ou une donnée du journal manque. Les montants concernés sont masqués.</p>}
    {rows.length > 1 && <p className="muted">Les gains et pertes les plus importants apparaissent en premier.</p>}
    {(all ? rows : rows.slice(0, limit)).map(row => <details className="result-row" key={row.symbol}>
      <summary>
        <Logo symbol={row.symbol} compact />
        <span>{row.symbol}{row.closed && <small className="muted">Clôturée</small>}</span>
        <span className={'result-bar ' + trend(row.total)} aria-hidden="true">
          {row.total != null && max > 0 && <i style={{ width: Math.abs(row.total) / max * 50 + '%' }} />}
        </span>
        <strong className={trend(row.total)}>{money(row.total, currency)}</strong>
      </summary>
      <small className="muted">{row.count} {row.count > 1 ? 'lots regroupés' : 'lot'}</small>
      <Breakdown values={row} currency={currency} />
    </details>)}
    {rows.length > limit && <button className="link" aria-expanded={all} onClick={() => setAll(!all)}>
      {all ? 'Réduire la liste' : 'Voir les ' + rows.length + ' titres'}
    </button>}
  </>
}

export default function HoldingResults({ data }: {
  data: Holdings
}) {
  const [choice, setChoice] = useState<string | null>(null)
  const groups = holdingResults(data.items)
  if (!groups.length) return null
  const group = groups.find(g => g.currency === (choice || data.currency)) || groups[0]
  return <Section title="Résultat par titre" className="holding-results" actions={<InfoTip title="Calcul du résultat par titre">
    <p>Le gain latent porte sur les titres encore détenus. Le gain réalisé correspond aux ventes après déduction du coût des titres vendus. Les deux incluent les frais saisis.</p>
    <p>Les dividendes s’ajoutent après déduction des frais et retenues saisis. Les lots clôturés restent inclus.</p>
    <p>Chaque devise de cotation a son propre total, en livres pour les cotations en pence. Ces montants couvrent tout le journal du portefeuille sélectionné, indépendamment de la période du graphique et du change.</p>
  </InfoTip>}>
    <p className="muted">Depuis les achats, positions clôturées incluses. Montants en devise de cotation, hors effet de change.</p>
    {groups.length > 1 && <SegmentedControl options={groups.map(g => [g.currency, g.currency])}
      label="Devise des résultats par titre" value={group.currency} onChange={setChoice} />}
    <ResultsList key={group.currency} group={group} />
  </Section>
}
