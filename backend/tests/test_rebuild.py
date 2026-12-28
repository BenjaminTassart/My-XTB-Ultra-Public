from datetime import date

import pytest

from test_api import calls, client, fake_http, H, Resp
from test_closing import session_prices
from test_portfolio_cash import history, lot, opening, post
from app import closing, db, providers, service, valuations
from app.errors import ProviderError

URL = '/api/valuations/rebuild?currency=USD&end=2025-01-06&days=6'


def test_replay_movements_and_protect_actual_values(client, monkeypatch):
    ident = lot(client, 'A')
    opening(client, 'A')
    path = f'positions/{ident}/movements'
    post(client, path, kind='SELL', day='2025-01-03', quantity=4, price=130, fees=2)
    post(client, path, kind='DIVIDEND', day='2025-01-04', price=12, fees=1)
    post(client, path, kind='SELL', day='2025-01-06', quantity=6, price=90, fees=2)
    opening(client, 'A', 25, kind='DEPOSIT', day='2025-01-04')
    opening(client, 'A', 5, kind='WITHDRAW', day='2025-01-05')
    with db.engine.begin() as conn:
        conn.execute(db.valuations.insert().values(day='2025-01-01', currency='USD', value=42))
    session_prices(monkeypatch, ('2025-01-02', 110), ('2025-01-03', 120))
    assert client.post(URL).status_code == 401
    result = client.post(URL, headers=H).json()
    assert result['added'] == 5 and not result['skipped'] and result['preserved'] == 1
    rows = history(client)
    assert rows[-1] == dict(day='2025-01-01', currency='USD', value=42)
    assert [r['net_value'] for r in reversed(rows[:-1])] == [1590, 1728, 1764, 1759, 1577]
    assert all(r['source'] == 'reconstructed' and r['verified'] for r in rows[:-1])
    assert not history(client, 'A')
    monkeypatch.setattr(service, 'get_history', lambda *a, **k: pytest.fail('Aucun nouvel appel'))
    assert client.post(URL, headers=H).json()['preserved'] == 6
    assert client.get('/api/data/export', headers=H).json()['valuation_sources'][0]['portfolio_name'] is None
    post(client, 'data/delete', scope='positions', confirmation='SUPPRIMER')
    assert db.cache_get(valuations.source_key('USD', None)) is None


def test_scope_foreign_exchange_and_missing_prices(client, monkeypatch):
    lot(client, 'A & B')
    lot(client, 'Other', purchase_date=None)
    opening(client, 'A & B')
    session_prices(monkeypatch, ('2025-01-02', 110), ('2025-01-06', 90))
    requests = []
    def series(url, params, timeout):
        requests.append(url)
        return Resp(200, dict(base='USD', rates={'2025-01-02': {'EUR': 0.9},
                                                 '2025-01-06': {'EUR': 0.85}}))
    monkeypatch.setattr(providers.requests, 'get', series)
    assert client.post(URL, headers=H).status_code == 409
    params = dict(portfolio_name='A & B', currency='EUR', days=6, end='2025-01-06')
    response = client.post('/api/valuations/rebuild', params=params, headers=H)
    assert response.json()['skipped'] == {'change': 1, 'cours': 3}
    assert len(requests) == 1 and '..' in requests[0]
    rows = client.get('/api/valuations', params=params, headers=H).json()['items']
    assert [i['net_value'] for i in rows] == pytest.approx([1390*.85, 1590*.9])
    assert not history(client, 'A & B') and not history(client)
    assert not history(client, 'Other')


def test_corrections_only_revive_invalid_reconstructions(client, monkeypatch):
    opening(client, 'B', 100)
    for url in (URL, URL + '&portfolio_name=B'):
        assert client.post(url, headers=H).json()['added'] == 6
    opening(client, 'B', 30, kind='DEPOSIT', day='2025-01-05')
    assert not history(client)[0]['verified']
    for url in (URL, URL + '&portfolio_name=B'):
        result = client.post(url, headers=H).json()
        assert result['added'] == 0 and result['revised'] == 2 and result['preserved'] == 4
    for name in ('B', None):
        assert [row['net_value'] for row in history(client, name)] == [130, 130, 100, 100, 100, 100]
        assert all(row['verified'] for row in history(client, name))
    assert not calls


def test_change_during_rebuild_and_incomplete_provider(client, monkeypatch):
    lot(client, 'A')
    def changed(*args, **kwargs):
        opening(client, 'A', 500)
        return dict(symbol='AAPL', stale=False, points=[['2025-01-02', 1, 1, 1, 1, None]])
    monkeypatch.setattr(service, 'get_history', changed)
    assert client.post(URL, headers=H).status_code == 409
    assert not history(client)
    def unavailable(*a, **kw):
        raise ProviderError('quota', 'fmp', 'Indisponible')
    monkeypatch.setattr(service, 'get_history', unavailable)
    result = client.post(URL, headers=H).json()
    assert result['skipped'] == {'cours': 5} and result['added'] == 1
    assert history(client)[0]['cash'] == 500


def test_bounds_and_empty(client):
    assert client.post(URL, headers=H).status_code == 409
    for arg in ('end=2999-01-01', 'days=0', 'days=1828', 'end=bad', 'currency=GBP'):
        assert client.post('/api/valuations/rebuild?' + arg, headers=H).status_code == 422
    assert not calls


def test_old_cache_and_future_quotes_are_not_closes(client, monkeypatch):
    import json
    from datetime import datetime, timezone
    day = date(2026, 10, 2)
    key = 'history:AAPL'
    db.cache_set(key, json.dumps([['2026-10-02', 10, 10, 10, 10, None]]))
    with db.engine.begin() as conn:
        conn.execute(db.cache.update().where(db.cache.c.key == key).values(
            fetched_at=datetime(2026, 10, 2, 15, tzinfo=timezone.utc).timestamp()))
    prices = closing.closes('AAPL', day)
    assert prices == {'2026-10-01': 102, '2026-10-02': 103}
    assert len(calls) == 1
