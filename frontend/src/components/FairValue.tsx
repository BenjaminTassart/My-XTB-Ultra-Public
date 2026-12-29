import type { FinancialStatement } from '../marketTypes.ts'
import type { ValuationModel } from '../fairValue.ts'
import React, { useEffect, useState } from 'react'
import { fairValue, initialAssumptions } from '../fairValue.ts'
import { money, num, quantity, signedPct } from '../format.ts'
import { InfoTip } from './UI.tsx'

const names = ['Prudent', 'Central', 'Optimiste']
const sources: Record<string, string> = { fmp: 'FMP', alphavantage: 'Alpha Vantage', twelvedata: 'Twelve Data' }
const reasons: Record<string, string> = {
  missing: 'Le bénéfice par action dilué manque pour le dernier exercice.',
  loss: 'Cette méthode exige un bénéfice par action et un résultat net positifs.',
  period: 'Le dernier exercice est trop ancien ou sa date est incohérente.',
  unit: 'L’unité du cours londonien, livre ou penny, reste incertaine.',
  receipt: 'Le nombre d’actions représentées par le titre américain reste à vérifier.',
  classes: 'Plusieurs classes sont cotées. Le bénéfice propre à cette classe reste à vérifier.',
  currency: 'La devise des comptes n’est pas prise en charge.',
}
const stamp = (date: string) => date.length === 10 ? date.split('-').reverse().join('/') :
  new Date(date).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })
const amount = (value: number, currency: string) => value < .01
  ? quantity(value) + ' ' + currency : money(value, currency, value < 1 ? 4 : 2)

function Method({ model, sector }: {
  model: ValuationModel, sector: string
}) {
  return <InfoTip title="Calcul de la juste valeur">
    <h3>Valeur par action</h3>
    <p>On multiplie le bénéfice dilué par action (BPA) du dernier exercice archivé par trois hypothèses de PER. Un PER de 15 signifie qu’une action vaut 15 fois son bénéfice annuel dans ce scénario. La note fondamentale ne modifie pas le calcul.</p>
    <h3>Marge de sécurité</h3>
    <p>La marge vaut (valeur estimée − prix) / valeur estimée. Si la valeur est de 100 € et le prix de 80 €, la marge est de 20 %. Une marge négative signale un prix supérieur à l’estimation.</p>
    <p>La barre représente la valeur du scénario. Le trait vertical indique le cours ou le prix simulé.</p>
    <p>Le seuil correspond à la valeur diminuée de la marge souhaitée. Modifier cette marge déplace le seuil et conserve la valeur estimée.</p>
    <h3>Choix des PER</h3>
    <p>À partir de {model.minimum} autres sociétés du même secteur, de la même place et de la même devise de comptes, les PER initiaux correspondent aux premier quartile, médiane et troisième quartile. Les clôtures doivent être de la même année. Les cours proviennent du cache au moment de la consultation.</p>
    <p>Sans trois niveaux distincts exploitables, les PER de 10, 15 et 20 sont des exemples à personnaliser. Les bénéfices exceptionnels et les différences de croissance peuvent fausser ces comparaisons.</p>
    {model.peers.length > 0 && <>
      <h3>{sector} · PER observés</h3>
      {model.peers.map((p) => <p key={p.symbol}><strong>{p.symbol} · {num(p.pe)} ×</strong><br />
        {sources[p.source]} · {stamp(p.date)}</p>)}
    </>}
  </InfoTip>
}

function Comparison({ result, model, currency }: {
  result: Extract<ReturnType<typeof fairValue>, { scenarios: unknown }>, model: ValuationModel,
  currency: string
}) {
  const { price, simulated } = result
  const { quote, reason } = model
  if (simulated && price != null) return <p className="value-quote">Prix simulé · {amount(price, currency)}</p>
  if (!quote || price == null) return <p className="muted">{reason === 'fx'
    ? 'Change ' + model.listedCurrency + '/' + currency + ' indisponible ou ancien.'
    : 'Aucun cours récent utilisable.'} Saisis un prix en {currency} pour simuler la marge.</p>
  return <p className="value-quote">Cours · {amount(price, currency)}
    <small>{sources[quote.source]} · {stamp(quote.market_time)}</small>
    {quote.fx && <small>{amount(quote.fx.price, quote.fx.currency)} × {num(quote.fx.rate, 6)} · change du {stamp(quote.fx.date)}</small>}
  </p>
}

function Scenarios({ result, currency }: {
  result: Extract<ReturnType<typeof fairValue>, { scenarios: unknown }>, currency: string
}) {
  const { price, scenarios } = result
  const scale = Math.max(scenarios[2].value, price ?? 0)
  return <dl className="value-list">
    {scenarios.map(({ value, multiple, threshold, margin }, i) => <div key={names[i]}>
      <dt>{names[i]} <span className="muted">· {quantity(multiple)} ×</span></dt>
      <dd><strong>{amount(value, currency)}</strong></dd>
      <dd className="value-scale" aria-hidden="true">
        <i style={{ width: value / scale * 100 + '%' }} />
        {price != null && <b style={{ left: price / scale * 100 + '%' }} />}
      </dd>
      <dd className="value-meta">
        <span>Seuil · {amount(threshold, currency)}</span>
        {margin != null && <span>Marge {signedPct(margin * 100)}</span>}
      </dd>
    </div>)}
  </dl>
}

function Simulator({ model, row, sector }: {
  model: ValuationModel, row: FinancialStatement,
  sector: string
}) {
  const [inputs, update] = useState(() => initialAssumptions(model.multiples))
  const [, refresh] = useState(0)
  const expires = model.quote?.expires
  useEffect(() => {
    if (!expires) return
    const check = () => refresh(v => v + 1)
    const timer = setTimeout(check, Math.max(0, expires * 1000 - Date.now() + 1))
    document.addEventListener('visibilitychange', check)
    return () => {
      clearTimeout(timer)
      document.removeEventListener('visibilitychange', check)
    }
  }, [expires])
  const result = fairValue(row, model, inputs, Date.now())
  const { currency } = row
  const field = (label: string, value: string, change: (text: string) => void) => <label>{label}
    <input className="input" type="text" inputMode="decimal" autoComplete="off" maxLength={14}
      value={value} onChange={event => change(event.target.value)} />
  </label>
  return <>
    <div className="head-row">
      <h3>Juste valeur<small>BPA dilué · {row.date.slice(0, 7).split('-').reverse().join('/')} · {money(row.eps, currency, 6)}</small></h3>
      <Method model={model} sector={sector} />
    </div>
    <details>
      <summary>Modifier les hypothèses</summary>
      <div className="value-inputs">
        {names.map((name, i) => <React.Fragment key={name}>
          {field('PER ' + name.toLowerCase(), inputs.pe[i], value => update({ ...inputs, pe: inputs.pe.map((v, j) => i === j ? value : v) }))}
        </React.Fragment>)}
      </div>
      <div className="value-inputs">
        {field('Marge de sécurité (%)', inputs.discount, discount => update({ ...inputs, discount }))}
        {field('Prix simulé (' + currency + ')', inputs.price, price => update({ ...inputs, price }))}
      </div>
      <button type="button" className="link" onClick={() => update(initialAssumptions(model.multiples))}>Réinitialiser les hypothèses</button>
    </details>
    <div aria-live="polite">
      {!result.scenarios ? <p className="warning">{result.error}</p> : <>
        <p className="muted">{result.custom ? 'PER personnalisés' : model.multiples
          ? 'PER du secteur · ' + model.peers.length + ' sociétés · ' + stamp(new Date(model.asOf * 1000).toISOString().slice(0, 10))
          : 'PER d’exemple · ' + (model.peers.length < model.minimum
            ? model.peers.length + '/' + model.minimum + ' comparables disponibles.'
            : 'Quartiles non exploitables.')}</p>
        <Comparison result={result} model={model} currency={currency} />
        <p className="muted">Marge de sécurité visée · {quantity(result.discount)} %</p>
        <Scenarios result={result} currency={currency} />
      </>}
    </div>
    <p className="muted">Simulation en {currency}. Vérifie les divisions d’actions et les attributions gratuites intervenues depuis la publication. Ces scénarios ne prédisent pas le cours.</p>
  </>
}

export default function FairValue({ model, row, sector }: {
  model: ValuationModel, row: FinancialStatement,
  sector: string
}) {
  return <section className="fair-value" aria-label="Juste valeur">
    {model.blocked ? <>
      <h3>Juste valeur indisponible</h3>
      <p className="muted">{reasons[model.blocked]}</p>
    </> : <Simulator model={model} row={row} sector={sector} />}
  </section>
}
