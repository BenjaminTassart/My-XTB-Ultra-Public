import base64
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest

from test_api import client, fake_http, H
from app import config, db, portfolio, providers, quota, service, validation
from app.errors import ProviderError


def alert(symbol='AAPL', currency='USD'):
    with db.engine.begin() as conn:
        conn.execute(db.alerts.insert().values(id=symbol, symbol=symbol, threshold=100,
                                               currency=currency, direction='above'))


@pytest.mark.parametrize('stamp', [None, 0, 'bad', float('nan'), time.time() + 86400, time.time() - 3600])
def test_unreliable_time_cannot_trigger(monkeypatch, stamp):
    monkeypatch.setattr(providers, '_fmp', lambda *a, **k: [
        {'symbol': 'AAPL', 'price': 120, 'timestamp': stamp}])
    alert()
    q, stale = service.get_quote('AAPL')
    assert stale and q['fetched_at'] > 0
    assert portfolio.check_alerts()['warnings']
    assert db.records(db.alerts)[0]['triggered_at'] is None


@pytest.mark.parametrize('price', ['N/A', 'NaN', 'Infinity', '-1', '0', '120'])
def test_alpha_invalid_or_old_does_not_interrupt_other_alerts(monkeypatch, price):
    original = providers._get

    def fake(source, url, params):
        if source == 'alphavantage':
            return {'Global Quote': {'01. symbol': 'MC.PAR', '05. price': price,
                                     '07. latest trading day': '2020-01-02'}}
        return original(source, url, params)

    monkeypatch.setattr(providers, '_get', fake)
    alert('MC.PA', 'EUR')
    alert()
    result = portfolio.check_alerts()
    assert result['triggered'] == 1 and result['warnings']
    assert [a['symbol'] for a in db.records(db.alerts) if a['triggered_at']] == ['AAPL']
    assert bool(db.cache_get('quote:MC.PA')) == (price == '120')


@pytest.mark.parametrize('symbol,price', [('MSFT', 120), ('AAPL', -10), ('AAPL', float('inf'))])
def test_wrong_symbol_or_price_never_cached(monkeypatch, symbol, price):
    monkeypatch.setattr(providers, '_fmp', lambda *a, **kw: [{'symbol': symbol, 'price': price}])
    with pytest.raises(ProviderError):
        service.get_quote('AAPL')
    assert not db.cache_get('quote:AAPL')


def test_daily_and_timestamp_precision(monkeypatch):
    today = validation.today()
    assert validation.freshness(today.isoformat()) == 'daily'
    assert validation.freshness((today - timedelta(days=1)).isoformat()) == 'old'
    assert validation.freshness((today + timedelta(days=1)).isoformat()) == 'unknown'
    q, stale = service.get_quote('MC.PA')
    assert not stale and q['market_time'] == today.isoformat()
    q, stale = service.get_quote('AAPL')
    assert not stale and service.quote_info(q)['freshness'] == 'recent'
    monkeypatch.setattr(validation.time, 'time', lambda: q['fetched_at'] + 1900)
    assert service.quote_info(q)['freshness'] == 'old'


def test_old_cache_before_upgrade_is_refetched():
    db.cache_set('quote:AAPL', json.dumps({'price': 1, 'source': 'fmp'}))
    q, stale = service.get_quote('AAPL')
    assert not stale and q['price'] == 200.5


def test_new_subscription_excludes_old_alerts_and_preserves_retry(client, monkeypatch):
    monkeypatch.setattr(portfolio, 'push_ready', lambda: True)
    sent = []
    monkeypatch.setattr(portfolio, 'send_notification', lambda *args: sent.append(args))
    alert()
    assert portfolio.check_alerts()['triggered'] == 1
    sub = {'endpoint': 'https://fcm.googleapis.com/fcm/send/new',
           'keys': {key: base64.urlsafe_b64encode(b'a' * n).decode()
                    for key, n in [('p256dh', 65), ('auth', 16)]}}
    for _ in range(2):
        assert client.post('/api/push/subscribe', headers=H, json=sub).status_code == 200
        assert portfolio.check_alerts()['sent'] == 0
    assert not sent
    alert('MSFT')
    assert portfolio.check_alerts()['sent'] == 1
    assert sent[0][1]['tag'] == 'MSFT'
    assert portfolio.check_alerts()['sent'] == 0


def test_stale_fx_visible_and_refused_for_purchase(client):
    db.cache_set('fx:EUR:USD', json.dumps({'from': 'EUR', 'to': 'USD', 'date': '2020-01-02', 'rate': 1.1}))
    assert client.get('/api/fx?from=EUR&to=USD', headers=H).json()['stale']
    body = {'symbol': 'AAPL', 'entry_price': 80, 'quantity': 1, 'currency': 'EUR'}
    assert client.post('/api/positions', headers=H, json=body).status_code == 400
    assert not db.records(db.positions)


@pytest.mark.parametrize('rate', [0, -1, True, 'NaN', 'Infinity'])
def test_fx_bad_rate(rate):
    with pytest.raises(ProviderError):
        validation.check_fx({'from': 'USD', 'to': 'EUR', 'date': '2020-01-02', 'rate': rate}, 'USD', 'EUR')


def test_history_rejects_bad_prices_and_duplicate_days():
    row = ['2020-01-02', 2, 4, 1, 3, 10]
    assert validation.history([row, row, ['2020-01-03', 2, 1, 1, 4, 20],
                               ['2020-01-04', 2, 3, 1, 'NaN', 0]], 'fmp') == [row]


def test_atomic_limit_on_first_request(monkeypatch):
    monkeypatch.setitem(config.LIMITS, 'fmp', 1)
    barrier = Barrier(2)

    def attempt(_):
        quota.check('fmp')
        barrier.wait(timeout=5)
        try:
            quota.hit('fmp')
            return True
        except ProviderError as error:
            assert error.kind == 'quota'
            return False

    with ThreadPoolExecutor(2) as pool:
        assert sum(pool.map(attempt, range(2))) == 1
    assert db.usage_get('fmp') == 1


def test_concurrent_quotes_share_one_fetch(monkeypatch):
    barrier = Barrier(2)
    original = providers.fmp_quote
    calls = []

    def delayed(symbol):
        calls.append(symbol)
        time.sleep(0.05)
        return original(symbol)

    def request(_):
        barrier.wait(timeout=5)
        return service.get_quote('AAPL')

    monkeypatch.setattr(providers, 'fmp_quote', delayed)
    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(request, range(2))
    assert a == b and calls == ['AAPL']


def test_bad_symbol_in_profile_and_metrics(monkeypatch):
    monkeypatch.setattr(providers, '_fmp', lambda *args, **kwargs: [{'symbol': 'MSFT'}])
    for function in (providers.fmp_profile, providers.fmp_metrics):
        with pytest.raises(ProviderError):
            function('AAPL')


def test_alert_currency_mismatch(monkeypatch):
    monkeypatch.setattr(providers, '_fmp', lambda *a, **k: [
        {'symbol': 'AAPL', 'price': 120, 'currency': 'EUR', 'timestamp': time.time()}])
    alert()
    result = portfolio.check_alerts()
    assert result['warnings'] and result['triggered'] == 0
