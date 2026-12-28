from datetime import date, datetime, timezone
import hashlib

import pytest

from test_api import calls, client, fake_http, H
from test_portfolio_cash import history, lot, opening, post
from test_tasks import identity, signing_key
from app import db, operations, service, tasks, valuations
from app.errors import ProviderError

DAY = date(2026, 12, 24)
URL = '/api/tasks/fallback-valuation'
REF = 'c' * 32
DISPATCH = {'X-XTB-Delivery': REF}


def session_prices(monkeypatch, *days):
    def series(symbol, **kwargs):
        return dict(symbol=symbol, stale=False, points=[[day, price, price, price, price, None]
                                                        for day, price in days])
    monkeypatch.setattr(service, 'get_history', series)
    monkeypatch.setattr(service, 'historical_fx', lambda frm, to, day: dict(
        date=day.isoformat(), rate=0.8 if frm == 'USD' else 1.25, stale=False))


def test_utc_boundary_and_authenticated_origin(client, identity, monkeypatch):
    for hour, minute, expected in [(0, 0, 23), (22, 16, 23), (22, 17, 24), (23, 59, 24)]:
        assert valuations.due(datetime(2026, 12, 24, hour, minute, tzinfo=timezone.utc)).day == expected
    monkeypatch.setattr(valuations, 'scheduled', lambda trigger: {'trigger': trigger})
    path = '/api/tasks/valuation'
    assert client.post(path, headers=identity(path)).json() == {'trigger': 'github'}
    assert client.post(path, headers=H).status_code == 403


def test_late_run_uses_yesterday_and_skips_todays_activity(client, monkeypatch):
    ident = lot(client, 'CTO')
    opening(client, 'CTO')
    post(client, f'positions/{ident}/movements', kind='SELL', day='2026-12-25', quantity=10, price=500)
    opening(client, 'CTO', 600, kind='DEPOSIT', day='2026-12-25')
    lot(client, 'New', purchase_date='2026-12-25')
    session_prices(monkeypatch, ('2026-12-24', 110), ('2026-12-25', 500))
    monkeypatch.setattr(db, 'today', lambda: '2026-12-25')
    result = valuations.run_close(DAY, 'github', automatic=True)
    assert result['updated'] == 2 and not result['warnings']
    for name in (None, 'CTO'):
        row, = history(client, name)
        assert row['day'] == '2026-12-24' and row['net_value'] == 1590 and row['verified']
        assert row['source'] == 'reconstructed'
    assert not history(client, 'New')
    assert operations.latest('task:auto:')['valuation']['day'] == DAY.isoformat()
    monkeypatch.setattr(service, 'get_history', lambda *a, **k: pytest.fail('Aucun nouvel appel'))
    assert valuations.run_close(DAY, 'supabase', automatic=True)['recovery_skipped']
    assert operations.latest('task:auto:')['valuation']['trigger'] == 'github'


def test_weekend_holiday_and_missing_weekday(client, monkeypatch):
    lot(client, 'A')
    opening(client, 'B', 70)
    session_prices(monkeypatch, ('2026-12-24', 110), ('2026-12-29', 130))
    for day in (25, 26, 27):
        assert valuations.run_close(DAY.replace(day=day), 'github', automatic=True)['updated'] == 2
    result = valuations.run_close(DAY.replace(day=28), 'github', automatic=True)
    assert result['updated'] == 0 and result['warnings'] == ['EUR', 'USD']
    assert all(v['value'] == 1100 for v in history(client))
    assert len(history(client)) == len(history(client, 'A')) == 3
    assert len(history(client, 'B')) == 4


def test_manual_priority_and_partial_retry(client, monkeypatch):
    opening(client, 'B', 60)
    monkeypatch.setattr(db, 'today', lambda: DAY.isoformat())
    def error(*args):
        raise ProviderError('reseau', 'fx', 'Absent')
    monkeypatch.setattr(service, 'historical_fx', error)
    assert valuations.run_close(DAY, 'github', automatic=True)['warnings'] == ['EUR']
    assert history(client)[0]['source'] == 'close'
    assert client.post('/api/valuations?currency=USD', headers=H).is_success
    assert 'source' not in history(client)[0]
    session_prices(monkeypatch)
    assert valuations.run_close(DAY, 'supabase', automatic=True)['updated'] == 2
    assert len(history(client)) == 1 and 'source' not in history(client)[0]


def test_empty_busy_and_one_time_receipts(client, monkeypatch):
    assert not valuations.run_close(DAY, 'github', automatic=True)['updated']
    assert not db.records(db.valuations)
    with valuations.schedule_lock:
        assert valuations.scheduled('supabase')['busy']
    monkeypatch.setenv('RENDER_EXTERNAL_HOSTNAME', tasks.HOST)
    token = hashlib.sha256(REF.encode()).hexdigest()
    assert client.post(URL, headers=H).status_code == 403
    db.cache_set('scheduler:valuation:probe', token)
    assert client.post('/api/tasks/fallback-alerts', headers=DISPATCH).status_code == 403
    assert client.post(URL, headers=DISPATCH).status_code == 204
    assert client.post(URL, headers=DISPATCH).status_code == 403
    assert db.cache_get('scheduler:valuation:tested')[0] == 'ok'
    db.cache_set('scheduler:valuation:delivery', token)
    response = client.post(URL, headers=DISPATCH)
    assert response.status_code == 204 and not response.content
    assert operations.latest('task:auto:')['valuation']['trigger'] == 'supabase'
    assert not calls


@pytest.mark.parametrize('symbol, label, expected', [
    ('MC.PA', '2026-12-27', '2026-12-24'),
    ('SAP.DE', '2026-12-27', '2026-12-23'),
    ('RY.TO', '2026-12-28', '2026-12-24'),
    ('AAPL', '2026-12-28', '2026-12-28'),
    ('AAPL', '2025-01-09', '2025-01-08'),
    ('AI.PA', '2027-03-29', '2027-03-25'),
    ('MC.PA', '2026-07-03', '2026-07-03'),
    ('AAPL', '2026-07-03', '2026-07-02'),
    ('MC.PA', '2029-12-25', '2029-12-25'),
])
def test_local_calendar(symbol, label, expected):
    from app.closing import session
    assert session(symbol, date.fromisoformat(label)).isoformat() == expected


def test_daily_fallback_requires_confirmed_market_day(client, monkeypatch):
    from app import closing, validation
    from datetime import time
    session_prices(monkeypatch)
    monkeypatch.setattr(validation, 'today', lambda: DAY)
    quote = dict(symbol='MC.PA', price=620, market_time=DAY.isoformat(), source='alphavantage',
                 currency='EUR', fetched_at=datetime.combine(DAY, time(22, 18), timezone.utc).timestamp())
    monkeypatch.setattr(service, 'get_quote', lambda _: (quote, False))
    assert closing.closes('MC.PA', DAY, daily_quote=True) == {DAY.isoformat(): 620}
    for change in (dict(currency='USD'), dict(fetched_at=0), dict(market_time='2026-12-23')):
        monkeypatch.setattr(service, 'get_quote', lambda _: (dict(quote, **change), False))
        assert not closing.closes('MC.PA', DAY, daily_quote=True)


def test_late_run_rejects_undated_lot_preserves_valid_account(client, monkeypatch):
    lot(client, 'A', purchase_date=None)
    opening(client, 'B', 70)
    session_prices(monkeypatch, ('2026-12-24', 110))
    monkeypatch.setattr(db, 'today', lambda: '2026-12-25')
    assert valuations.run_close(DAY, 'github', automatic=True)['updated'] == 0
    assert not history(client, 'A') and not history(client)
    assert history(client, 'B')[0]['net_value'] == 70
