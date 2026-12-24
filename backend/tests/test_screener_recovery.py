from test_api import calls, client, fake_http, H
from app import config, db, operations, screener

PATH = '/api/tasks/refresh-screener?only_if_overdue=true'
TASK = {'X-Cron-Secret': 'test-only'}


def test_recover_one_batch_and_do_not_repeat(client, monkeypatch):
    monkeypatch.setattr(config, 'CRON_SECRET', 'test-only')
    monkeypatch.setitem(config.LIMITS, 'fmp', 250)
    assert client.post(PATH, headers=H).status_code == 403
    db.cache_set('task:screener', '"deferred"')
    with db.engine.begin() as conn:
        conn.execute(db.cache.update().where(db.cache.c.key == 'task:screener').values(fetched_at=100))
    result = client.post(PATH, headers=TASK).json()
    assert result['updated'] == 5 and 0 < result['calls'] <= 20
    state = operations.latest('task:auto:')['screener']
    before = len(calls)
    repeated = client.post(PATH, headers=TASK).json()
    assert repeated['recovery_skipped'] and repeated['calls'] == 0
    assert len(calls) == before and operations.latest('task:auto:')['screener'] == state


def test_manual_run_or_busy_lock_does_not_create_auto_success(client, monkeypatch):
    monkeypatch.setattr(config, 'CRON_SECRET', 'test-only')
    with screener._lock:
        assert client.post(PATH, headers=TASK).json()['busy']
    db.cache_set('task:screener', '"ok"')
    assert client.post(PATH, headers=TASK).json()['recovery_skipped']
    assert operations.latest('task:auto:')['screener'] is None
    assert not calls
