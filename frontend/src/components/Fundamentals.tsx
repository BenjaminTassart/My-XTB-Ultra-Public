import type { FundamentalsData, Period } from '../contracts.ts'
import type { FinancialStatement } from '../marketTypes.ts'
import type { ValuationModel } from '../fairValue.ts'
import { useState } from 'react'
import { compact, money, pct } from '../format.ts'
import { InfoTip, SegmentedControl } from './UI.tsx'
import FundamentalRating from './FundamentalRating.tsx'
import FairValue from './FairValue.tsx'

const ratios = [
  ['roe', 'ROE'], ['netMargin', 'Marge nette'], ['revenueGrowth', 'Croissance du CA'],
  ['longDebtRate', 'Emprunts à long terme / actif'],
  ['liabilitiesRate', 'Passifs / actif'], ['operatingRate', 'Flux d’exploitation / CA'],
  ['freeCashRate', 'Flux disponible / CA'],
]
const balance = [
  ['assets', 'Total de l’actif'], ['cash', 'Trésorerie et équivalents'],
  ['current_debt', 'Emprunts courants'], ['current_maturities', 'Échéances courantes des emprunts à long terme'],
  ['long_debt', 'Emprunts à long terme'], ['debt_with_leases', 'Dette longue avec locations financières'],
  ['netBorrowings', 'Emprunts nets de trésorerie'], ['liabilities', 'Total des passifs'],
  ['parent_equity', 'Capitaux propres du groupe'], ['total_equity', 'Capitaux propres avec minoritaires'],
  ['averageEquity', 'Capitaux propres moyens du ROE'],
]
const flows = [
  ['operating', 'Exploitation'], ['investing', 'Investissement'], ['financing', 'Financement'],
  ['capex', 'Achats d’immobilisations corporelles'], ['freeCash', 'Flux disponible simplifié'],
]
const month = (date: string) => date.slice(0, 7).split('-').reverse().join('/')

function Method({ minPeers }: {
  minPeers: number
}) {
  return <InfoTip title="Calcul des ratios et des flux">
    <h3>Rentabilité</h3>
    <p>Le ROE mesure le résultat net rapporté à la moyenne des capitaux propres d’ouverture et de clôture. Les deux soldes doivent être positifs et couvrir les mêmes actionnaires que le résultat. Des capitaux propres très faibles peuvent produire un ROE élevé.</p>
    <p>La marge nette et les taux de trésorerie divisent le résultat ou le flux indiqué par le chiffre d’affaires (CA).</p>
    <h3>Endettement</h3>
    <p>Les emprunts nets correspondent aux emprunts courants et non courants diminués de la trésorerie et de ses équivalents. Un montant négatif indique un excédent de trésorerie sur ces emprunts. La définition de la dette nette publiée par la société peut différer.</p>
    <p>Les échéances à court terme peuvent déjà faire partie des emprunts courants. La dette avec locations financières est présentée séparément. Ces lignes ne doivent pas être additionnées.</p>
    <p>Les passifs comprennent aussi les dettes fournisseurs et les provisions. Le ratio peut dépasser 100 % lorsque les capitaux propres sont négatifs.</p>
    <h3>Trésorerie</h3>
    <p>Les trois flux sont signés. Le flux disponible simplifié déduit du flux d’exploitation les achats d’immobilisations corporelles payés. Il ne couvre pas tous les investissements possibles, en particulier les actifs incorporels.</p>
    <h3>Comparaison</h3>
    <p>La médiane exige au moins {minPeers} autres sociétés du secteur avec une valeur comparable. Chaque émetteur compte une fois. La marge et le ROE exigent le même périmètre de résultat. Les dates de clôture et les normes comptables peuvent différer.</p>
    <p>Un tiret indique qu’une donnée manque ou que le calcul ne serait pas comparable.</p>
  </InfoTip>
}

function Sector({ data, symbol, peer, onChoose }: {
  data: FundamentalsData, symbol: string,
  peer: string, onChoose: (value: string) => void
}) {
  const { sector, peers, counts, medians, minPeers, periods: [latest] } = data
  const other = peers.find((p) => p.symbol === peer)
  const values = other ? other.ratios : medians
  return <>
    <p className="muted">{sector || 'Secteur non renseigné'} · Exercices clos en {latest.date.slice(0, 4)}</p>
    {peers.length > 0 && <label className="fund-peer">
      Comparer avec
      <select className="input" value={peer} onChange={e => onChoose(e.target.value)}>
        <option value="">Médiane du secteur</option>
        {peers.map((p) => <option key={p.symbol} value={p.symbol}>{p.name} · {p.symbol}</option>)}
      </select>
    </label>}
    <table aria-label="Comparaison des ratios annuels">
      <thead><tr>
        <th scope="col">Ratio</th>
        <th scope="col">{symbol}<small>{month(latest.date)}</small></th>
        <th scope="col">{other ? <>{other.symbol}<small>{month(other.date)}</small></> : 'Médiane'}</th>
      </tr></thead>
      <tbody>{ratios.map(([key, title]) => <tr key={key}>
        <th scope="row">{title}{!other && counts[key] > 0 &&
          <small>{counts[key]} société{counts[key] > 1 ? 's' : ''}</small>}</th>
        <td>{pct(latest.ratios[key])}</td><td>{pct(values[key])}</td>
      </tr>)}</tbody>
    </table>
    <p className="muted">{!peers.length ? 'Aucune autre société comparable pour cet exercice.' :
      other ? 'Les tirets signalent des données absentes ou non comparables.' :
      'Médiane hors ' + symbol + ', à partir de ' + minPeers + ' autres sociétés par ratio.'}</p>
  </>
}

function Statements({ periods, currency, mode, start, onChange }: {
  periods: Period[], currency: string,
  mode: string, start: number,
  onChange: (value: number) => void
}) {
  const cash = mode === 'flows'
  const fields = cash ? flows : balance
  const canComparePrior = periods.length > 2 && fields.some(([key]) => periods[2].amounts[key] != null)
  const [current, previous] = periods.slice(canComparePrior ? start : 0)
  const shown = fields.filter(([key]) => current.amounts[key] != null || previous.amounts[key] != null ||
    (cash ? ['operating', 'investing', 'financing', 'freeCash'].includes(key) : ['long_debt', 'netBorrowings'].includes(key)))
  const scale = Math.max(1, ...[current, previous].flatMap(p =>
    flows.slice(0, 3).map(([key]) => Math.abs(p.amounts[key] || 0))))
  function cell(period: Period, key: string, bar: boolean) {
    const value = period.amounts[key]
    if (value == null) return <td>—</td>
    const width = Math.abs(value) / scale * 50
    return <td title={money(value, currency)}>
      {compact(value)}
      {bar && <span className="flow-scale" aria-hidden="true">
        <i style={{ left: (value < 0 ? 50 - width : 50) + '%', width: width + '%' }} />
      </span>}
    </td>
  }
  return <>
    {canComparePrior && <select className="input" aria-label="Exercices comparés" value={start}
      onChange={e => onChange(Number(e.target.value))}>
      {periods.slice(1).map((r, i) => <option key={r.date} value={i}>
        {month(periods[i].date)} et {month(r.date)}
      </option>)}
    </select>}
    <table aria-label={cash ? 'Flux de trésorerie' : 'Bilan annuel'}>
      <thead><tr><th scope="col">{currency}</th>
        <th scope="col">{month(current.date)}</th><th scope="col">{month(previous.date)}</th>
      </tr></thead>
      <tbody>{shown.map(([key, label], i) => <tr key={key}>
        <th scope="row">{label}</th>
        {cell(current, key, cash && i < 3)}{cell(previous, key, cash && i < 3)}
      </tr>)}</tbody>
    </table>
    <p className="muted">Montants en {currency}. {cash
      ? 'Les entrées sont à droite du zéro et les sorties à gauche. Le flux disponible déduit les achats corporels du flux d’exploitation.'
      : 'Les emprunts nets exigent les montants courants, non courants et la trésorerie. Les passifs incluent aussi les dettes non financières.'}</p>
  </>
}

export default function Fundamentals({ data, symbol, latest, valuation }: {
  data: FundamentalsData, symbol: string,
  latest: FinancialStatement, valuation: (ValuationModel) | null
}) {
  const [view, setView] = useState('sector')
  const [peer, choose] = useState('')
  const [start, change] = useState(0)
  return <section className="fundamentals" aria-label="Analyse fondamentale">
    <div className="head-row">
      <h2>Analyse fondamentale</h2><Method minPeers={data.minPeers} />
    </div>
    {data.rating && <FundamentalRating data={data} />}
    {valuation && <FairValue model={valuation} row={latest} sector={data.sector} />}
    <SegmentedControl label="Analyse des comptes" value={view} onChange={setView}
      options={[['sector', 'Secteur'], ['balance', 'Bilan'], ['flows', 'Flux']]} />
    {view === 'sector'
      ? <Sector data={data} symbol={symbol} peer={peer} onChoose={choose} />
      : <Statements periods={data.periods} currency={latest.currency} mode={view} start={start} onChange={change} />}
    {Object.keys(data.links).length > 0 && <div className="fund-sources">
      {Object.entries(data.links).map(([title, url]) => <a key={title} className="link" href={String(url)}
        target="_blank" rel="noopener noreferrer">{title} ↗</a>)}
    </div>}
  </section>
}
