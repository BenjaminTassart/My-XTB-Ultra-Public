"""Contrôles des données de valorisation sur des cours et des changes fictifs."""
from dataclasses import replace
from datetime import datetime, timezone
import json
import time

import pytest

from test_api import H, calls, client, fake_http
from app import annual_reports, annual_updates, db, service, validation

NOW = datetime(2026, 12, 29, 15, tzinfo=timezone.utc)
FILINGS = annual_reports.FILINGS
PEERS = ('ADBE', 'ADI', 'AKAM', 'AMAT', 'AMD')


@pytest.fixture(autouse=True)
def freeze(monkeypatch):
    monkeypatch.setattr(time, 'time', NOW.timestamp)
    monkeypatch.setattr(validation, 'today', NOW.date)


def quote(ticker, price=100, **fields):
    data = dict(symbol=ticker, source='fmp', price=price, market_time=NOW.isoformat())
    db.cache_set('quote:' + ticker, json.dumps({**data, **fields}))


def model(client, symbol):
    result = client.get(f'/api/results/{symbol}?period=annual&archive=true', headers=H)
    assert result.status_code == 200 and not calls
    return result.json()['valuation']


def test_sector_quartiles_exclude_target_other_years_sectors_and_uncertain_units(client):
    url = '/api/results/AAPL?period=annual&archive=true'
    assert client.get(url).status_code == 401
    quote('AAPL', 515)
    for symbol in ('CAT', 'NVDA', 'GOOGL', 'GOOG', 'ASML', 'RUI.PA'):
        quote(symbol, 100)
    for symbol, pe in zip(PEERS, (10, 12, 15, 20, 40)):
        quote(symbol, FILINGS[symbol].rows()[0]['eps'] * pe)
    first = model(client, 'AAPL')
    assert first['quote']['price'] == 515 and first['quote']['currency'] == 'USD'
    assert [row['symbol'] for row in first['peers']] == list(PEERS)
    assert first['multiples'] == [12, 15, 20]
    quote('AAPL', 25)
    assert model(client, 'AAPL')['multiples'] == first['multiples']
    quote('AMD', 100, market_time='2026-12-28')
    short = model(client, 'AAPL')
    assert len(short['peers']) == 4 and short['multiples'] is None
    for symbol in PEERS:
        quote(symbol, FILINGS[symbol].rows()[0]['eps'] * 10)
    assert model(client, 'AAPL')['multiples'] is None


@pytest.mark.parametrize('ticker, reason', [
    ('UBI.PA', 'loss'), ('NRG.PA', 'missing'), ('BHP', 'receipt'), ('GOOG', 'classes'),
    ('GOOGL', 'classes'), ('GSK.L', 'unit'),
])
def test_unusable_shares_never_borrow_another_year_or_class(client, ticker, reason):
    assert model(client, ticker) == {'blocked': reason}


def test_only_latest_eligible_exercise_from_same_archive(client, monkeypatch):
    original = FILINGS['AAPL']
    (_, revenue, net, eps), *rest = original.years
    for date, value, blocker in [('2025-01-31', eps, 'period'), ('2027-01-31', eps, 'period'),
                                 ('2025-09-30', 0, 'loss'), ('2025-09-30', None, 'missing')]:
        newer = replace(original, years=((date, revenue, net, value), *rest))
        monkeypatch.setattr(annual_updates, 'read', lambda: ({'checked': {}}, {'AAPL': newer}))
        assert model(client, 'AAPL') == {'blocked': blocker}


@pytest.mark.parametrize('fields', [
    {'price': 0}, {'price': True}, {'price': float('nan')}, {'price': -1}, {'symbol': 'OTHER'},
    {'currency': 'EUR'}, {'source': 'other'}, {'market_time': None}, {'market_time': 'invalid'},
    {'market_time': '2026-12-28'}, {'market_time': '2026-12-29T15:00:01Z'},
    {'market_time': '2026-12-29T14:29:59Z'},
])
def test_no_market_margin_with_invalid_quote(client, fields):
    quote('AAPL', **fields)
    data = model(client, 'AAPL')
    assert data['quote'] is None and data['reason'] == 'quote'


def test_cache_must_be_fresh_and_payload_valid(client):
    quote('RUI.PA', 32, market_time='2026-12-29', currency='EUR', source='alphavantage')
    value = model(client, 'RUI.PA')['quote']
    assert value['price'] == 32 and value['expires'] == NOW.timestamp() + service.TTL_QUOTE
    for stamp in (NOW.timestamp() - service.TTL_QUOTE, NOW.timestamp() + 1):
        with db.engine.begin() as conn:
            conn.execute(db.cache.update().values(fetched_at=stamp))
        assert not model(client, 'RUI.PA')['quote']
    db.cache_set('quote:RUI.PA', '{')
    assert not model(client, 'RUI.PA')['quote']


def test_fx_is_validated_in_both_directions_and_never_fetched(client):
    assert model(client, 'TTE.PA')['reason'] == 'quote'
    quote('TTE.PA', 50, currency='EUR', source='alphavantage')
    assert model(client, 'TTE.PA')['reason'] == 'fx'
    direct = {'from': 'EUR', 'to': 'USD', 'date': '2026-12-28', 'rate': 1.25}
    for change in ({'rate': 0}, {'date': '2026-12-24'}, {'date': '2026-12-30'}, {'to': 'CAD'}):
        db.cache_set('fx:EUR:USD', json.dumps({**direct, **change}))
        assert model(client, 'TTE.PA')['quote'] is None
    db.cache_set('fx:USD:EUR', json.dumps({**direct, 'from': 'USD', 'to': 'EUR', 'rate': .8}))
    converted = model(client, 'TTE.PA')['quote']
    assert converted['price'] == 62.5 and converted['currency'] == 'USD'
    assert converted['fx'] == dict(price=50, currency='EUR', rate=1.25, date='2026-12-28')
    db.cache_set('fx:EUR:USD', json.dumps(direct))
    assert model(client, 'TTE.PA')['quote'] == converted
    with db.engine.begin() as conn:
        conn.execute(db.cache.update().where(db.cache.c.key.like('fx:%')).values(fetched_at=0))
    assert not model(client, 'TTE.PA')['quote']


def test_timestamp_limits_quote_lifetime(client):
    quote('AAPL', 100, market_time='2026-12-29T14:31:00Z')
    assert model(client, 'AAPL')['quote']['expires'] == NOW.timestamp() + 60
