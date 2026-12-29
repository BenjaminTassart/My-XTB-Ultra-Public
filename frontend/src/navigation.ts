export type Tab = 'portfolio' | 'home' | 'search' | 'settings'
export type Kind = 'positions' | 'alerts'
export type Intent = 'activity' | 'alerts' | { kind: Kind, symbol?: string, currency?: string } | null
export type OpenStock = (symbol: string) => void
export type Navigate = (tab: Tab, target?: Intent) => void
