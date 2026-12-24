from datetime import datetime, timedelta, timezone

import pytest

from test_api import client, fake_http, H
from app import db, operations, portfolio

PATH = '/api/alerts/recover'
STAMP = datetime(2026, 12, 24, 15, 7, tzinfo=timezone.utc)


def test_recovery_window_schedule_and_recent_manual_check():
    state = {'last': None, 'scheduled': None}
    assert not operations.recovery_due(state, STAMP.replace(hour=6))
    assert not operations.recovery_due(state, STAMP.replace(hour=22))
    assert not operations.recovery_due(state, STAMP + timedelta(days=2))
    assert operations.recovery_due(state, STAMP)
    state['scheduled'] = dict(at=(STAMP - timedelta(minutes=70)).timestamp())
    assert not operations.recovery_due(state, STAMP)
    state['scheduled'] = dict(at=(STAMP - timedelta(minutes=91)).timestamp())
    assert operations.recovery_due(state, STAMP)
    state['last'] = dict(at=(STAMP - timedelta(minutes=29)).timestamp())
    assert not operations.recovery_due(state, STAMP)
    state['last'] = dict(at=(STAMP - timedelta(minutes=30)).timestamp())
    assert operations.recovery_due(state, STAMP)


def test_skipped_does_not_consume_quotes_or_record_a_check(client, monkeypatch):
    assert client.post(PATH).status_code == 401
    assert client.get(PATH, headers=H).status_code == 405
    monkeypatch.setattr(operations, 'recovery_due', lambda *args: True)
    monkeypatch.setattr(portfolio, 'load_quotes', lambda symbols: pytest.fail('Aucun cours attendu'))
    assert client.post(PATH, headers=H).json() == {'recovery_skipped': True}
    assert operations.alert_checks() == {'last': None, 'scheduled': None}
    with portfolio.recovery_lock:
        assert client.post(PATH, headers=H).json()['busy']
    assert operations.alert_checks()['last'] is None


def test_recovery_never_replaces_the_scheduled_timestamp(client, monkeypatch):
    db.cache_set('task:auto:alerts', '{"status":"warning","counts":{"sent":1}}')
    with db.engine.begin() as conn:
        conn.execute(db.cache.update().where(db.cache.c.key == 'task:auto:alerts').values(fetched_at=100))
    auto = operations.alert_checks()['scheduled']
    assert auto == dict(at=100, status='warning', overdue=True)
    alert = dict(symbol='AAPL', threshold=200, direction='above', currency='USD')
    assert client.post('/api/alerts', headers=H, json=alert).is_success
    monkeypatch.setattr(operations, 'recovery_due', lambda checks, now: checks['last'] is None)
    assert client.post(PATH, headers=H).json()['triggered'] == 1
    assert client.post(PATH, headers=H).json()['recovery_skipped']
    checks = client.get('/api/alerts', headers=H).json()['checks']
    assert checks['last']['status'] == 'ok'
    assert checks['scheduled'] == auto
    assert len(db.records(db.alert_events)) == 1


def test_recovery_on_stale_price_reports_warning_without_triggering(client, monkeypatch):
    alert = dict(symbol='AAPL', threshold=200, direction='above', currency='USD')
    assert client.post('/api/alerts', headers=H, json=alert).is_success
    monkeypatch.setattr(operations, 'recovery_due', lambda *args: True)
    monkeypatch.setattr(portfolio, 'load_quotes', lambda _: {'AAPL': (dict(price=250), True)})
    response = client.post(PATH, headers=H).json()
    assert response['warnings'] and response['triggered'] == 0
    assert operations.alert_checks()['last']['status'] == 'warning'
    assert operations.alert_checks()['scheduled'] is None
    assert not db.records(db.alert_events)
