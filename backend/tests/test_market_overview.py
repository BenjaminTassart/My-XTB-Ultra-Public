import json
import time
from datetime import datetime

import pytest

from test_api import H, calls, client, fake_http, Resp
from app import catalog, config, db, providers, quota, screener, service, us_session, validation

FULL = '/api/screener?compact=true&full=true'
QUOTES = '/api/screener/quotes'


def batch(client, *symbols):
    response = client.post(QUOTES, headers=H, json={'symbols': list(symbols)})
    assert response.status_code == 200
    return response.json()


def quote(symbol, **kwargs):
    source = 'alphavantage' if providers.suffix(symbol) else 'fmp'
    data = dict(symbol=symbol, source=source, market_time=validation.today().isoformat(),
                price=45.4, changePercent=-0.5)
    return json.dumps({**data, **kwargs})


def test_all_us_listed_companies_but_no_funds(client, monkeypatch):
    expected = {s for s, i in catalog._load_items([]).items()
                if i['kind'] == 'Action' and i['place'] == 'États-Unis'}
    assert len(expected) == 600 and expected <= set(screener.SYMBOLS)
    assert all(not catalog.is_etf(s) and not providers.suffix(s) for s in screener.SYMBOLS)
    db.add_favorite('ASML')
    db.add_favorite('WPEA.PA')
    monkeypatch.setitem(config.LIMITS, 'fmp', 250)
    result = screener.refresh()
    assert result['updated'] == 5 and len(calls) == 20
    full = client.get(FULL, headers=H).json()
    assert full['universe_size'] == len(screener.SYMBOLS)
    assert 'ASML' in {row['symbol'] for row in full['items']}
    assert 'WPEA.PA' not in full['details']
    assert full['details']['ASML']['presets'] == ['margin']
    assert len(calls) == 20


def test_overview_all_thousand_quotes_and_all_five_markets(client):
    now = time.time()
    with db.engine.begin() as conn:
        conn.execute(db.cache.insert(), [dict(key='quote:' + s, payload=quote(s), fetched_at=now)
                                         for s in catalog.ITEMS])
        conn.execute(db.screener.insert(), [dict(symbol=s, attempted_at=now, updated_at=now,
                     payload=json.dumps(dict(symbol=s, marketCap=i + 1, currency='USD',
                        indicators=[{'key': 'per', 'value': 11}, {'key': 'pb', 'value': 2}])))
                     for i, s in enumerate(screener.SYMBOLS)])
    assert client.get(FULL).status_code == 401
    assert client.get(FULL + '&offset=50', headers=H).status_code == 400
    result = client.get(FULL, headers=H).json()
    assert result['next_offset'] is None and len(result['items']) == len(screener.SYMBOLS)
    assert all('indicators' not in row for row in result['items'])
    details = result['details']
    assert set(details) == set(catalog.ITEMS)
    assert all('quote' in detail for detail in details.values())
    assert details['MSFT']['presets'] == ['value']
    assert details['MSFT']['quote']['currency'] == 'USD'
    assert details['WPEA.PA']['quote']['currency'] == details['VWCE.DE']['quote']['currency'] == 'EUR'
    assert details['ENB.TO']['quote']['currency'] == 'CAD'
    assert details['BP.L']['quote']['price'] is None and details['BP.L']['quote']['changePercent'] == -.5
    assert all('ratios' not in details[s] for s in catalog.ITEMS if catalog.is_etf(s))
    assert not calls


def test_annual_margins_are_identified_and_never_fresh(client):
    details = client.get(FULL, headers=H).json()['details']
    assert set(details) == {s for s, item in catalog.ITEMS.items() if item['has_archive']}
    assert all(not d['ratios_fresh'] and d['income_basis'] for d in details.values())
    assert details['AAPL']['ratios'] == {'netMargin': pytest.approx(112010 / 416161),
                                         'roe': pytest.approx(112010 * 2 / (73733 + 56950))}
    assert details['CAT']['income_basis'] == 'part des actionnaires ordinaires'
    assert details['MA']['income_basis'] == 'consolidé, intérêts minoritaires inclus'
    assert details['MC.PA']['fiscal_end'] == '2025-12-31'
    assert details['MC.PA']['ratios']['netMargin'] == pytest.approx(10878 / 80807)
    assert details['MC.PA']['ratios']['roe'] == pytest.approx(.1612, abs=.0001)
    assert details['MC.PA']['presets'] == ['margin'] and not details['MC.PA']['ratios_fresh']
    assert not details['ORA.PA']['presets'] and not calls


def test_cached_stock_outside_ranking_no_extra_calls_or_mixed_ratios(client):
    service.stock('ASML')
    assert len(calls) == 4
    first = client.get(FULL, headers=H).json()
    assert first['loaded'] == 0 and not first['items']
    data = first['details']['ASML']
    assert data['ratios_fresh'] and data['ratios']['per'] == 30.1
    assert 'fiscal_end' not in data and 'income_basis' not in data
    assert data['quote']['changePercent'] == .6 and data['presets'] == ['margin']
    stamp = time.time() - 3 * 86400
    with db.engine.begin() as c:
        c.execute(db.screener.insert().values(symbol='ASML', attempted_at=stamp, updated_at=stamp,
                  payload=json.dumps(dict(symbol='ASML', marketCap=123,
                    indicators=[dict(key='pb', value=1), dict(key='netMargin', value=.2)]))))
    db.cache_set('metrics:ASML', '[{"key":"per","value":12}]')
    updated = client.get(FULL, headers=H).json()['details']['ASML']
    assert updated['ratios'] == {'per': 12} and updated['presets'] == []
    assert len(calls) == 4


def test_market_view_rejects_bad_cache_and_mismatches(client):
    for symbol, payload in [('AAPL', '{'), ('MSFT', quote('ASML')), ('QQQ', quote('QQQ', price=True)),
                            ('SIE.DE', quote('SIE.DE', currency='USD')), ('SAN.PA', quote('SAN.PA', source='twelvedata')),
                            ('ASML', quote('ASML', market_time='9999-12-31')), ('SPY', quote('SPY', market_time=None)),
                            ('ABC.NOTLISTED', quote('ABC.NOTLISTED'))]:
        db.cache_set('quote:' + symbol, payload)
    db.cache_set('metrics:QQQ', '[{"key":"netMargin","value":0.5}]')
    db.cache_set('metrics:AAPL', '[{"key":"netMargin","value":NaN}]')
    db.cache_set('quote:ENB.TO', quote('ENB.TO', market_time='2001-01-01', changePercent=float('inf')))
    db.cache_set('quote:WPEA.PA', quote('WPEA.PA', changePercent=0, description='omit-me'))
    db.cache_set('profile:WPEA.PA', '{"secret":"omit-me"}')
    response = client.get(FULL, headers=H)
    assert 'omit-me' not in response.text
    data = response.json()['details']
    assert set(s for s, row in data.items() if not row.get('fiscal_end')) == {'WPEA.PA', 'ENB.TO'}
    assert data['ENB.TO']['quote']['freshness'] == 'old'
    assert data['ENB.TO']['quote']['changePercent'] is None
    assert data['WPEA.PA']['quote']['changePercent'] == 0 and not calls


def test_quotes_explicit_authenticated_bounded_and_cached(client, monkeypatch):
    monkeypatch.setitem(config.LIMITS, 'fmp', 250)
    symbols = ['ASML', 'QQQ', 'WPEA.PA', 'ENB.TO', 'SIE.DE']
    assert client.post(QUOTES, json={'symbols': symbols}).status_code == 401
    for invalid in [[], symbols + ['AAPL'], ['ASML', 'ASML'], ['MSFT', 'UNKNOWN']]:
        assert client.post(QUOTES, headers=H, json={'symbols': invalid}).status_code in (400, 422)
    assert not calls
    assert batch(client, *symbols) == dict(statuses={s: 'ok' for s in symbols}, calls=5)
    assert batch(client, *symbols)['calls'] == 0
    assert len(calls) == 5 and not db.records(db.screener)
    assert db.usage_get('screener') == 2 and db.usage_get('screener_av') == 3
    assert not db.cache_get('task:screener')
    assert set(symbols) <= client.get(FULL, headers=H).json()['details'].keys()
    assert not db.cache_get('metrics:ASML') and not db.cache_get('profile:QQQ')


@pytest.mark.parametrize('limited', ['provider', 'daily', 'blocked'])
def test_reservations_cannot_be_spent_by_batch(client, monkeypatch, limited):
    monkeypatch.setitem(config.LIMITS, 'fmp', 250)
    monkeypatch.setattr(config, 'TWELVEDATA_API_KEY', 'local')
    if limited == 'provider':
        db.usage_set('alphavantage', 5)
        db.usage_set('fmp', 200)
    if limited == 'daily':
        db.usage_set('screener', 40)
        db.usage_set('screener_av', 5)
    if limited == 'blocked':
        quota.exhaust('alphavantage')
        quota.exhaust('fmp')
    before = db.records(db.usage)
    assert batch(client, 'AAPL', 'WPEA.PA') == dict(statuses={'AAPL': 'quota', 'WPEA.PA': 'quota'}, calls=0)
    assert db.records(db.usage) == before and not calls


def test_partial_results_when_av_runs_out(client, monkeypatch):
    monkeypatch.setitem(config.LIMITS, 'fmp', 250)
    db.usage_set('screener_av', 4)
    result = batch(client, 'WPEA.PA', 'SIE.DE', 'ASML')
    assert result == dict(statuses={'WPEA.PA': 'ok', 'SIE.DE': 'quota', 'ASML': 'ok'}, calls=2)
    assert db.usage_get('screener_av') == 5 and db.usage_get('alphavantage') == 1
    assert db.usage_get('screener') == db.usage_get('fmp') == 1


def test_closed_or_paid_titles_stay_paused(client, monkeypatch):
    monkeypatch.setitem(config.LIMITS, 'fmp', 250)
    with db.engine.begin() as conn:
        conn.execute(db.screener.insert().values(symbol='ASML', attempted_at=time.time(), error=screener.PAID_ERROR))
    assert batch(client, 'ASML')['statuses']['ASML'] == 'payant'
    monkeypatch.setattr(us_session, 'now', lambda: datetime.fromisoformat('2026-12-25T16:00+00:00'))
    assert batch(client, 'AAPL', 'WPEA.PA')['market_closed']
    assert not calls


def test_undated_batch_does_not_replace_previous_dated_quote(client, monkeypatch):
    db.cache_set('quote:WPEA.PA', quote('WPEA.PA', market_time='2024-01-02'))
    with db.engine.begin() as conn:
        conn.execute(db.cache.update().values(fetched_at=1))
    monkeypatch.setattr(providers.requests, 'get', lambda *a, **k: Resp(200, {
        'Global Quote': {'01. symbol': 'WPEA.PAR', '05. price': '33.3'}}))
    assert batch(client, 'WPEA.PA')['statuses']['WPEA.PA'] == 'undated'
    assert client.get(FULL, headers=H).json()['details']['WPEA.PA']['quote']['market_time'] == '2024-01-02'


def test_expanded_rotation_keeps_existing_listings_and_discovers_new_ones(client, monkeypatch):
    monkeypatch.setitem(config.LIMITS, 'fmp', 250)
    monkeypatch.setattr(screener, 'SYMBOLS', ['AAPL', 'ABBV', 'ACN', 'ADBE', 'AMD', 'ASML', 'MSFT'])
    for s in ('ASML', 'AMD'):
        db.add_favorite(s)
    stamp = time.time() - 10 * 86400
    with db.engine.begin() as conn:
        conn.execute(db.screener.insert().values(symbol='MSFT', attempted_at=stamp, updated_at=stamp,
                     payload=json.dumps(dict(symbol='MSFT', marketCap=100))))
    assert screener.refresh()['updated'] == 5
    rows = db.records(db.screener)
    assert {r['symbol'] for r in rows} == {'ASML', 'AMD', 'MSFT', 'AAPL', 'ABBV'}
    assert all(r['updated_at'] > stamp for r in rows)


def test_ratio_age_survives_reuse_in_recent_classification(client):
    now = time.time()
    data = [dict(key='netMargin', value=.22)]
    with db.engine.begin() as conn:
        conn.execute(db.screener.insert().values(symbol='ASML', attempted_at=now, updated_at=now,
                     payload=json.dumps(dict(symbol='ASML', marketCap=100, indicators=data))))
        conn.execute(db.cache.insert().values(key='metrics:ASML', payload=json.dumps(data),
                                              fetched_at=now - 86460))
    result = client.get(FULL, headers=H).json()
    assert result['fresh'] == 1
    assert result['details']['ASML']['presets'] == ['margin']
    assert not result['details']['ASML']['ratios_fresh'] and not calls
