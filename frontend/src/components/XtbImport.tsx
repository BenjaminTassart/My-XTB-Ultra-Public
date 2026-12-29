import type { Work, Confirm } from '../contracts.ts'
import { useState } from 'react'
import { api } from '../api.ts'
import { preview } from '../xtb.ts'
import { money, quantity } from '../format.ts'
import { Skeleton } from './UI.tsx'

export default function XtbImport({ destination, busy, action, ask, reload, notify }: {
  destination: string, busy: boolean,
  action: (work: Work) => void, ask: Confirm,
  reload: (count: number) => void, notify: (value: string) => void
}) {
  const [account, setAccount] = useState('EUR')
  const [result, setResult] = useState<ReturnType<typeof preview> & {fileName: string} | null>(null)
  const [selected, setSelected] = useState<string[]>([])
  const [reading, setReading] = useState(false)
  const [error, setError] = useState('')
  async function load(file?: File) {
    if (!file) return
    setResult(null); setSelected([]); setError(''); setReading(true)
    try {
      if (!/\.xlsx$/i.test(file.name) || file.size > 3000000)
        throw Error('Choisis un fichier .xlsx de 3 Mo maximum.')
      const { default: read } = await import('read-excel-file/browser')
      const sheets = await read(file, { worker: false }).catch(() => { throw Error('Classeur illisible ou protégé.') })
      setResult({ ...preview(sheets, account), fileName: file.name })
    } catch (e) { if (!(e instanceof Error)) throw e; setError(e.message) } finally { setReading(false) }
  }
  function toggle(key: string) {
    setSelected(old => old.includes(key) ? old.filter(k => k !== key) : [...old, key])
  }
  function save() {
    if (!result) return
    const rows = result.lots.filter(l => selected.includes(l.reference))
    const flows = result.flows.filter(f => selected.includes('flow-' + f.reference))
    ask({
      title: 'Importer la sélection XTB ?',
      detail: <>
        <p><strong>{result.fileName}</strong> · {account}</p>
        <p>Portefeuille · <strong>{destination}</strong></p>
        <p>{rows.length} lot(s) avec leurs ventes et {flows.length} mouvement(s). Vérifie les frais, les montants et les doublons.</p>
      </>,
      label: 'Importer',
      work: async () => {
        const r = await api.request('/positions/import-xtb', { method: 'POST', body: { rows, flows, portfolio_name: destination } })
        notify(r.created + ' achat(s) · ' + r.sold + ' vente(s) · ' + (r.flows || 0) + ' mouvement(s) · ' + r.skipped + ' élément(s) déjà présents.')
        reload(r.created)
      },
    })
  }
  return <div className="stack">
    <p>Choisis la devise du compte puis l’historique Excel xStation. Le fichier reste sur cet appareil. Seuls les éléments cochés et leurs références seront transmis après confirmation.</p>
    <label>Devise du compte XTB<select className="input" value={account} disabled={reading || busy}
      onChange={e => { setAccount(e.target.value); setResult(null); setSelected([]) }}>
      <option>EUR</option><option>USD</option>
    </select></label>
    <input type="file" aria-label="Historique Excel XTB" accept=".xlsx" disabled={reading || busy}
      style={{ maxWidth: '100%' }} onChange={e => { load(e.target.files?.[0]); e.target.value = '' }} />
    {reading && <Skeleton label="Lecture du classeur…" />}
    {error && <p role="alert">{error}</p>}
    {result && <>
      <p>{result.lots.length} lot(s) proposé(s) · {result.cash.length} écriture(s) de trésorerie dont {result.flows.length} sélectionnable(s).</p>
      <p className="muted">Coche uniquement les actions et ETF au comptant. Exclus les CFD et les achats déjà saisis. Pour les ventes partielles, vérifie que le relevé inclut toutes les ventes et le solde restant. La commission totale est imputée à l’achat. Vérifie la devise des frais et les dates avant validation.</p>
      {!!result.ignored.length && <details><summary>Éléments exclus ({result.ignored.length})</summary>
        {result.ignored.map((message, i) => <p key={i}>{message}</p>)}</details>}
      {!!result.cash.length && !result.flows.length && <p className="muted">Aucun mouvement sélectionnable. Vérifie les identifiants, les signes des montants et la devise du compte. Les achats et ventes de la feuille de trésorerie sont exclus pour éviter les doublons.</p>}
      {!!result.cash.length && <details><summary>Toutes les écritures du relevé · lecture seule</summary>
        {result.cash.map((e, i) => <p key={i}>{e.day} · {e.kind} {e.symbol} · {money(e.amount, account)}</p>)}</details>}
      {!!result.flows.length && <>
        <h3>Mouvements à importer</h3>
        <p className="muted">Les dépôts et retraits vont dans le portefeuille choisi. Initialise son solde dans la devise du compte au plus tard le jour du premier mouvement. Le dividende nécessite un seul lot compatible dans le portefeuille choisi. La retenue est déduite avec les frais du dividende. Vérifie le montant et la date avant import. Si une ligne est incompatible, la sélection entière est annulée.</p>
        {result.flows.map(f => {
          const key = 'flow-' + f.reference
          const checked = selected.includes(key)
          const label = { DEPOSIT: 'Dépôt', WITHDRAW: 'Retrait', DIVIDEND: 'Dividende brut' }[f.kind]
          return <p key={key}><label>
            <input type="checkbox" checked={checked} disabled={busy || (!checked && selected.length >= 50)}
              onChange={() => toggle(key)} />
            {' '}{f.day} · {label} {f.symbol} · {quantity(f.amount)} {account} · réf. {f.reference}
            {f.kind === 'DIVIDEND' && <><br />Retenue · {quantity(f.tax)} {account} · net {money(f.amount - (f.tax ?? 0), account)}</>}
          </label></p>
        })}
      </>}
      {result.lots.map(l => {
        const unit = l.symbol.includes('.') ? 'EUR' : 'USD'
        const checked = selected.includes(l.reference)
        return <p key={l.reference}><label>
          <input type="checkbox" checked={checked} disabled={busy || (!checked && selected.length >= 50)}
            onChange={() => toggle(l.reference)} />
          {' '}{l.symbol} · {quantity(l.quantity)} titre(s) · réf. {l.reference}<br />
          Achat le {l.purchase_date} à {quantity(l.entry_price)} {unit} · frais {quantity(l.fees)} {unit}
          {l.sales?.map((sale, i) => <span key={i}><br />Vente le {sale.day} · {quantity(sale.quantity)} à {quantity(sale.price)} {unit}</span>)}
          {l.close_date && <><br />Vente le {l.close_date} à {quantity(l.close_price)} {unit}</>}
        </label></p>
      })}
      {(result.lots.length + result.flows.length > 0) && <button className="btn primary" disabled={!destination || !selected.length || busy} onClick={save}>Importer la sélection ({selected.length}/50)</button>}
    </>}
  </div>
}
