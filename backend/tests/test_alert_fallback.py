import hashlib
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from test_api import calls, client, fake_http, H
from app import alert_fallback as fallback, config, db, operations, portfolio, tasks

URL = '/api/tasks/fallback-alerts'
REF = 'a' * 32
DISPATCH = {'X-XTB-Delivery': REF}


def issue(monkeypatch, kind='delivery', offset=0):
    monkeypatch.setenv('RENDER_EXTERNAL_HOSTNAME', tasks.HOST)
    key = fallback.PREFIX + kind
    db.cache_set(key, hashlib.sha256(REF.encode()).hexdigest())
    if offset:
        with db.engine.begin() as conn:
            conn.execute(db.cache.update().where(db.cache.c.key == key).values(fetched_at=time.time()+offset))


def test_rejected_receipts(client, monkeypatch):
    assert client.get(URL).status_code == 405
    issue(monkeypatch)
    for headers in ({}, H, {'X-XTB-Delivery': 'wrong'}, {'X-XTB-Delivery': 'b'*32}):
        assert client.post(URL, headers=headers).status_code == 403
    monkeypatch.setenv('RENDER_EXTERNAL_HOSTNAME', 'unrelated.example')
    assert client.post(URL, headers=DISPATCH).status_code == 403
    for offset in (-305, 10):
        issue(monkeypatch, offset=offset)
        assert client.post(URL, headers=DISPATCH).status_code == 403
    for path in ('/api/tasks/check-alerts', '/api/tasks/refresh-screener', '/api/tasks/valuation'):
        assert client.post(path, headers=DISPATCH).status_code == 403
    assert not calls


def test_probe_cannot_run_or_be_replayed(client, monkeypatch):
    issue(monkeypatch, 'probe')
    monkeypatch.setattr(portfolio, 'check_alerts', lambda **kw: pytest.fail('Aucune alerte attendue'))
    r = client.post(URL + '?probe=false', headers=DISPATCH, json={'task': 'check-alerts'})
    assert r.status_code == 204 and not r.content
    assert client.post(URL, headers=DISPATCH).status_code == 403
    assert db.cache_get(fallback.PREFIX + 'tested')[0] == 'ok'
    assert operations.alert_checks() == {'last': None, 'scheduled': None}


def test_only_one_receiver(client, monkeypatch):
    issue(monkeypatch)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(fallback.consume, [REF]*4))
    assert results.count(fallback.PREFIX + 'delivery') == 1
    assert results.count(None) == 3


def test_recheck_idle_and_nearby_checks(client, monkeypatch):
    issue(monkeypatch)
    assert client.post(URL, headers=DISPATCH).status_code == 204
    checks = operations.alert_checks()
    assert checks['fallback']['status'] == 'idle' and checks['last'] is None
    db.cache_set('task:alerts', '"ok"')
    issue(monkeypatch)
    monkeypatch.setattr(portfolio, 'check_alerts', lambda **kw: pytest.fail('Contrôle déjà effectué'))
    assert client.post(URL, headers=DISPATCH).status_code == 204
    assert operations.alert_checks()['fallback']['status'] == 'recent'
    assert not calls


def test_active_check_and_late_github(client, monkeypatch):
    alert = dict(symbol='AAPL', threshold=200, direction='above', currency='USD')
    assert client.post('/api/alerts', headers=H, json=alert).is_success
    issue(monkeypatch)
    response = client.post(URL, headers=DISPATCH)
    assert response.status_code == 204 and not response.content
    assert client.post(URL, headers=DISPATCH).status_code == 403
    info = client.get('/api/alerts', headers=H).json()['checks']
    assert info['fallback']['status'] == info['checked']['status'] == 'ok'
    assert info['scheduled'] is None and REF not in str(info)
    assert len(db.records(db.alert_events)) == 1
    monkeypatch.setattr(config, 'CRON_SECRET', 'local')
    monkeypatch.setattr(portfolio, 'check_alerts', lambda **kw: pytest.fail('Double contrôle'))
    assert client.post('/api/tasks/check-alerts', headers={'X-Cron-Secret': 'local'}).json()['recovery_skipped']


def test_timeout_and_busy_are_not_successes(client, monkeypatch):
    db.cache_set(fallback.PREFIX + 'status', 'pending')
    with db.engine.begin() as c:
        c.execute(db.cache.update().values(fetched_at=time.time()-301))
    assert operations.alert_checks()['fallback']['status'] == 'timeout'
    issue(monkeypatch)
    with portfolio.recovery_lock:
        assert client.post(URL, headers=DISPATCH).status_code == 204
        assert operations.alert_checks()['fallback']['status'] == 'busy'
    assert 'checked' not in operations.alert_checks() and not calls
