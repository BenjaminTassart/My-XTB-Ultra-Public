import QuoteComparison from './QuoteComparison.tsx'
import type { Stock, Holding, Indicator } from '../contracts.ts'
import type { Kind } from '../navigation.ts'
import type { PriceHistory } from '../marketTypes.ts'
import IexQuote from './IexQuote.tsx'
import Logo from './Logo.tsx'
import QuoteInfo from './QuoteInfo.tsx'
import React, { useEffect, useState } from 'react'
import { api } from '../api.ts'
import { compact, indicatorValue, money, num, signedPct, trend, quantity } from '../format.ts'
import Icon from './Icon.tsx'
import Results from './Results.tsx'
import PriceChart from './PriceChart.tsx'
import Analysis from './Analysis.tsx'
import CurrencyToggle from './CurrencyToggle.tsx'
import { InfoTip, SegmentedControl, Sheet, Skeleton } from './UI.tsx'
import { alertCondition } from '../percentageAlert.ts'
import { useRate } from '../currency.ts'

export default function StockSheet({ symbol, onClose, onStart, onFavoritesChanged }: {
  symbol: string, onClose: () => void,
  onStart: (kind: Kind, currency: string) => void, onFavoritesChanged: () => void
}) {
  const [attempt, retry] = useState(0)
  const [data, setData] = useState<Stock | null>(null)
  const [error, setError] = useState<(Error & {hasArchive?: boolean}) | null>(null)
  const [historyRequested, setHistoryRequested] = useState<string | null>(null)
  const [history, setHistory] = useState<PriceHistory | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let alive = true
    setData(null); setError(null); setHistory(null)
    api.stock(symbol).then((d) => alive && setData(d)).catch((e) => alive && setError(e))
    return () => { alive = false }
  }, [symbol, attempt])

  const [tab, setTab] = useState('overview')
  const [requested, requestResults] = useState(false)
  const [archiveRequest, openArchive] = useState(0)
  function changeTab(next: string) {
    setTab(next)
    if (next === 'results') requestResults(true)
  }

  async function toggleFavorite() {
    if (!data || busy) return
    setBusy(true)
    try {
      if (data.favorite) await api.removeFavorite(symbol)
      else await api.addFavorite(symbol)
      setData({ ...data, favorite: !data.favorite })
      onFavoritesChanged()
    } catch (e) { if (!(e instanceof Error)) throw e;
      setError(e)
    } finally {
      setBusy(false)
    }
  }

  const fx = useRate(data?.currency)
  const [holding, retryHolding] = useHolding(data?.symbol)
  const { rate, currency: shown } = fx
  const cv = (v: number | null) => (v == null ? null : v * rate)
  const t = trend(data?.change)

  const canTrack = ['USD', 'EUR', 'CAD', 'GBP', 'CHF', 'JPY'].includes(data?.currency ?? '') && !symbol.endsWith('.L')
  const etf = data?.instrument?.kind === 'ETF'
  const title = data ? <span className="sheet-head">
    <Logo symbol={symbol} />
    <span>{data.name || symbol}<small className="muted">{[symbol, data.exchange, data.instrument?.kind].filter(Boolean).join(' · ')}</small></span>
  </span> : symbol
  return <Sheet title={title} label={'Fiche ' + symbol} className="stock-sheet" onClose={onClose}
    actions={data && <button className={'icon-btn' + (data.favorite ? ' on' : '')} onClick={toggleFavorite}
      disabled={busy} aria-label={data.favorite ? 'Retirer des favoris' : 'Ajouter aux favoris'}>
      <Icon name="star" filled={data.favorite} />
    </button>}>
    {!data && !error && <Skeleton />}
    {error && <div role="alert" className="banner">{error.message}
      {!data && <button className="link" onClick={() => retry(v => v + 1)}>Réessayer</button>}
    </div>}
    {!data && error?.hasArchive && (requested
      ? <Results symbol={symbol} annualOnly />
      : <button className="btn" onClick={() => requestResults(true)}>Consulter les comptes annuels sans cours</button>)}
    {data && <>
      <div className="price-row">
        <div>
          <div className="price">{money(cv(data.price), shown)}</div>
          {(data.change != null || data.changePercent != null) && <div className={t}>
            {data.change != null && (data.change > 0 ? '+' : '') + num(cv(data.change))}
            {data.changePercent != null && ' ' + signedPct(data.changePercent)}
          </div>}
        </div>
        {data.currency && <CurrencyToggle />}
      </div>
      <div className="quote-details">
        <div>
          <QuoteInfo data={data} fx={fx} compact />
          {!data.currency && <small className="warning">Devise inconnue · conversion indisponible</small>}
        </div>
        <InfoTip title="Source et date du cours">
          <QuoteInfo data={data} fx={fx} />
          <p>Les alertes attendent une cotation valide. Les cours peuvent être différés.</p>
          {shown !== data.currency && <p>La courbe est convertie à taux constant. Sa variation exclut l’effet du change historique.</p>}
        </InfoTip>
      </div>
      {data.comparison_available && data.symbol === symbol && <QuoteComparison key={symbol} stock={data} />}
      {data.iex_available && data.symbol === symbol && tab === "overview" && <IexQuote key={symbol} stock={data} />}
      <SegmentedControl label="Rubriques de la fiche" className="tabs" value={tab} onChange={changeTab}
        options={[['overview', 'Aperçu'], ['results', 'Résultats'], ['indicators', 'Indicateurs']]} />
      <div hidden={tab !== 'overview'}>
        {data.quote_source === 'alphavantage' && historyRequested !== symbol ?
          <div className="empty">
            <button className="btn" onClick={() => setHistoryRequested(symbol)}><Icon name="chart" />Charger le graphique</button>
            <p className="muted">Jusqu’à 100 séances. Un appel Alpha Vantage si nécessaire.</p>
          </div> : <PriceChart key={symbol} symbol={symbol} factor={rate} currency={data.currency ?? ""} onHistory={setHistory}
            shownCurrency={shown} markers={holding?.symbol === symbol ? holding.markers : undefined}
            alerts={holding?.symbol === symbol ? holding.alerts : undefined}
            allowAlerts={canTrack && !(fx.stale && shown !== data.currency)} />}
        <Analysis symbol={symbol} history={history?.symbol === symbol ? history : null} />
        <Holding symbol={symbol} holding={holding} retry={retryHolding} />
        {canTrack && <div className="quick">
          <button className="btn primary" onClick={() => onStart('alerts', data.currency!)}>Créer une alerte</button>
          <button className="btn" onClick={() => onStart('positions', data.currency!)}>Ajouter une position</button>
        </div>}
        {symbol.endsWith('.L') && <p className="warning">Unité de cotation incertaine à Londres. Ajout de position et d’alerte désactivé.</p>}
        <h2>Chiffres clés</h2>
        <div className="grid">
          {data.marketCap != null && <Stat label={data.marketCapLabel || 'Capitalisation'} value={compact(cv(data.marketCap)) + (shown ? ' ' + shown : '')} />}
          {data.volume != null && <Stat label="Volume" value={compact(data.volume)} />}
          {([[ 'dayLow', 'Plus bas du jour'], ['dayHigh', 'Plus haut du jour'], ['yearLow', 'Plus bas 52 sem.'], ['yearHigh', 'Plus haut 52 sem.']] as const).map(([key, label]) =>
            <Stat key={key} label={label} value={num(cv(data[key]))} />)}
        </div>
        {!etf && <button className="row results-link" onClick={e => {
          changeTab('results')
          e.currentTarget.closest('.sheet')!.scrollTop = 0
        }}>Résultats financiers <Icon name="arrow" /></button>}
        {(etf || data.sector || data.description || data.industry || data.country) && <>
          <h2>À propos</h2>
          {etf && <p>{data.instrument?.name} · {data.instrument?.isin || symbol}</p>}
          <p className="muted">{[data.sector, data.industry, data.country].filter(Boolean).join(' · ')}</p>
          {data.description && <p className="desc">{data.description}</p>}
        </>}
        {data.warnings?.some((w) => w.section === 'profile') && <p className="muted">Profil de l’entreprise indisponible.</p>}
        {data.warnings?.some((w) => w.section) && <details>
          <summary>Détails des données indisponibles</summary>
          {data.warnings.filter((w) => w.section).map((w, i: number) => <p key={i}>
            {w.section === 'profile' ? 'Profil' : 'Indicateurs'} · {w.message}
          </p>)}
        </details>}
      </div>
      <div hidden={tab !== 'results'}>
        {requested && (etf ? <p>Les résultats d’entreprise ne s’appliquent pas à cet ETF.</p> :
          <Results key={symbol + ':' + archiveRequest} symbol={symbol} openArchive={archiveRequest > 0}
            annualOnly={data.instrument?.annual_archive} hasArchive={data.instrument?.has_archive} />)}
      </div>
      {tab === 'indicators' && (etf ? <p>Les ratios d’entreprise ne s’appliquent pas à cet ETF.</p> :
        <>{data.instrument?.has_archive && <button className="btn" onClick={() => {
          openArchive(n => n + 1)
          changeTab('results')
        }}>Bilan, flux et comparaison sectorielle</button>}
          <Indicators data={data} capital={data.marketCap == null ? null : compact(cv(data.marketCap)) + (shown ? ' ' + shown : '')} /></>)}
    </>}
  </Sheet>
}

function Stat({ label, value }: {
  label: string, value: React.ReactNode
}) {
  return <div className="stat"><div className="stat-label">{label}</div><div className="stat-value">{value}</div></div>
}

function Indicators({ data, capital }: {
  data: Stock, capital: string | null
}) {
  return <>
    <div className="head-row">
      <h2>Indicateurs</h2>
      <InfoTip title="Sources et méthodes de calcul">
        <p>Source · {data.indicators_source || 'FMP'}. Un tiret indique une valeur indisponible.</p>
        {data.indicators_note && <p>{data.indicators_note}</p>}
        {data.indicators_url && <a className="link" href={data.indicators_url} target="_blank" rel="noopener noreferrer">Consulter le dépôt SEC</a>}
      </InfoTip>
    </div>
    {data.indicators_stale && <p className="warning">Dernières valeurs enregistrées. Les indicateurs sont à vérifier.</p>}
    {!data.indicators?.length && !capital && <p className="muted">Aucun indicateur disponible pour ce titre.</p>}
    {capital && <div className="setting"><span>{data.marketCapLabel || 'Capitalisation'}</span><b>{capital}</b></div>}
    {data.indicators?.map((i: Indicator) => <div className="setting" key={i.key}>
      <span>{i.label}{i.source && <small className="muted">{i.source}</small>}
        {i.reason && <small className="muted">{i.reason}</small>}</span>
      <b>{indicatorValue(i)}</b>
    </div>)}
  </>
}

function useHolding(symbol?: string) {
  const [holding, setHolding] = useState<Holding | null>(null)
  const [attempt, retry] = useState(0)
  useEffect(() => {
    let active = true
    setHolding(null)
    if (!symbol) return
    const refresh = () => retry(n => n + 1)
    window.addEventListener('xtb-alerts-checked', refresh)
    api.request('/portfolio/holding/' + encodeURIComponent(symbol)).then(d => {
      if (active) setHolding(d)
    }).catch(e => { if (active) setHolding({ symbol, lots: [], alerts: [], markers: [], error: e.message }) })
    return () => {
      active = false
      window.removeEventListener('xtb-alerts-checked', refresh)
    }
  }, [symbol, attempt])
  return [holding, retry] as const
}

function Holding({ symbol, holding, retry }: {
  symbol: string, holding: Holding | null,
  retry: React.Dispatch<React.SetStateAction<number>>
}) {
  if (!holding) return <Skeleton label="Chargement des positions et alertes…" />
  if (holding.error || holding.symbol !== symbol) return <p className="warning">
    Positions et alertes indisponibles. <button className="link" onClick={() => retry(n => n + 1)}>Réessayer</button>
  </p>
  return <div className="holding">
    <h2>Mon portefeuille</h2>
    {!holding.lots.length && !holding.alerts.length && <small className="muted">Aucune position ouverte ni alerte sur ce titre.</small>}
    {holding.lots.map((lot, i: number) => <div className="setting" key={i}>
      <span>{lot.portfolio}</span><strong>{quantity(lot.quantity)} {lot.quantity > 1 ? 'titres' : 'titre'}</strong>
    </div>)}
    {holding.alerts.map((alert, i: number) => <div className="setting" key={i}>
      <span>{alert.daily ? 'Variation' : 'Alerte'} {alertCondition(alert)}</span>
      <small className="muted">{alert.triggered_at ? 'Déclenchée' : 'En attente'}{alert.recurring && ' · Récurrente'}</small>
    </div>)}
  </div>
}
