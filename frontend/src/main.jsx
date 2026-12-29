import Demo from './components/Demo.tsx'
import React from 'react'
import { createRoot } from 'react-dom/client'
import App from './App.tsx'
import './styles.css'
import './theme.js'

const root = createRoot(document.getElementById('root'))
function renderMode() { root.render(location.hash === '#demo' ? <Demo /> : <App />) }
window.addEventListener('hashchange', renderMode)
renderMode()

if ('serviceWorker' in navigator && import.meta.env.PROD) {
  window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js').catch(() => {}))
}
