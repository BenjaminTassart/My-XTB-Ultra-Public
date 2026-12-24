import React, { useId, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import Icon from './Icon.jsx'

export function Section({ title, actions, className = '', children, plain = false }) {
  return <section className={plain ? className : 'card pad ' + className}>
    {title && <div className="head-row"><h2>{title}</h2>{actions}</div>}
    {children}
  </section>
}

export function ListRow({ icon, title, subtitle, children, end, ...button }) {
  return <button type="button" className="row" {...button}>
    {icon}
    <span className="row-main">
      <span className="row-title">{title}</span>
      {subtitle && <span className="row-sub">{subtitle}</span>}
      {children}
    </span>
    {end && <span className="row-end">{end}</span>}
  </button>
}

export function SegmentedControl({ label, options, value, onChange, className = '', disabled }) {
  return <div className={'seg ' + className} role="group" aria-label={label}>
    {options.map(([id, name]) => <button key={id} type="button" disabled={disabled}
      aria-pressed={id === value} onClick={() => onChange(id)}>{name}</button>)}
  </div>
}

export function Sheet({ title, label, descriptionId, children, onClose, actions, className = '', busy = false }) {
  const ref = useRef(null)
  const id = useId()
  useLayoutEffect(() => {
    const node = ref.current
    const previous = document.activeElement
    node.showModal()
    return () => {
      node.close()
      if (previous?.isConnected) previous.focus({ preventScroll: true })
    }
  }, [])
  return createPortal(<dialog className="backdrop" ref={ref} aria-label={label} aria-labelledby={label ? undefined : id}
    aria-describedby={descriptionId}
    onCancel={event => { event.preventDefault(); event.stopPropagation(); if (!busy) onClose() }}
    onClick={event => { if (!busy && event.currentTarget === event.target) onClose() }}>
    <div className={'sheet ' + className}>
      <div className="sheet-top">
        <h2 id={id}>{title}</h2>
        {actions}
        <button type="button" className="icon-btn" disabled={busy} onClick={onClose} aria-label="Fermer"><Icon name="close" /></button>
      </div>
      {children}
    </div>
  </dialog>, document.body)
}

export function Confirmation({ title, detail, label = 'Supprimer', danger = false, onCancel, onConfirm }) {
  const descriptionId = useId()
  return <Sheet title={title} descriptionId={descriptionId} className="confirmation" onClose={onCancel}>
    <div id={descriptionId}>{detail}</div>
    <div className="confirm-actions">
      <button type="button" className="btn" onClick={onCancel}>Annuler</button>
      <button type="button" className={danger ? 'btn danger' : 'btn primary'} onClick={onConfirm}>{label}</button>
    </div>
  </Sheet>
}

export function InfoTip({ title, children }) {
  const [open, setOpen] = useState(false)
  return <>
    <button className="info" type="button" aria-label={title} aria-haspopup="dialog" onClick={() => setOpen(true)}>
      <Icon name="info" />
    </button>
    {open && <Sheet title={title} className="explanation" onClose={() => setOpen(false)}>{children}</Sheet>}
  </>
}

export function Skeleton({ label = 'Chargement…' }) {
  return <div className="skeleton" role="status">
    <span className="visually-hidden">{label}</span>
    <i /><i /><i />
  </div>
}

export function Empty({ children, action, onClick }) {
  return <div className="empty">
    <p>{children}</p>
    {action && <button type="button" className="btn" onClick={onClick}>{action}</button>}
  </div>
}
