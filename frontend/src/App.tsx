import type { Tab, Intent, Kind } from './navigation.ts'
import React, { useCallback, useEffect, useState } from 'react'
import { api } from './api.js'
import Nav from './components/Nav.jsx'
import { onAlertRecovery } from './alertRecovery.js'
import LoginGate from './components/LoginGate.jsx'
import { Skeleton } from './components/UI.tsx'
import StockSheet from './components/StockSheet.jsx'
import Home from './pages/Home.tsx'
import Search from './pages/Search.tsx'
import Portfolio from './pages/Portfolio.tsx'
import Settings from './pages/Settings.tsx'

function currentTab(): Tab {
  const tab = new URLSearchParams(location.search).get('tab')
  return tab === 'portfolio' || tab === 'search' || tab === 'settings' ? tab : 'home'
}

function Connecting() {
  const [slow, setSlow] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), 3000)
    return () => clearTimeout(timer)
  }, [])
  return <div className="center">
    <div className="login">
      <img width="64" height="64" src="/icon.svg" alt="" />
      <h1>My XTB Ultra</h1>
      <p className="muted" role="status">{slow
        ? 'Le serveur Render se réveille peut-être. La connexion continue, tu peux laisser cette page ouverte.'
        : 'Connexion en cours…'}</p>
      <Skeleton label="Vérification de la session…" />
    </div>
  </div>
}

export default function App() {
  const [auth, setAuth] = useState('checking') // checking | needcode | ok | down
  const [tab, setTab] = useState(currentTab)
  const [intent, setIntent] = useState<Intent>(null)
  function openSheet(value: string) {
    // Une entrée transitoire permet de fermer la fiche sans quitter la liste.
    if (!history.state?.stockSheet) history.pushState({ stockSheet: true }, '')
    setSymbol(value)
  }
  function closeSheet() {
    if (history.state?.stockSheet) history.back()
    else setSymbol(null)
  }
  function go(next: Tab, target: Intent = null) {
    if (next !== tab) {
      const url = new URL(location.href)
      url.searchParams.delete('view')
      if (next === 'home') url.searchParams.delete('tab')
      else url.searchParams.set('tab', next)
      if (history.state?.stockSheet) history.replaceState(null, '', url)
      else history.pushState(null, '', url)
    }
    setIntent(target)
    setSymbol(null)
    setTab(next)
    window.scrollTo(0, 0)
  }
  useEffect(() => {
    const back = () => { setSymbol(null); setIntent(null); setTab(currentTab()) }
    window.addEventListener('popstate', back)
    return () => window.removeEventListener('popstate', back)
  }, [])
  const [symbol, setSymbol] = useState<string | null>(null)
  const [favVersion, setFavVersion] = useState(0)
  const [quotaMsg, setQuotaMsg] = useState<string | null>(null)
  const [loginError, setLoginError] = useState('')

  const check = useCallback((code?: string) => {
    setAuth('checking')
    const attempt = code ? api.login(code) : api.check()
    attempt
      .then(() => { setLoginError(''); setAuth('ok') })
      .catch((e) => {
        if (e.status === 401 || e.code === 'auth_limit') {
          setLoginError(code ? e.message : '')
          setAuth('needcode')
        }
        else setAuth('down')
      })
  }, [])

  useEffect(() => { check() }, []) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const onQuota = (e: Event) => { if (e instanceof CustomEvent && typeof e.detail === 'string') setQuotaMsg(e.detail) }
    const onUnauth = () => { setSymbol(null); setIntent(null); setAuth('needcode') }
    window.addEventListener('xtb-quota', onQuota)
    window.addEventListener('xtb-unauthorized', onUnauth)
    return () => {
      window.removeEventListener('xtb-quota', onQuota)
      window.removeEventListener('xtb-unauthorized', onUnauth)
    }
  }, [])

  useEffect(() => {
    if (auth !== 'ok') return
    return onAlertRecovery(document, localStorage,
      () => api.request('/alerts/recover', { method: 'POST' }),
      () => window.dispatchEvent(new Event('xtb-alerts-checked')))
  }, [auth])

  if (auth === 'checking') return <Connecting />
  if (auth === 'down') {
    return (
      <div className="center">
        <div className="login">
          <h1>My XTB Ultra</h1>
          <p role="alert">Le serveur ne répond pas. Vérifie ta connexion et réessaie dans un instant.</p>
          <button className="btn primary" onClick={() => check()}>Réessayer</button>
        </div>
      </div>
    )
  }
  if (auth === 'needcode') {
    return <LoginGate error={loginError} onDone={check} />
  }

  const refreshFavs = () => setFavVersion((v) => v + 1)

  return (
    <div className="app">
      <Nav tab={tab} onChange={go} />
      <main className={tab === 'home' ? 'main wide' : 'main'}>
        {quotaMsg && <div className="banner" role="alert">{quotaMsg}</div>}
        {tab === 'home' && <Home version={favVersion} onOpen={openSheet} go={go} />}
        {tab === 'search' && <Search onOpen={openSheet} sheetOpen={!!symbol} />}
        {tab === 'portfolio' && <Portfolio intent={intent} />}
        {tab === 'settings' && <Settings onDataChanged={refreshFavs} onLogout={() => { setSymbol(null); setIntent(null); setLoginError(''); setAuth('needcode') }} />}
      </main>
      {symbol && <StockSheet symbol={symbol} onStart={(kind: Kind, currency: string) => go('portfolio', { symbol, kind, currency })} onClose={closeSheet} onFavoritesChanged={refreshFavs} />}
    </div>
  )
}
