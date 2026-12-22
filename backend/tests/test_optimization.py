import json
import threading
import time

import pytest

from test_api import H, client, fake_http
from test_sec_metrics import facts
from app import config, db, market, portfolio, providers, quota, runtime, sec_metrics, service, twelvedata
from app.errors import ProviderError


@pytest.mark.parametrize('kind', ['quota', 'reseau', 'payant', 'inconnu'])
def test_secondary_on_failure(monkeypatch, kind):
    monkeypatch.setattr(config, 'TWELVEDATA_API_KEY', 'fake')
    attempts = []

    def fail(symbol):
        attempts.append(symbol)
        raise ProviderError(kind, 'fmp', 'simulé')

    monkeypatch.setattr(providers, 'fmp_quote', fail)
    monkeypatch.setattr(providers, 'fmp_history', fail)
    monkeypatch.setattr(twelvedata, 'quote', lambda s: {'source': 'twelvedata'})
    monkeypatch.setattr(twelvedata, 'history', lambda s: [])
    assert market.load('AAPL', 'quote')[0]['source'] == 'twelvedata'
    assert market.load('AAPL', 'quote')[0]['source'] == 'twelvedata'
    assert market.load('AAPL', 'history')[1] == 'twelvedata'
    assert len(attempts) == (2 if kind == 'payant' else 3)


def test_no_us_substitution_for_foreign_stock(monkeypatch):
    monkeypatch.setattr(config, 'TWELVEDATA_API_KEY', 'fake')
    monkeypatch.setattr(twelvedata, 'quote', lambda s: pytest.fail('secours US interdit'))
    assert market.load('MC.PA', 'quote')[0]['source'] == 'alphavantage'
    monkeypatch.setattr(config, 'FMP_COVERS_WORLD', True)
    with pytest.raises(ProviderError):
        market.load('MC.PA', 'quote')[0]


def test_shared_pool_preserves_order_and_parallelism():
    barrier = threading.Barrier(4)

    def call(n):
        barrier.wait(timeout=5)
        return n

    assert runtime.batch(call, range(8)) == list(range(8))


def test_stats_private_and_cache(client):
    assert client.get('/api/quota').status_code == 401
    before = runtime.snapshot()
    service.get_quote('AAPL')
    service.get_quote('AAPL')
    after = client.get('/api/quota', headers=H).json()['runtime']
    assert after['providers']['fmp']['calls'] == before['providers']['fmp']['calls'] + 1
    assert after['cache']['hit'] == before['cache'].get('hit', 0) + 1
    assert 'AAPL' not in json.dumps(after)


def test_screener_reserve_and_attribution(monkeypatch):
    monkeypatch.setitem(config.LIMITS, 'fmp', 52)
    with quota.search_budget(50) as budget:
        quota.hit('fmp')
        db.usage_add('fmp')
        with pytest.raises(ProviderError):
            quota.hit('fmp')
    assert budget['calls'] == 1
    quota.hit('fmp')
    assert db.usage_get('fmp') == 3


def test_dynamic_sec_cik_and_historical_alias(monkeypatch):
    original = providers._fmp

    def fake(path, **kw):
        if path == '/profile':
            return [{'currency': 'USD', 'country': 'US', 'symbol': 'DEMO', 'cik': '0000012345'}]
        if path == '/ratios-ttm':
            return [{}]
        return original(path, **kw)

    seen = []

    def sec(cik):
        seen.append(cik)
        return sec_metrics.extract(facts(cik))

    monkeypatch.setattr(providers, '_fmp', fake)
    monkeypatch.setattr(sec_metrics, '_fetch', sec)
    data = service.stock('DEMO', use_sec=True)
    assert seen == [12345] and '/12345/' in data['indicators_url']
    assert sec_metrics.CIKS['GOOG'] == sec_metrics.CIKS['GOOGL']


def test_automatic_schedule_and_manual_override(monkeypatch):
    monkeypatch.setattr(config, 'ADAPTIVE_ALERTS', True)
    with db.engine.begin() as c:
        c.execute(db.alerts.insert().values(id='far', symbol='AAPL', currency='USD',
                                          threshold=300, direction='above'))
    service.get_quote('AAPL')
    with db.engine.begin() as c:
        c.execute(db.cache.update().values(fetched_at=time.time() - 1800))
    assert portfolio.check_alerts(automatic=True)['deferred'] == 1
    assert db.usage_get('fmp') == 1
    assert portfolio.check_alerts()['deferred'] == 0
    assert db.usage_get('fmp') == 2


def test_nearest_threshold_controls_symbol(monkeypatch):
    monkeypatch.setattr(config, 'ADAPTIVE_ALERTS', True)
    service.get_quote('AAPL')
    with db.engine.begin() as c:
        c.execute(db.cache.update().values(fetched_at=time.time() - 1000))
        for t in (300, 201):
            c.execute(db.alerts.insert().values(id=str(t), symbol='AAPL', currency='USD',
                                              threshold=t, direction='above'))
    assert portfolio.check_alerts(automatic=True)['deferred'] == 0
    assert db.usage_get('fmp') == 2


def test_failed_quote_deduplicated(monkeypatch):
    seen = []

    def fail(symbol):
        seen.append(symbol)
        raise ProviderError('reseau', 'fmp', 'indisponible')

    monkeypatch.setattr(service, 'get_quote', fail)
    assert isinstance(portfolio.load_quotes(['AAPL', 'AAPL'])['AAPL'], ProviderError)
    assert seen == ['AAPL']


@pytest.mark.parametrize('bad', ['old', 'no_cap', 'foreign', 'denied', 'profile'])
def test_screener_stops_before_unusable_requests(monkeypatch, bad):
    from app import screener
    from test_api import calls
    monkeypatch.setitem(config.LIMITS, 'fmp', 250)
    monkeypatch.setattr(config, 'TWELVEDATA_API_KEY', 'fake')
    monkeypatch.setattr(screener, 'SYMBOLS', ['AAPL'])
    original = providers.fmp_quote

    def quote(symbol):
        row = original(symbol)
        if bad == 'old':
            row['market_time'] = '2000-01-01'
        elif bad == 'no_cap':
            row['marketCap'] = None
        elif bad == 'foreign':
            row['currency'] = 'EUR'
        elif bad == 'denied':
            raise ProviderError('payant', 'fmp', 'indisponible')
        return row

    def fail_profile(symbol):
        raise ProviderError('reseau', 'fmp', 'indisponible')

    monkeypatch.setattr(providers, 'fmp_quote', quote)
    if bad == 'profile':
        monkeypatch.setattr(providers, 'fmp_profile', fail_profile)
    monkeypatch.setattr(twelvedata, 'quote', lambda _: pytest.fail('secours inutile'))
    result = screener.refresh()
    assert result['warnings'] and result['updated'] == 0
    assert len(calls) == result['calls'] == 1
    assert db.usage_get('screener') == 1
