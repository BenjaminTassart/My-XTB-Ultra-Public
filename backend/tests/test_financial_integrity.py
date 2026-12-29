import json
from datetime import timedelta

import pytest

from app import db, providers, service, twelvedata, validation
from app.errors import ProviderError
from test_api import client, fake_http


ROW = ['2024-01-02', 10, 20, 5, 11, 100]


@pytest.mark.parametrize('percent', [-100, -150])
def test_impossible_variation_keeps_price(percent):
    quote = validation.check_quote(dict(symbol='AAPL', price=10, change=10, changePercent=percent), 'AAPL')
    assert quote['price'] == 10 and quote['changePercent'] is None and quote['change'] is None


@pytest.mark.parametrize('offline', [False, True])
def test_wrong_currency_never_reused(monkeypatch, offline):
    quote = dict(symbol='MC.PA', price=42, source='alphavantage', currency='USD')
    db.cache_set('quote:MC.PA', json.dumps(quote))

    def load(*args):
        if offline:
            raise ProviderError('reseau', 'alphavantage', 'Panne')
        return dict(quote, currency='EUR', price=50), 'alphavantage'

    monkeypatch.setattr(service.market, 'load', load)
    if offline:
        with pytest.raises(ProviderError):
            service.get_quote('MC.PA')
    else:
        assert service.get_quote('MC.PA')[0]['price'] == 50


@pytest.mark.parametrize('reverse', [False, True])
def test_conflicting_closes(reverse):
    rows = [ROW, [*ROW[:4], 19, 100]]
    with pytest.raises(ProviderError):
        validation.history(rows[::-1] if reverse else rows, 'fmp')


def test_conflicting_volume():
    assert validation.history([ROW, [*ROW[:5], 101]], 'fmp') == [[*ROW[:5], None]]


def test_twelve_does_not_overwrite_conflicting_close(monkeypatch):
    values = [dict(datetime=validation.today().isoformat(), open=10, high=20, low=5, close=c) for c in (11, 19)]
    meta = dict(symbol='AAPL', currency='USD', interval='1day')
    monkeypatch.setattr(twelvedata, '_get', lambda *a, **k: dict(meta=meta, values=values))
    with pytest.raises(ProviderError):
        twelvedata.history('AAPL')


@pytest.mark.parametrize('raw', [None, [], {'points': None, 'source': 'fmp'},
                                 {'points': [ROW], 'symbol': 'NVDA', 'source': 'fmp'}])
def test_invalid_history_cache_refresh(monkeypatch, raw):
    db.cache_set('history:AAPL', json.dumps(raw))
    monkeypatch.setattr(service.market, 'load', lambda *args: ([ROW], 'twelvedata'))
    assert service.get_history('AAPL')['source'] == 'twelvedata'


def test_legacy_history(monkeypatch):
    db.cache_set('history:AAPL', json.dumps([ROW]))
    monkeypatch.setattr(service.market, 'load', lambda *args: pytest.fail('cache ignoré'))
    assert service.get_history('AAPL')['points'] == [ROW]


@pytest.mark.parametrize('bad', [None, [], {'from': 'EUR', 'to': 'USD', 'date': ROW[0], 'rate': 1.1}])
def test_fx_bad_response_not_written(monkeypatch, bad):
    monkeypatch.setattr(providers, 'fx_rate', lambda *a: bad)
    with pytest.raises(ProviderError):
        service.get_fx('USD', 'EUR')
    assert not db.cache_get('fx:USD:EUR')


@pytest.mark.parametrize('offset', [1, -8])
def test_historical_fx_refresh(monkeypatch, offset):
    day = validation.today() - timedelta(days=10)
    rate = {'from': 'USD', 'to': 'EUR', 'date': day.isoformat(), 'rate': 0.9}
    db.cache_set(f'fx:history:USD:EUR:{day}', json.dumps(dict(rate, date=(day + timedelta(days=offset)).isoformat())))
    monkeypatch.setattr(providers, 'fx_rate', lambda *a: rate)
    assert service.historical_fx('USD', 'EUR', day)['date'] == day.isoformat()
