// Lecteur personnel Node uniquement. Ne jamais importer depuis le site.
const endpoint = 'wss://stream.data.alpaca.markets/v2/iex'

export function watch(symbols, { key, secret, connect = url => new WebSocket(url),
  report = console.log, warn = console.error, fail = () => { process.exitCode = 1 },
  schedule = setTimeout, cancel = clearTimeout, now = Date.now }) {
  const trades = [...new Set(symbols.map(s => s.trim().toUpperCase()))]
  if (!trades.length || trades.length > 30 || trades.some(s => !/^[A-Z]{1,5}(?:\.[A-Z])?$/.test(s))) {
    throw new Error('Choisis 1 à 30 symboles US, par exemple AAPL MSFT.')
  }
  if (!key?.trim() || !secret?.trim()) throw new Error('Identifiants Alpaca absents.')

  let current, timer, failures = 0
  const last = new Map()
  function stop() {
    cancel(timer)
    const socket = current
    current = undefined
    socket?.close()
  }
  function abort() {
    stop()
    warn('Flux refusé ou réponse incompatible. Vérifier les droits, les symboles et les connexions actives.')
    fail()
  }
  function start() {
    const socket = current = connect(endpoint)
    let stage = 'connected'
    function retry() {
      if (current !== socket) return
      stop()
      if (++failures > 5) {
        warn('Flux interrompu. Limite de reconnexions atteinte.')
        fail()
        return
      }
      warn('Connexion interrompue. Nouvelle tentative en attente.')
      timer = schedule(start, 1000 * 2 ** (failures - 1) + Math.floor(Math.random() * 500))
    }
    timer = schedule(retry, 15000)
    socket.onerror = socket.onclose = retry
    socket.onmessage = event => {
      if (current !== socket) return
      let batch
      try { batch = JSON.parse(event.data) } catch { return abort() }
      if (!Array.isArray(batch)) return abort()
      for (const msg of batch) {
        if (!msg || msg.T === 'error') return abort()
        if (stage === 'connected' && msg.T === 'success' && msg.msg === stage) {
          stage = 'authenticated'
          socket.send(JSON.stringify({ action: 'auth', key, secret }))
        } else if (stage === 'authenticated' && msg.T === 'success' && msg.msg === stage) {
          stage = 'subscription'
          socket.send(JSON.stringify({ action: 'subscribe', trades }))
        } else if (stage === 'subscription' && msg.T === stage) {
          if (!Array.isArray(msg.trades) || !trades.every(s => msg.trades.includes(s))) return abort()
          cancel(timer)
          stage = 'reading'
          warn('IEX uniquement. En attente de transactions récentes.')
        } else if (stage === 'reading' && msg.T === 't' && trades.includes(msg.S)) {
          const { S: symbol, p: price, t: time } = msg
          if (!(price > 0) || !Number.isFinite(price) || typeof time !== 'string' ||
              !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,9})?Z$/.test(time)) continue
          const stamp = Date.parse(time)
          const age = now() - stamp
          if (!Number.isFinite(stamp) || age < -2000 || age > 30000 || stamp <= (last.get(symbol) ?? 0)) continue
          failures = 0
          last.set(symbol, stamp)
          report({ source: 'Alpaca IEX', symbol, price, currency: 'USD', time })
        }
      }
    }
  }
  start()
  return stop
}

if (import.meta.main) {
  try {
    const stop = watch(process.argv.slice(2), {
      key: process.env.APCA_API_KEY_ID, secret: process.env.APCA_API_SECRET_KEY,
      report: row => console.log(JSON.stringify(row)),
    })
    process.once('SIGINT', stop)
  } catch (error) {
    console.error(error.message)
    process.exitCode = 1
  }
}
