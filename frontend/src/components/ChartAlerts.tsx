import type { IPriceLine, LineStyle } from 'lightweight-charts'
import type { PriceAlert, Draft } from '../chartAlerts.ts'
import type { ChartControl } from '../contracts.ts'
import type { ChartRow } from '../marketTypes.ts'
import React, { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { api } from '../api.ts'
import { alertState, nativeThreshold, priceAlerts, thresholdRequest } from '../chartAlerts.ts'
import { alertCondition, alertPrice } from '../percentageAlert.ts'
import { Confirmation } from './UI.tsx'

const styles: Record<string, [string, string, LineStyle]> = {
  armed: ['Active', 'warn', 2],
  triggered: ['Déclenchée', 'down', 0],
  spent: ['Désactivée après déclenchement', 'muted', 1],
  disabled: ['Désactivée', 'muted', 1],
  preview: ['Aperçu', 'line-2', 0],
}

function useLines(controller: ChartControl | null, frame: React.RefObject<HTMLDivElement>, items: PriceAlert[], factor: number, preview: { threshold: number, direction: string } | undefined, visible: boolean) {
  useEffect(() => {
    if (!controller || controller.disposed || !visible) return
    const { main } = controller
    const lines: IPriceLine[] = []
    function add(value: number, state: string, direction: string) {
      const [label, token, lineStyle] = styles[state]
      const color = getComputedStyle(frame.current!).getPropertyValue('--' + token).trim()
      lines.push(main.createPriceLine({ price: value * factor, color, lineStyle,
        lineWidth: state === 'preview' ? 3 : 1, axisLabelVisible: true,
        title: (direction === 'above' ? '≥ ' : '≤ ') + (state === 'spent' ? 'Désactivée' : label) }))
    }
    for (const a of items) add(a.threshold, alertState(a), a.direction)
    if (preview) add(preview.threshold, 'preview', preview.direction)
    return () => {
      if (!controller.disposed) lines.forEach(line => main.removePriceLine(line))
    }
  }, [controller, frame, items, factor, preview, visible])
}

export default function ChartAlerts({ controller, frame, selected, symbol, currency, native, factor, alerts, allowAlerts }: {
  controller: ChartControl | null, frame: React.RefObject<HTMLDivElement>,
  selected: ChartRow, symbol: string,
  currency: string, native: string,
  factor: number, alerts?: PriceAlert[],
  allowAlerts: boolean
}) {
  const [draft, setDraft] = useState<Draft | null>(null)
  const [visible, setVisible] = useState(true)
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const saving = useRef(false)
  const items = useMemo(() => priceAlerts(alerts, native), [alerts, native])
  const enabled = allowAlerts && Array.isArray(alerts) && factor > 0 && Number.isFinite(factor)
  const original = draft?.original
  const request = useMemo(() => draft && thresholdRequest(symbol, native, draft), [symbol, native, draft])
  const conflict = original && !items.some(a => a.id === original.id && a.threshold === original.threshold &&
    a.direction === original.direction && a.recurring === original.recurring && alertState(a) === 'armed')
  const duplicate = draft && request && items.some(a => a.id !== original?.id && alertState(a) === 'armed' &&
    a.threshold === request.body.threshold && a.direction === draft.direction && a.recurring === draft.recurring)
  const canSave = enabled && request && !duplicate && !conflict && !error && !busy
  useLines(controller, frame, items, factor, request?.body, visible)

  function begin(alert?: PriceAlert) {
    setVisible(true)
    setMessage('')
    setError('')
    setDraft({ original: alert, value: String(alert?.threshold ?? nativeThreshold(selected.c, factor) ?? ''),
      direction: alert?.direction || 'above', recurring: alert?.recurring ?? false })
  }

  function cancel() {
    setDraft(null)
    setConfirm(false)
    setError('')
  }

  function position(e: React.PointerEvent) {
    if (!controller || controller.disposed || !e.isPrimary || !e.currentTarget.hasPointerCapture(e.pointerId)) return
    const box = e.currentTarget.getBoundingClientRect()
    const { height, width } = controller.chart.paneSize(0)
    const y = e.clientY - box.top
    if (y < 0 || y > height || e.clientX - box.left > width) return
    const value = nativeThreshold(controller.main.coordinateToPrice(y) ?? NaN, factor)
    if (value) setDraft(d => d && ({ ...d, value: String(value) }))
  }

  function refresh() {
    window.dispatchEvent(new Event('xtb-alerts-checked'))
  }

  async function save() {
    if (!canSave || saving.current) return
    saving.current = true
    setBusy(true)
    setConfirm(false)
    try {
      await api.request(request.path, { method: request.method, body: request.body })
      setMessage(original ? 'Seuil modifié.' : 'Alerte créée.')
      setDraft(null)
      refresh()
    } catch (e) { if (!(e instanceof Error)) throw e;
      setError(e.message + ' Recharge les alertes pour vérifier le dernier état enregistré.')
    } finally {
      saving.current = false
      setBusy(false)
    }
  }

  return <section className="chart-alerts" aria-label="Alertes du graphique">
    <div className="head-row">
      <h3>Seuils de prix</h3>
      <button type="button" className="chip" disabled={!!draft} aria-pressed={visible}
        onClick={() => setVisible(v => !v)}>{visible ? 'Masquer les lignes' : 'Afficher les lignes'}</button>
    </div>
    {visible && <small className="muted">Les seuils dans la plage visible figurent aussi sur le PNG.</small>}
    {items.map((a, i) => <div key={a.id || i} className="setting">
      <span>{alertCondition(a)}<small className="muted">{styles[alertState(a)][0]}{a.recurring && ' · Récurrente'}</small></span>
      {enabled && a.id && alertState(a) === 'armed' &&
        <button type="button" className="chip" disabled={!!draft} onClick={() => begin(a)}>Déplacer</button>}
    </div>)}
    {(alerts?.length ?? 0) > items.length && <p className="muted">Les variations journalières et les seuils incompatibles sont exclus du tracé.</p>}
    {!enabled && <p className="muted">Modification indisponible. Vérifie les alertes et la devise de cotation.</p>}
    {message && <p role="status">{message}</p>}
    {!draft && enabled && <button type="button" className="btn" onClick={() => begin()}>Alerte à la clôture sélectionnée</button>}
    {draft && <>
      {enabled && !busy && !error && !conflict && frame.current && createPortal(
        <div className="threshold-picker" aria-hidden="true"
          onPointerDown={e => {
            if (!e.isPrimary || e.button !== 0) return
            e.currentTarget.setPointerCapture(e.pointerId)
            position(e)
          }}
          onPointerMove={position} onPointerUp={position} />, frame.current)}
      <p>Touche ou fais glisser dans la zone des prix, ou saisis le seuil en {native}. Seule la confirmation enregistre la modification.</p>
      {original && <p className="muted">Les seuils calculés en % du prix d’achat sont enregistrés en prix fixes. Déplacer la ligne change uniquement ce prix.</p>}
      <fieldset disabled={busy || !!error || !!conflict}>
        <label>Seuil en {native}<input className="input" type="number" step="any" min="0" max="1000000000000"
          value={draft.value} onChange={e => setDraft({ ...draft, value: e.target.value })} /></label>
        {!original && <>
          <label>Condition<select className="input" value={draft.direction} onChange={e => setDraft({ ...draft, direction: e.target.value })}>
            <option value="above">Supérieur ou égal</option><option value="below">Inférieur ou égal</option>
          </select></label>
          <label><input type="checkbox" checked={draft.recurring} onChange={e => setDraft({ ...draft, recurring: e.target.checked })} />Récurrente</label>
        </>}
      </fieldset>
      {currency !== native && request && <p>Sur le graphique · {alertPrice(request.body.threshold * factor, currency)} au taux affiché.</p>}
      {duplicate && <p role="alert">Une alerte identique est déjà active.</p>}
      {conflict && <p role="alert">L’alerte a changé. Recharge les alertes.</p>}
      {error && <p role="alert">{error}</p>}
      <div className="chips">
        {error || conflict ? <button className="btn" onClick={() => { cancel(); refresh() }}>Recharger les alertes</button>
          : <button className="btn primary" disabled={!canSave} onClick={() => setConfirm(true)}>Vérifier le seuil</button>}
        <button className="btn" disabled={busy} onClick={cancel}>Annuler</button>
      </div>
      {confirm && canSave && <Confirmation title={original ? 'Confirmer le déplacement' : 'Confirmer la création'}
        detail={<><p>{symbol} · {original && alertCondition(original) + ' → '}{alertCondition(request.body)}</p>
          <p>{draft.recurring ? 'Alerte récurrente' : 'Alerte unique'} · Vérification lors du prochain contrôle habituel.</p></>}
        label="Enregistrer le seuil" onCancel={() => setConfirm(false)} onConfirm={save} />}
    </>}
  </section>
}
