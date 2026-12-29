import type { PriceHistory } from '../marketTypes.ts'
import React, { useMemo } from 'react'
import { analyzeQuantitative } from '../quantitative.ts'
import { num, pct, trend } from '../format.ts'
import { InfoTip } from './UI.tsx'

const signed = (value: number | null) => value == null ? '—' : (value > 0 ? '+' : '') + pct(value)
const sources = { demo: 'Simulation', fmp: 'FMP', twelvedata: 'Twelve Data', alphavantage: 'Alpha Vantage' }

function Metric({ label, value, color }: {
  label: string, value: React.ReactNode,
  color?: string
}) {
  return <div className="stat"><div className="stat-label">{label}</div>
    <div className={'stat-value' + (color ? ' ' + color : '')}>{value}</div></div>
}

export default function Quantitative({ history }: {
  history: PriceHistory
}) {
  const analysis = useMemo(() => analyzeQuantitative(history.points), [history.points])
  return <details className="quantitative">
    <summary>Analyse quantitative</summary>
    {!analysis ? <p className="warning">Historique invalide. Analyse indisponible.</p> : <>
      <div className="head-row">
        <p className="muted">{analysis.observations} clôtures · au {analysis.date} · {sources[history.source] || 'Source inconnue'}</p>
        <InfoTip title="Méthode de l’analyse quantitative">
          <p>Les rendements comparent les clôtures à 5, 21, 63 et 252 variations observées. La volatilité utilise l’écart-type d’échantillon des rendements simples annualisé sur 252 séances.</p>
          <p>Le drawdown mesure la pire baisse entre un sommet et un creux observés. La tendance compare la dernière clôture aux moyennes mobiles 50 et 200 séances et leur ordre. Le RSI 14 utilise le lissage de Wilder.</p>
          <p>Ces mesures descriptives excluent le change, les flux et les frais. Les dividendes et divisions ne sont pas retraités ici : ils peuvent fausser les résultats. Aucune prévision ni recommandation.</p>
          <p>Une fenêtre incomplète donne un tiret. Un trou de plus de 7 jours suspend la volatilité concernée ; des séances manquantes plus courtes peuvent rester indétectées.</p>
        </InfoTip>
      </div>
      {history.stale && <p className="warning">Historique en cache : analyse non actualisée.</p>}
      {analysis.gap && <p className="warning">Interruption de plus de 7 jours dans l’historique récent. Risque potentiellement sous-estimé.</p>}
      <h3>Momentum des cours</h3>
      <div className="grid">
        {([5, 21, 63, 252] as const).map(n => <Metric key={n} label={n + ' séances'} value={signed(analysis.returns[n])} color={trend(analysis.returns[n])} />)}
      </div>
      <h3>Risque historique</h3>
      <div className="grid">
        {([20, 252] as const).map(n => <Metric key={n} label={'Volatilité · ' + n + ' séances'} value={pct(analysis.volatility[n])} />)}
        {([63, 252] as const).map(n => <Metric key={n} label={'Drawdown max. · ' + n + ' séances'} value={pct(analysis.drawdown[n])} />)}
      </div>
      <h3>Tendance technique</h3>
      <div className="grid">
        <Metric label="RSI 14" value={num(analysis.rsi14, 1)} />
        <Metric label="Tendance observée" value={analysis.trend || '—'} />
        <Metric label="Écart MM50" value={signed(analysis.distance50)} />
        <Metric label="Écart MM200" value={signed(analysis.distance200)} />
      </div>
      <p className="muted">Les tirets indiquent un historique insuffisant ou inexploitable. Analyse des cours dans leur devise d’origine, hors effet de change et sans garantie de retraitement des dividendes ou divisions.</p>
    </>}
  </details>
}
