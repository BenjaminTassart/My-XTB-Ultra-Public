type Content = React.ReactNode
type Frame = { title?: Content, actions?: Content, className?: string, children: Content }
type Row = Omit<React.ButtonHTMLAttributes<HTMLButtonElement>, 'title'> & {
  title: Content, icon?: Content, subtitle?: Content, end?: Content
}
type SwitchProps<T extends number | string> = {
  label: string, options: [T, Content][], value: T, onChange: (value: T) => void,
  className?: string, disabled?: boolean
}
type Dialog = Frame & { label?: string, descriptionId?: string, onClose: () => void, busy?: boolean }

import React, { useId, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import Icon from './Icon.tsx'

export function Section({ title, actions, className = '', children, plain = false }: Frame & { plain?: boolean }) {
  return <section className={plain ? className : 'card pad ' + className}>
    {title && <div className="head-row"><h2>{title}</h2>{actions}</div>}
    {children}
  </section>
}

export function ListRow({ icon, title, subtitle, children, end, ...button }: Row) {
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

export function SegmentedControl<T extends number | string>({ label, options, value, onChange, className = '', disabled = false }: SwitchProps<T>) {
  return <div className={'seg ' + className} role="group" aria-label={label}>
    {options.map(([id, name]) => <button key={id} type="button" disabled={disabled}
      aria-pressed={id === value} onClick={() => onChange(id)}>{name}</button>)}
  </div>
}

export function Sheet({ title, label, descriptionId, children, onClose, actions, className = '', busy = false }: Dialog) {
  const ref = useRef<HTMLDialogElement>(null)
  const id = useId()
  useLayoutEffect(() => {
    const node = ref.current
    if (!node) return
    const previous = document.activeElement
    node.showModal()
    return () => {
      node.close()
      if (previous instanceof HTMLElement && previous.isConnected) previous.focus({ preventScroll: true })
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

export function Confirmation({ title, detail, label = 'Supprimer', danger = false, onCancel, onConfirm }: { title: Content, detail: Content, label?: string, danger?: boolean, onCancel: () => void, onConfirm: () => void }) {
  const descriptionId = useId()
  return <Sheet title={title} descriptionId={descriptionId} className="confirmation" onClose={onCancel}>
    <div id={descriptionId}>{detail}</div>
    <div className="confirm-actions">
      <button type="button" className="btn" onClick={onCancel}>Annuler</button>
      <button type="button" className={danger ? 'btn danger' : 'btn primary'} onClick={onConfirm}>{label}</button>
    </div>
  </Sheet>
}

export function InfoTip({ title, children }: { title: string, children: Content }) {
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

export function Empty({ children, action, onClick }: { children: Content, action?: string, onClick?: () => void }) {
  return <div className="empty">
    <p>{children}</p>
    {action && <button type="button" className="btn" onClick={onClick}>{action}</button>}
  </div>
}
