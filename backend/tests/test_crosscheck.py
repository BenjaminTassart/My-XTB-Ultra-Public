import json
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from app import config, crosscheck, db, twelvedata, validation
from test_api import H, Resp, client, fake_http
from test_twelvedata import setup_fallback


def prepare(client, monkeypatch, symbol='AAPL', response=None):
    calls = setup_fallback(monkeypatch, response or Resp(200, {
        'symbol': symbol, 'currency': 'USD', 'close': 202, 'timestamp': time.time() - 3}))
    stock = client.get('/api/stock/' + symbol, headers=H).json()
    assert stock.get('comparison_available') and not calls
    return calls


@pytest.mark.parametrize('symbol', ['AAPL', 'NVDA'])
def test_secondary_is_private_cached_and_independent(client, monkeypatch, symbol):
    url = '/api/stock/' + symbol + '/peer'
    calls = prepare(client, monkeypatch, symbol)
    main = db.cache_get('quote:' + symbol)
    assert client.get(url).status_code == 401
    assert not calls
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(crosscheck.peer, [symbol] * 4))
    peer = client.get(url, headers=H).json()
    assert peer['price'] == 202 and peer['source'] == 'twelvedata'
    assert results == [peer] * 4 and calls == [symbol]
    assert db.usage_get('twelvedata') == db.usage_get('crosscheck') == 1
    assert db.cache_get('quote:' + symbol) == main


@pytest.mark.parametrize('override', [{'symbol': 'NVDA'}, {'currency': 'EUR'}, {'source': 'twelvedata'},
                                      {'price': -1}, {'market_time': None}, {'market_time': '2020-01-01'}])
def test_reject_reference(client, monkeypatch, override):
    calls = prepare(client, monkeypatch)
    q = json.loads(db.cache_get('quote:AAPL')[0])
    db.cache_set('quote:AAPL', json.dumps({**q, **override}))
    assert crosscheck.peer('AAPL')['status'] == 'unavailable'
    assert not calls


def test_no_key_or_reference_or_foreign_market(client, monkeypatch):
    assert not client.get('/api/stock/AAPL', headers=H).json().get('comparison_available')
    assert crosscheck.peer('AAPL')['status'] == 'unavailable'
    calls = setup_fallback(monkeypatch)
    assert crosscheck.peer('NVDA')['status'] == 'unavailable'
    assert not crosscheck.eligible('MC.PA', dict(currency='USD', quote_source='fmp',
                                                 market_time=validation.market_time(time.time())))
    assert not calls


@pytest.mark.parametrize('response,status', [
    (Resp(429, {'message': 'private-test-key'}), 'quota'),
    (Resp(503), 'unavailable'),
    (Resp(200, dict(symbol='NVDA', currency='USD', close=100)), 'unavailable'),
    (Resp(200, dict(symbol='AAPL', currency='EUR', close=100)), 'unavailable'),
    (Resp(200, dict(symbol='AAPL', currency='USD', close=100)), 'timing'),
])
def test_error_not_retried_or_exposed(client, monkeypatch, response, status):
    calls = prepare(client, monkeypatch, response=response)
    for _ in range(2):
        assert crosscheck.peer('AAPL') == {'status': status}
    assert calls == ['AAPL']


@pytest.mark.parametrize('cap', ['minute', 'daily', 'reserve'])
def test_fallback_keeps_priority(client, monkeypatch, cap):
    calls = prepare(client, monkeypatch)
    if cap == 'minute':
        db.cache_set('twelvedata:recent-calls', json.dumps([time.time()] * 4))
    elif cap == 'daily':
        db.usage_set('crosscheck', config.LIMITS['twelvedata'] // 10)
    else:
        db.usage_set('twelvedata', config.LIMITS['twelvedata'] * 9 // 10)
    assert crosscheck.peer('AAPL') == {'status': 'quota'}
    assert not calls
    assert twelvedata.quote('AAPL')['price'] == 202
    assert calls == ['AAPL']
