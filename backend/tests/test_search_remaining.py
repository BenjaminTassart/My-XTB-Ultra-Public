import pytest
from test_api import client, fake_http, calls
from app import config, db, screener, service, operations


@pytest.mark.parametrize('left', [1, 2, 3])
def test_cached_candidate_beyond_first_ten(client, monkeypatch, left):
    monkeypatch.setitem(config.LIMITS, 'fmp', 250)
    symbol = sorted(screener.SYMBOLS)[-1]
    if left in (1, 3):
        service.get_profile(symbol)
    if left <= 2:
        service.get_metrics(symbol)
    db.usage_set('screener', 40 - left)
    before = len(calls)
    result = screener.refresh()
    assert result['updated'] == result['attempted'] == 1
    assert result['calls'] == len(calls) - before == left
    assert db.usage_get('screener') == 40
    assert db.records(db.screener)[0]['symbol'] == symbol


@pytest.mark.parametrize('used', [37, 38, 39, 40])
def test_no_fit_leaves_rotation_and_quota_intact(client, monkeypatch, used):
    monkeypatch.setitem(config.LIMITS, 'fmp', 250)
    db.usage_set('screener', used)
    result = screener.refresh(automatic=True)
    assert result['budget_deferred'] and result['remaining'] == 40 - used
    assert not calls and not db.records(db.screener)
    assert operations.latest('task:auto:')['screener']['status'] == 'deferred'


def test_both_reservations_are_atomic(client):
    db.usage_set('screener', 39)
    db.usage_set('fmp', 100)
    assert not db.increment('fmp', limit=100, search_limit=40)
    assert db.usage_get('screener') == 39
    assert db.increment('fmp', limit=110, search_limit=40)
    assert not db.increment('fmp', limit=110, search_limit=40)
    assert db.usage_get('fmp') == 101 and db.usage_get('screener') == 40


@pytest.mark.parametrize('limit', ['daily', 'reserve', 'blocked'])
def test_fully_cached_stock_when_calls_unavailable(client, monkeypatch, limit):
    from app import quota
    monkeypatch.setitem(config.LIMITS, 'fmp', 250)
    symbol = sorted(screener.SYMBOLS)[-1]
    service.stock(symbol)
    if limit == 'daily':
        db.usage_set('screener', 40)
    elif limit == 'reserve':
        db.usage_set('fmp', 200)
    else:
        quota.exhaust('fmp')
    before = len(calls), db.usage_get('screener'), db.usage_get('fmp')
    result = screener.refresh(automatic=True)
    assert result['updated'] == result['attempted'] == 1
    assert not result['budget_deferred'] and not result['warnings'] and result['calls'] == 0
    assert (len(calls), db.usage_get('screener'), db.usage_get('fmp')) == before
    assert [r['symbol'] for r in db.records(db.screener)] == [symbol]


def test_fmp_reserve_accepts_one_missing_call(client, monkeypatch):
    monkeypatch.setitem(config.LIMITS, 'fmp', 250)
    service.get_profile('AAPL')
    service.get_metrics('AAPL')
    db.usage_set('fmp', 199)
    before = len(calls)
    result = screener.refresh()
    assert result['calls'] == len(calls) - before == result['updated'] == 1
    assert db.usage_get('fmp') == 200 and db.usage_get('screener') == 1


def test_cache_miss_during_zero_budget_never_calls_network(client, monkeypatch):
    monkeypatch.setitem(config.LIMITS, 'fmp', 250)
    monkeypatch.setattr(screener, 'SYMBOLS', ['AAPL'])
    monkeypatch.setattr(screener, 'estimate_calls', lambda _: {'AAPL': 0})
    db.usage_set('screener', 40)
    result = screener.refresh()
    assert result['updated'] == result['calls'] == 0 and result['warnings']
    assert not calls and db.usage_get('fmp') == 0


def test_unreadable_or_wrong_snapshot_does_not_break_other_rows(client):
    import json
    import time
    symbols = sorted(screener.SYMBOLS)[:7]
    with db.engine.begin() as conn:
        for i, symbol in enumerate(symbols):
            payload = dict(symbol=symbol, currency='USD', marketCap=100, indicators=[])
            if i == 1:
                payload['symbol'] = 'BAD'
            if i == 2:
                payload['indicators'] = [{}]
            if i == 3:
                payload['currency'] = 'EUR'
            stamp = None if i == 4 else time.time() + (3600 if i == 5 else 0)
            conn.execute(db.screener.insert().values(symbol=symbol, attempted_at=1,
                         updated_at=stamp, payload=json.dumps(payload) if i else '{'))
    result = screener.listing('', 'all', 'all', 0)
    assert result['loaded'] == 3 and result['failed'] == 4 and result['fresh'] == 1
    assert [i['outdated'] for i in result['items']] == [True, True, False]
    assert not calls
