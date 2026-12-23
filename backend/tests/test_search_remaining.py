import pytest
from test_api import client, fake_http, calls
from app import config, db, screener, service, operations


@pytest.mark.parametrize('left', [1, 2, 3])
def test_cached_candidate_beyond_first_ten(client, monkeypatch, left):
    monkeypatch.setitem(config.LIMITS, 'fmp', 250)
    symbol = sorted(screener.SYMBOLS)[-1]
    if left in (1, 3):
        service.get_profile(symbol)
    if left <= 2:
        service.get_metrics(symbol)
    db.usage_set('screener', 40 - left)
    before = len(calls)
    result = screener.refresh()
    assert result['updated'] == result['attempted'] == 1
    assert result['calls'] == len(calls) - before == left
    assert db.usage_get('screener') == 40
    assert db.records(db.screener)[0]['symbol'] == symbol


@pytest.mark.parametrize('used', [37, 38, 39, 40])
def test_no_fit_leaves_rotation_and_quota_intact(client, monkeypatch, used):
    monkeypatch.setitem(config.LIMITS, 'fmp', 250)
    db.usage_set('screener', used)
    result = screener.refresh(automatic=True)
    assert result['budget_deferred'] and result['remaining'] == 40 - used
    assert not calls and not db.records(db.screener)
    assert operations.latest('task:auto:')['screener']['status'] == 'deferred'


def test_both_reservations_are_atomic(client):
    db.usage_set('screener', 39)
    db.usage_set('fmp', 100)
    assert not db.increment('fmp', limit=100, search_limit=40)
    assert db.usage_get('screener') == 39
    assert db.increment('fmp', limit=110, search_limit=40)
    assert not db.increment('fmp', limit=110, search_limit=40)
    assert db.usage_get('fmp') == 101 and db.usage_get('screener') == 40
