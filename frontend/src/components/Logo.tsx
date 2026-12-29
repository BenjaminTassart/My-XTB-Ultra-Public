import { useState } from 'react'
import { companyLogo } from '../logos.ts'

export default function Logo({ symbol, compact = false }: {
  symbol: string, compact?: boolean
}) {
  const { initials, src, dark } = companyLogo(symbol)
  const [result, setResult] = useState<{src: string, status: 'failed' | 'ready'} | null>(null)
  const status = result?.src === src ? result.status : 'loading'
  return <span aria-hidden="true" data-initials={initials}
    className={'logo' + (compact ? ' logo-small' : '') + (status === 'ready' ? (dark ? ' logo-dark' : ' logo-light') : '')}>
    {src && status !== 'failed' && <img key={src} src={src} alt="" loading="lazy" decoding="async"
      referrerPolicy="no-referrer" crossOrigin="anonymous"
      onLoad={() => setResult({ src, status: 'ready' })} onError={() => setResult({ src, status: 'failed' })} />}
  </span>
}
