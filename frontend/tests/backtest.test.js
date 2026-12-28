import test from 'node:test'
import assert from 'node:assert/strict'
import { backtest, strategies } from '../src/backtest.js'

const series = prices => prices.map((price, i) => [
  new Date(Date.UTC(2023, 0, i + 1)).toISOString().slice(0, 10), null, null, null, price,
])
const prices = (n, delta = 0) => Array.from({ length: n }, (_, i) => 100 + i * delta)
const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, a + ' ≠ ' + b)

test('série constante et référence aux mêmes dates', () => {
  for (const strategy of Object.keys(strategies)) {
    const { selected, benchmark } = backtest(series(prices(100)), { strategy, sessions: 40 })
    assert.deepEqual(selected.curve, benchmark.curve)
    assert.equal(selected.stats.orders, strategy === 'hold' ? 1 : 0)
    assert.equal(selected.stats.volatility, 0)
    assert.equal(selected.stats.success, null)
    assert.equal(selected.stats.annual, null)
  }
})

test('hausse et baisse avec initialisation avant la fenêtre', () => {
  for (const strategy of ['trend', 'momentum']) {
    const options = { strategy, sessions: 20 }
    const up = backtest(series(prices(90, 1)), options)
    assert.deepEqual(up.selected.curve, up.benchmark.curve)
    near(up.selected.stats.total, 189 / 170 - 1)
    near(up.selected.stats.exposure, 19 / 20)
    const down = backtest(series(prices(90, -1)), options)
    assert.equal(down.selected.stats.orders, 0)
    near(down.benchmark.stats.drawdown, 11 / 30 - 1)
  }
})

test('signal à J, achat à J+1, vente au cours suivant, frais et gain net', () => {
  const points = series([...prices(49), 110, 90, 120])
  const { selected, benchmark } = backtest(points, { capital: 902, fee: 2 })
  const [buy, sell] = selected.trades
  assert.equal(buy.signal, points[49][0])
  assert.equal(buy.date, points[50][0])
  assert.equal(sell.signal, buy.date)
  assert.equal(sell.date, points[51][0])
  assert.equal(buy.quantity, 10)
  assert.equal(sell.quantity, buy.quantity)
  assert.equal(selected.stats.final, sell.price * sell.quantity - sell.fee)
  assert.equal(selected.stats.final, 1198)
  assert.equal(benchmark.stats.final, 1200)
  assert.equal(selected.stats.costs, 4)
  assert.equal(selected.stats.success, 1)
  assert.equal(selected.stats.closed, 1)
})

test('RSI conserve la position entre les seuils puis sort après surachat', () => {
  const { selected } = backtest(series([...prices(15, -1), 90, 92, 130, 80]), { strategy: 'rsi' })
  assert.deepEqual(selected.trades.map(t => t.price), [90, 80])
  assert.equal(selected.stats.success, 0)
})

test('aucune modification rétroactive des positions ou valeurs par les cours futurs', () => {
  const p = prices(160).map((v, i) => v + 20 * Math.sin(i / 6))
  for (const strategy of Object.keys(strategies)) {
    const full = backtest(series(p), { strategy }).selected
    const prefix = backtest(series(p.slice(0, 120)), { strategy }).selected
    assert.deepEqual(full.curve.slice(0, prefix.curve.length), prefix.curve)
    assert.deepEqual(full.trades.filter(t => t.date <= prefix.curve.at(-1).date), prefix.trades)
  }
})

test('les frais réduisent la valeur à règles identiques', () => {
  const points = series(prices(420).map((v, i) => v + 10 * Math.sin(i / 7)))
  for (const strategy of Object.keys(strategies)) {
    const gross = backtest(points, { strategy }).selected
    const net = backtest(points, { strategy, fee: 3 }).selected
    assert.ok(net.curve.every((p, i) => p.value <= gross.curve[i].value))
    assert.ok(Number.isFinite(net.stats.annual))
  }
})

test('volatilité, drawdown et annualisation incluent le premier intervalle', () => {
  const { selected } = backtest(series([100, 100, 50]), { strategy: 'hold' })
  near(selected.stats.drawdown, -0.5)
  near(selected.stats.volatility, Math.sqrt(0.125 * 252))
  const year = backtest(series([...prices(365), 110]), { strategy: 'hold' })
  near(year.selected.stats.annual, 0.1)
})

test('un gain brut inférieur aux frais ne compte pas comme un succès', () => {
  const points = series([...prices(49), 110, 90, 90.2])
  const { selected } = backtest(points, { capital: 902, fee: 2 })
  near(selected.stats.final, 900)
  assert.equal(selected.stats.success, 0)
  assert.ok(backtest(points, { capital: 100, fee: 75 }).error)
})

test('refuse dates, cours, lacunes et périodes inexploitables', () => {
  for (const bad of [NaN, Infinity, null, 0, -1, '100'])
    assert.ok(backtest(series([...prices(60), bad])).error)
  for (const date of ['2023-02-29', '2023-01-01', '2024-01-01']) {
    const points = series(prices(60))
    points.at(-1)[0] = date
    assert.ok(backtest(points).error)
  }
  assert.ok(backtest(series(prices(51))).error)
  for (const options of [{ sessions: 11 }, { sessions: 1 }, { fee: -1 }, { capital: 0 }, { fee: Infinity }])
    assert.ok(backtest(series(prices(60)), options).error)
})
