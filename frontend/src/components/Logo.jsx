import React, { useState } from 'react'
import { companyLogo } from '../logos.js'

export default function Logo({ symbol, compact = false }) {
  const { initials, src, dark } = companyLogo(symbol)
  const [result, setResult] = useState(null)
  const status = result?.src === src ? result.status : 'loading'
  return <span aria-hidden="true" data-initials={initials}
    className={'logo' + (compact ? ' logo-small' : '') + (status === 'ready' ? (dark ? ' logo-dark' : ' logo-light') : '')}>
    {src && status !== 'failed' && <img key={src} src={src} alt="" loading="lazy" decoding="async"
      referrerPolicy="no-referrer" crossOrigin="anonymous"
      onLoad={() => setResult({ src, status: 'ready' })} onError={() => setResult({ src, status: 'failed' })} />}
  </span>
}
