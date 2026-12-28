import json
from datetime import date, datetime, timezone

from test_api import calls, client, fake_http, H
from app import db, ranking, us_session

DAY = date(2026, 12, 23)
NOW = datetime(2026, 12, 23, 16, tzinfo=timezone.utc)
WINDOW = ranking.dates(date(2026, 12, 22), 41)
PATH = '/api/screener/ranking'


def series():
    return 'fmp', {day: (100 + i, 300 if i == 40 else 100) for i, day in enumerate(WINDOW)}


def save(key, data, age=0):
    db.cache_set(key, json.dumps(data))
    with db.engine.begin() as conn:
        conn.execute(db.cache.update().where(db.cache.c.key == key).values(fetched_at=NOW.timestamp() - age))


def test_scores_and_missing_data():
    source, prices = series()
    row = ranking.score('AAPL', WINDOW, (source, prices), (None, {}))
    assert row['facts']['volumeRatio'] == 3 and row['profiles']['volume'] == 75
    assert row['scores']['quality'] == 60 and 'valuation' not in row['scores']
    assert {'trend', 'compression'} <= row['profiles'].keys()
    prices[WINDOW[-1]] = (140, None)
    row = ranking.score('AAPL', WINDOW, (source, prices), (None, {}))
    assert 'liquidity' not in row['scores'] and 'volume' not in row['profiles']
    del prices[WINDOW[-2]]
    assert ranking.score('AAPL', WINDOW, (source, prices), (None, {})) is None
    prices[WINDOW[-2]] = (100, 100)
    assert 'rebound' in ranking.score('AAPL', WINDOW, (source, prices), (None, {}))['profiles']


def test_sector_class_favorite_and_stable_order():
    symbols = ['MSFT', 'AAPL', 'GOOG', 'GOOGL', 'JPM', 'XOM', 'WMT']
    rows = ranking.ranking(symbols, date(2026, 12, 22), {s: series() for s in symbols}, {})
    picked = ranking.picks(rows, ['GOOG'])
    assert len(picked) == len({r['sector'] for r in picked}) == 3
    assert [r['symbol'] for r in picked] == ['AAPL', 'JPM', 'WMT']
    assert ranking.picks(rows[::-1], ['GOOG']) == picked


def test_protected_fresh_only_no_network(client):
    assert client.get(PATH).status_code == 401
    metrics = [dict(key=k, value=v) for k, v in dict(per=12, pb=2, roe=.25, peg=1).items()]
    save('metrics:AAPL', metrics)
    save('metrics:JPM', metrics, 86400)
    save('metrics:MSFT', metrics, -60)
    data = client.get(PATH, headers=H).json()
    assert [r['symbol'] for r in data['items']] == ['AAPL']
    assert data['items'][0]['profiles']['value'] > 50
    assert not calls and not data['past']


def test_daily_snapshot_and_no_future_prices(client, monkeypatch):
    points = [[day, p, p, p, p, v] for day, (p, v) in series()[1].items()]
    save('history:AAPL', points + [['2026-12-23', 1, 1, 1, 1, 1]])
    ranking.record(['AAPL'])
    db.add_favorite('AAPL')
    ranking.record(['AAPL'])
    past = client.get(PATH, headers=H).json()['past']
    assert len(past) == 1 and past[0]['items'][0]['price'] == 140
    assert not past[0]['due'] and not calls
    monkeypatch.setattr(us_session, 'now', lambda: datetime(2026, 12, 28, 16, tzinfo=timezone.utc))
    for symbol, finish in [('SPY', 105), ('AAPL', 110)]:
        data = [['2026-12-23', 100, 100, 100, 100, 10], ['2026-12-24', finish, finish, finish, finish, 10]]
        save('history:' + symbol, data, -4 * 86400)
        ranking.record(['AAPL'])
    result = client.get(PATH, headers=H).json()['past'][0]['items'][0]['results']
    assert list(result) == ['1'] and round(result['1']['relative'], 3) == .05
    assert not calls


def test_missing_session_cannot_shift_horizon():
    days = ranking.schedule(DAY)
    assert days[2] == '2026-12-28'
    prices = {d: (100, None) for d in days}
    stock = prices.copy()
    del stock[days[2]]
    batch = dict(day=days[0], items=[dict(symbol='AAPL', results={})])
    ranking.evaluate(batch, {'SPY': ('fmp', prices), 'AAPL': ('fmp', stock)}, date.fromisoformat(days[-1]))
    assert list(batch['items'][0]['results']) == ['1']
    ranking.evaluate(batch, {'SPY': ('fmp', prices), 'AAPL': ('fmp', prices)}, date.fromisoformat(days[-1]))
    assert list(batch['items'][0]['results']) == ['1', '5', '21']


def test_rotation_without_provider_budget_keeps_research_independent(client, monkeypatch):
    from app import config, screener
    monkeypatch.setitem(config.LIMITS, 'fmp', 0)
    save('history:AAPL', [[d, p, p, p, p, v] for d, (p, v) in series()[1].items()])
    screener.refresh()
    assert len(ranking.batches()) == 1
    assert not calls and not db.usage_get('screener')


def test_provisional_or_stale_history_excluded(client):
    points = [[d, p, p, p, p, v] for d, (p, v) in series()[1].items()]
    save('history:MSFT', points, 86400)
    save('history:AAPL', points[:-1])
    save('history:JPM', points + [points[-1]])
    assert not client.get(PATH, headers=H).json()['items']
    assert not calls
