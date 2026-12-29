import type { Tab, Navigate } from '../navigation.ts'
import Icon from './Icon.tsx'

const ITEMS: {id: Tab, label: string, icon: string}[] = [
  { id: 'home', label: 'Accueil', icon: 'home' },
  { id: 'search', label: 'Recherche', icon: 'search' },
  { id: 'portfolio', label: 'Portefeuille', icon: 'briefcase' },
  { id: 'settings', label: 'Paramètres', icon: 'settings' },
]

export default function Nav({ tab, onChange }: {
  tab: Tab, onChange: Navigate
}) {
  return (
    <nav className="nav" aria-label="Navigation principale">
      <div className="nav-brand"><svg aria-hidden="true" width="32" height="32" viewBox="0 0 32 32">
        <path fill="currentColor" d="M1 26 5 16h6L7 26zm9 0 7-17h6l-7 17zm9 0L28 4h4l-8 22z"/>
      </svg>My XTB Ultra</div>
      {ITEMS.map((it) => (
        <button key={it.id} className={'nav-item' + (tab === it.id ? ' active' : '')}
                onClick={() => onChange(it.id)} aria-current={tab === it.id ? 'page' : undefined}>
          <Icon name={it.icon} />
          <span>{it.label}</span>
        </button>
      ))}
    </nav>
  )
}
