import { readHistory, readStock } from "./marketValidation.ts"
import type { Stock } from './contracts.ts'
import type { PriceHistory } from './marketTypes.ts'
// Supprimer le code conservé par les anciennes versions.
localStorage.removeItem('xtb_access_code')

export class ApiError extends Error {
  status: number
  code: string
  hasArchive: boolean
  constructor(status: number, code: string, message: string, hasArchive = false) {
    super(message)
    this.hasArchive = hasArchive
    this.status = status
    this.code = code
  }
}

async function request(path: string, { method = 'GET', body }: { method?: string, body?: unknown } = {}) {
  let res
  try {
    res = await fetch('/api' + path, {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: body ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new ApiError(0, 'reseau', "Impossible de joindre le serveur. Il se réveille peut-être : réessaie dans une minute.")
  }
  let data = null
  try { data = await res.json() } catch { /* pas de JSON */ }
  if (!res.ok) {
    const d = data && data.detail
    const obj = d && typeof d === 'object' && !Array.isArray(d) ? d : null
    const code = obj?.code || 'erreur'
    const validation = Array.isArray(d) && res.status === 422 ? 'Valeurs invalides. Vérifie les dates, les quantités, les devises et les montants.' : null
    const message = validation || obj?.message || (typeof d === 'string' ? d : 'Erreur inattendue.')
    if (res.status === 401) window.dispatchEvent(new Event('xtb-unauthorized'))
    if (code === 'quota') window.dispatchEvent(new CustomEvent('xtb-quota', { detail: message }))
    throw new ApiError(res.status, code, message, obj?.has_archive === true)
  }
  return data
}

export const api = {
  request,
  login: (code: string) => request('/auth/login', { method: 'POST', body: { code } }),
  logout: () => request('/auth/logout', { method: 'POST' }),
  check: () => request('/auth/check'),
  favorites: () => request('/favorites'),
  addFavorite: (symbol: string) => request('/favorites', { method: 'POST', body: { symbol } }),
  removeFavorite: (symbol: string) => request('/favorites/' + encodeURIComponent(symbol), { method: 'DELETE' }),
  stock: (symbol: string): Promise<Stock> => request('/stock/' + encodeURIComponent(symbol)).then(data => readStock(data, symbol)),
  news: () => request('/news'),
  history: (symbol: string): Promise<PriceHistory> => request('/history/' + encodeURIComponent(symbol)).then(data => readHistory(data, symbol)),
  fx: (from: string, to: string) => request('/fx?from=' + from + '&to=' + to),
  quota: () => request('/quota'),
}
