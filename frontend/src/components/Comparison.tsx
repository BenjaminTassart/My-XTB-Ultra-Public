import type { ComparisonRow } from '../contracts.ts'
type Line = [string, (item: ComparisonRow) => React.ReactNode]
import ComparePrices from './ComparePrices.tsx'
import Logo from './Logo.tsx'
import React from 'react'
import { InfoTip } from './UI.tsx'
import { money, signedPct, indicatorValue } from '../format.ts'
import QuoteInfo from './QuoteInfo.tsx'

export default function Comparison({ rows, onOpen }: {
  rows: ComparisonRow[], onOpen: (value: string) => void
}) {
  const keys = new Map()
  for (const r of rows) {
    for (const i of r.indicators || []) {
      if (i.value != null) keys.set(i.key, ({ per: "PER", netMargin: "Marge nette", roe: "ROE", pb: "P/B", dividendYield: "Dividende" } as Record<string, string>)[i.key] || i.label)
    }
  }
  const lines: Line[] = [
    ['Type', r => r.instrument?.kind || '—'],
    ['Cours', r => r.currency ? money(r.price, r.currency) : 'Unité inconnue'],
    ['Variation séance', r => signedPct(r.changePercent)],
    ['Cotation', r => <QuoteInfo data={r} />],
    ['Secteur', r => r.sector || '—'],
    ...Array.from(keys, ([key, label]): Line => [label, r => {
      const i = r.indicators?.find((i: {key:string}) => i.key === key)
      return i?.value == null ? '—' : <>{indicatorValue(i)}<small>{i.source?.startsWith('SEC') ? i.source : 'FMP · 12 mois'}{r.indicators_stale && ' · à actualiser'}</small></>
    }]),
  ]
  return <>
    {rows.filter(r => r.error).map(r => <p role="alert" key={r.symbol}>{r.symbol} · {r.error}</p>)}
    <div className="comparison" role="region" aria-label="Comparaison des titres" tabIndex={0}>
      <table>
        <thead><tr><th scope="col">Mesure</th>{rows.map(r => <th key={r.symbol} scope="col">
          <button className="chip" onClick={() => onOpen(r.symbol)}><Logo symbol={r.symbol} compact />{r.symbol}</button>
        </th>)}</tr></thead>
        <tbody>{lines.map(([label, cell]) => <tr key={label}>
          <th scope="row">{label}</th>
          {rows.map(r => <td key={r.symbol}>{r.error ? '—' : cell(r)}</td>)}
        </tr>)}</tbody>
      </table>
    </div>
    <div className="head-row"><small className="muted">Cours en devise de cotation</small><InfoTip title="Comment lire la comparaison ?"><p> Les séances et périodes comptables peuvent différer. Les calculs SEC portent sur un exercice annuel. Un tiret indique une valeur indisponible.</p></InfoTip></div>
    <ComparePrices rows={rows} />
  </>
}
