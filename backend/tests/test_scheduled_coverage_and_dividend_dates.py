from datetime import datetime, timezone

from sqlalchemy import create_engine

from test_api import H, client, fake_http, Resp
from test_xtb import PART, DEPOSIT, DIV, PATH
from app import cash, config, db, ledger, operations, providers, screener
from backup_database import backup
from restore_database import restore


def test_replace_four_denials_within_budget(client, monkeypatch):
    monkeypatch.setitem(config.LIMITS, 'fmp', 250)
    original = providers.requests.get
    refused = set(sorted(screener.SYMBOLS)[:4])

    def restricted(url, params, **kwargs):
        if params['symbol'] in refused:
            return Resp(402, {})
        return original(url, params=params, **kwargs)

    monkeypatch.setattr(providers.requests, 'get', restricted)
    result = screener.refresh(automatic=True)
    assert result['updated'] == 4 and result['calls'] == 20
    state = operations.latest('task:auto:')['screener']
    assert state['status'] == 'warning'
    assert state['counts'] == dict(updated=4, attempted=8, denied=4, calls=20, remaining=20)
    assert screener.refresh()['calls'] == 20
    assert db.usage_get('screener') == 40


def test_stop_on_invalid_key(client, monkeypatch):
    monkeypatch.setitem(config.LIMITS, 'fmp', 250)
    monkeypatch.setattr(providers.requests, 'get', lambda *a, **k: Resp(401, {}))
    result = screener.refresh()
    assert result['attempted'] == result['calls'] == 1
    assert result['updated'] == result['denied'] == 0


def test_weekend_grace_and_legacy_status(client):
    def utc(day, hour, minute):
        return datetime(2026, 12, day, hour, minute, tzinfo=timezone.utc)

    friday = utc(18, 21, 40).timestamp()
    assert not operations.overdue('alerts', friday, utc(21, 8, 36))
    assert operations.overdue('alerts', friday, utc(21, 8, 37))
    assert not operations.overdue('screener', friday, utc(20, 17, 0))
    assert operations.overdue('valuation', friday, utc(20, 17, 0))
    db.cache_set('task:auto:valuation', '"ok"')
    assert operations.latest('task:auto:')['valuation']['status'] == 'ok'


def test_restore_in_separate_database(client, tmp_path, monkeypatch):
    opening = dict(kind='OPEN', day='2025-01-01', currency='USD', amount=10)
    assert client.post('/api/cash', headers=H, json=opening).is_success
    batch = dict(rows=[PART], flows=[DEPOSIT, DIV])
    assert client.post(PATH, headers=H, json=batch).is_success
    url = '/api/valuations?currency=USD'
    assert client.post(url, headers=H).is_success
    path = tmp_path / 'portfolio.json'
    backup(path)
    monkeypatch.setattr(db, 'engine', create_engine('sqlite:///' + str(tmp_path / 'restored.db')))
    restore(path)
    lots = ledger.lots()
    assert len(lots) == 1 and lots[0]['quantity'] == 1.5
    assert lots[0]['dividends'] == 8 and lots[0]['realized'] == 9.75
    assert cash.balances(db.records(db.cash), lots) == {'USD': 77}
    assert client.get(url, headers=H).json()['items'][0]['net_value'] == 377.75
    assert client.post(PATH, headers=H, json=batch).json()['skipped'] == 3


def test_announcements_filter_cache_and_auth(client, monkeypatch):
    from datetime import date, timedelta
    today = date.today()
    tomorrow = (today + timedelta(days=1)).isoformat()
    row = dict(symbol='AAPL', declarationDate=today.isoformat(), paymentDate=tomorrow)
    seen = []

    def data(path, symbol):
        seen.append((path, symbol))
        return [row, row, dict(row, symbol='MSFT'), dict(row, paymentDate=None),
                dict(row, declarationDate=tomorrow), dict(row, declarationDate='bad'),
                dict(row, declarationDate='2001-01-01', paymentDate='2001-01-02')]

    monkeypatch.setattr(providers, '_fmp', data)
    url = '/api/dividends/AAPL'
    assert client.get(url).status_code == 401
    for _ in range(2):
        response = client.get(url, headers=H).json()
        assert response['items'] == [dict(declared=today.isoformat(), payment=tomorrow)]
    assert seen == [('/dividends', 'AAPL')]
    assert not db.records(db.ledger)


def test_refused_announcements_cached(client):
    from test_api import calls
    for _ in range(2):
        assert client.get('/api/dividends/MC.PA', headers=H).status_code == 403
    assert len(calls) == 1
