from datetime import datetime

import pytest

from test_api import calls, client, fake_http, H
from app import config, db, operations, providers, screener, us_session


def utc(value):
    return datetime.fromisoformat(value + '+00:00')


@pytest.mark.parametrize('day, expected', [
    ('2026-03-06 14:29', False), ('2026-03-06 14:30', True),
    ('2026-03-09 13:30', True), ('2026-03-09 20:00', False),
    ('2026-11-02 14:29', False), ('2026-11-02 20:59', True),
    ('2026-11-26 16:00', False), ('2026-11-27 18:00', False),
    ('2026-12-24 17:59', True), ('2026-12-24 18:00', False),
    ('2026-12-25 16:00', False), ('2026-12-26 16:20', False),
    ('2027-03-26 15:19', False), ('2027-12-24 15:19', False),
    ('2027-12-31 16:00', True), ('2028-07-03 17:00', False),
])
def test_ny_session(day, expected):
    assert us_session.is_open(utc(day)) is expected


def test_christmas_and_weekend_without_charges_or_rotation(client, monkeypatch):
    monkeypatch.setattr(us_session, 'now', lambda: utc('2026-12-24 20:15'))
    monkeypatch.setattr(config, 'CRON_SECRET', 'local')
    monkeypatch.setitem(config.LIMITS, 'fmp', 250)
    db.usage_set('screener', 10)
    db.cache_set('task:screener', '"warning"')
    before = db.cache_get('task:screener')
    data = client.get('/api/screener?compact=true', headers=H).json()
    window = data['session']
    assert not window['open'] and not window['short'] and window['calendar_known']
    assert window['opens_at'] == utc('2026-12-28 14:30').timestamp()
    assert window['closes_at'] == utc('2026-12-28 21:00').timestamp()
    assert client.post('/api/screener/refresh', headers=H).json()['market_closed']
    assert db.cache_get('task:screener') == before
    for suffix in ['', '?only_if_overdue=true']:
        data = client.post('/api/tasks/refresh-screener' + suffix, headers={'X-Cron-Secret': 'local'}).json()
        assert data['market_closed'] and data['attempted'] == data['calls'] == data['updated'] == 0
        assert data['remaining'] == 30 and not data['warnings']
    assert operations.latest('task:auto:')['screener']['status'] == 'closed'
    assert db.cache_get('task:screener') == before
    assert not db.records(db.screener) and db.usage_get('screener') == 10 and not calls
    monkeypatch.setattr(us_session, 'now', lambda: utc('2026-12-28 15:19'))
    assert screener.refresh()['updated'] == 5


def test_short_day_and_holiday_are_not_missed_slots(client, monkeypatch):
    monkeypatch.setattr(us_session, 'now', lambda: utc('2026-12-24 16:00'))
    assert us_session.window()['short'] and us_session.window()['open']
    last = utc('2026-12-24 15:20').timestamp()
    assert not operations.overdue('screener', last, utc('2026-12-28 16:48'))
    assert operations.overdue('screener', last, utc('2026-12-28 16:49'))
    assert operations.overdue('alerts', last, utc('2026-12-24 20:30'))


def test_batch_crossing_close_never_starts_another_symbol(client, monkeypatch):
    monkeypatch.setitem(config.LIMITS, 'fmp', 250)
    monkeypatch.setattr(us_session, 'now', lambda: utc('2026-12-24 18:00' if calls else '2026-12-24 17:59'))
    result = screener.refresh()
    assert result['updated'] == result['attempted'] == 1
    assert len(calls) == 4


def test_stale_feed_before_first_success_stops_after_two_quotes(client, monkeypatch):
    monkeypatch.setitem(config.LIMITS, 'fmp', 250)
    quote = providers.fmp_quote

    def stale(symbol):
        return {**quote(symbol), 'market_time': '2000-01-01'}

    monkeypatch.setattr(providers, 'fmp_quote', stale)
    result = screener.refresh(automatic=True)
    assert result['updated'] == result['denied'] == 0
    assert result['stale_quotes'] == result['attempted'] == result['calls'] == len(calls) == 2
    assert result['warnings'] and len(db.records(db.screener)) == 2
    assert operations.latest('task:auto:')['screener']['counts']['stale_quotes'] == 2


def test_delayed_symbol_alone_does_not_block_others(client, monkeypatch):
    monkeypatch.setitem(config.LIMITS, 'fmp', 250)
    quote = providers.fmp_quote

    def first_old(symbol):
        result = quote(symbol)
        if symbol == sorted(screener.SYMBOLS)[0]:
            result['market_time'] = '2000-01-01'
        return result

    monkeypatch.setattr(providers, 'fmp_quote', first_old)
    result = screener.refresh()
    assert result['stale_quotes'] == 1 and result['updated'] == 4
    assert result['calls'] == 17
