import test from 'node:test'
import assert from 'node:assert/strict'
import { watch } from '../tools/iex.mjs'

const now = Date.parse('2026-01-05T15:00:00Z')
const tick = { T: 't', S: 'AAPL', p: 100, t: '2026-01-05T14:59:59.123456789Z' }
function setup() {
  const sockets = [], messages = [], warnings = [], output = []
  let pending
  const stop = watch(['aapl', 'AAPL'], {
    key: 'id', secret: 'private-test', now: () => now,
    connect(url) {
      assert.equal(url, 'wss://stream.data.alpaca.markets/v2/iex')
      const socket = { send: text => messages.push(JSON.parse(text)), close() { this.closed = true } }
      sockets.push(socket)
      return socket
    },
    warn: message => warnings.push(message), report: item => output.push(item), fail: () => warnings.push('failed'),
    schedule(fn, delay) { pending = { fn, delay } }, cancel() { pending = null },
  })
  const receive = (...batch) => sockets.at(-1).onmessage({ data: JSON.stringify(batch) })
  const login = () => receive({ T: 'success', msg: 'connected' }, { T: 'success', msg: 'authenticated' },
    { T: 'subscription', trades: ['AAPL'] })
  return { stop, sockets, messages, warnings, output, receive, login, pending: () => pending }
}

test('IEX refuse les jokers, dépassements et identifiants absents avant toute connexion', () => {
  for (const symbols of [[], ['*'], ['AIR.PA'], Array.from({ length: 31 }, (_, i) => String.fromCharCode(65 + i % 26) + (i < 26 ? 'A' : 'B'))]) {
    assert.throws(() => watch(symbols, {}), /symboles/)
  }
  assert.throws(() => watch(['AAPL'], {}), /Identifiants/)
})

test('IEX déduplique et filtre les transactions avant et après reconnexion', () => {
  const s = setup()
  s.receive(tick)
  s.login()
  assert.deepEqual(s.messages.map(m => m.action), ['auth', 'subscribe'])
  assert.deepEqual(s.messages[1].trades, ['AAPL'])
  s.receive({ ...tick, p: -1 }, { ...tick, S: 'MSFT' }, { ...tick, t: '2026-01-05T14:59:01Z' },
    { ...tick, t: '2026-01-05T15:01:00Z' }, tick, tick, { ...tick, t: '2026-01-05T14:59:57Z' })
  s.sockets[0].onerror()
  s.sockets[0].onclose()
  assert.ok(s.pending().delay >= 1000 && s.pending().delay < 1500)
  s.pending().fn()
  s.login()
  s.receive(tick, { ...tick, t: new Date(now).toISOString(), p: 101 })
  assert.deepEqual(s.output.map(row => row.price), [100, 101])
  s.stop()
  assert.ok(s.sockets.every(socket => socket.closed))
  assert.equal(s.pending(), null)
})

test('IEX coupe définitivement le flux sur refus sans journaliser les identifiants', () => {
  const s = setup()
  s.receive({ T: 'error', code: 402, msg: 'private-test' })
  assert.ok(s.sockets[0].closed)
  assert.equal(s.pending(), null)
  assert.equal(s.warnings.at(-1), 'failed')
  assert.doesNotMatch(s.warnings.join(' '), /private-test/)
})
