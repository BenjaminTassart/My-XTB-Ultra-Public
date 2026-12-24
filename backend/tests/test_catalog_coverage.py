import time

from test_api import calls, client, fake_http, H, Resp
from app import catalog, config, db, screener, service, universe, providers


def test_catalog_navigation_without_provider(client):
    symbols = [s for _, items in universe.SECTORS.values() for s in items.split()]
    assert len(symbols) == len(set(symbols)) == 77
    assert all(catalog.ITEMS[s]['name'] != s or s in ('IBM', 'RTX', 'SLB') for s in symbols)
    rows = client.get('/api/catalog', headers=H).json()['items']
    assert all(i['catalog_sector'] is None for i in rows if i['kind'] == 'ETF')
    european = [i for i in rows if i['place'] != 'États-Unis' and i['kind'] == 'Action']
    assert len(european) == 30
    assert all(i['catalog_sector'] in universe.SECTORS for i in european)
    assert not calls


def test_compact_listing_preserves_criteria_and_does_not_change_api(client, monkeypatch):
    monkeypatch.setitem(config.LIMITS, 'fmp', 250)
    screener.refresh()
    before = len(calls)
    listing = client.get('/api/screener?compact=true', headers=H).json()['items']
    assert listing and all(row['presets'] == ['margin'] and 'indicators' not in row for row in listing)
    standard = client.get('/api/screener', headers=H).json()['items']
    assert all('indicators' in r and 'presets' not in r for r in standard)
    assert client.get('/api/screener?compact=true').status_code == 401
    assert len(calls) == before


def test_blocked_title_skips_network_then_reenters_rotation(client, monkeypatch):
    monkeypatch.setitem(config.LIMITS, 'fmp', 250)
    monkeypatch.setattr(screener, 'SYMBOLS', ['AAPL'])
    with monkeypatch.context() as m:
        m.setattr(providers.requests, 'get', lambda *a, **k: Resp(402, {}))
        assert screener.refresh()['denied'] == 1
    for interval, expected in ((2, 0), (31, 1)):
        with db.engine.begin() as c:
            c.execute(db.screener.update().values(attempted_at=time.time()-interval*86400))
        assert screener.listing('', 'all', 'all', 0)['paused'] == 1 - expected
        result = screener.refresh()
        assert result['updated'] == expected
        assert result['calls'] == len(calls) == expected * 4


def test_legacy_denial_allows_cached_recovery(client, monkeypatch):
    monkeypatch.setitem(config.LIMITS, 'fmp', 250)
    monkeypatch.setattr(screener, 'SYMBOLS', ['AAPL'])
    with db.engine.begin() as c:
        c.execute(db.screener.insert().values(symbol='AAPL', attempted_at=time.time()-2*86400,
                  error="Cette donnée n'est pas incluse dans l'offre gratuite pour ce titre."))
    assert screener.refresh()['attempted'] == 0
    service.stock('AAPL')
    result = screener.refresh()
    assert result['updated'] == 1 and not result['calls']
    assert screener.listing('', 'all', 'all', 0)['paused'] == 0


def test_cache_saves_calls_without_starving_favorites_or_rotation(client, monkeypatch):
    monkeypatch.setitem(config.LIMITS, 'fmp', 250)
    monkeypatch.setattr(screener, 'SYMBOLS', ['AAA','BBB','CCC','DDD','EEE','FFF','GGG'])
    for s in ['DDD', 'EEE']:
        db.add_favorite(s)
    service.stock('GGG')
    service.get_profile('FFF')
    result = screener.refresh()
    assert result['calls'] == 16 and result['updated'] == 5
    assert {r['symbol'] for r in db.records(db.screener)} == {'DDD','EEE','GGG','AAA','BBB'}


def test_cache_race_during_pause_preserves_refusal(client, monkeypatch):
    monkeypatch.setitem(config.LIMITS, 'fmp', 250)
    monkeypatch.setattr(screener, 'SYMBOLS', ['AAPL'])
    monkeypatch.setattr(screener, 'estimate_calls', lambda _: {'AAPL': 0})
    with db.engine.begin() as c:
        c.execute(db.screener.insert().values(symbol='AAPL', attempted_at=time.time()-2*86400,
                                              error=screener.PAID_ERROR))
    previous = db.records(db.screener)
    assert screener.refresh()['calls'] == 0
    assert not calls and db.records(db.screener) == previous
