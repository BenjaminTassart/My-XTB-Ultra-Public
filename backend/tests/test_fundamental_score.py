"""Notation F1, du classement des ratios à la recherche et aux fiches."""
from dataclasses import replace

import pytest

from test_api import H, calls, client, fake_http
from app import annual_reports, annual_updates, catalog, db, fundamental_score as scoring, fundamentals


def grade(target, peers):
    return scoring.grade(scoring.points(target), [scoring.points(p) for p in peers])


def ratios(value):
    return dict.fromkeys(scoring.CRITERIA, value)


def test_scoring_direction_equal_weights_and_rounding():
    # Deux valeurs inférieures, une égalité et trois valeurs supérieures.
    others = [ratios(x) for x in (-.6, -.2, 0, .1, .2, .3)]
    result = grade(dict(netMargin=-.7, revenueGrowth=0, liabilitiesRate=.1, operatingRate=.5), others)
    assert result['parts']['netMargin']['score'] == 0
    assert result['parts']['revenueGrowth'] == dict(score=42, count=6, lower=False, beaten=2, tied=1)
    assert result['parts']['liabilitiesRate'] == dict(score=42, count=6, lower=True, beaten=2, tied=1)
    assert result['parts']['operatingRate']['score'] == 100
    assert result['coverage'] == 4 and result['total'] == 46
    assert grade(ratios(.1), [ratios(.1)] * 5)['total'] == 50
    # Moyenne des quatre notes affichées, 62,5 s'arrondit à 63.
    target = dict(netMargin=.2, revenueGrowth=.2, liabilitiesRate=.8, operatingRate=.1)
    assert grade(target, [ratios(.1)] * 5)['total'] == 63
    assert grade({**ratios(0), 'liabilitiesRate': 1}, [ratios(.1)] * 5)['total'] == 0


def test_ties_at_display_precision_and_inverse_direction():
    result = grade(ratios(.1), [ratios(x) for x in (.09996, .1, .10004, .2, .3)])
    assert result['parts']['netMargin'] == dict(score=30, count=5, lower=False, beaten=0, tied=3)
    assert result['parts']['liabilitiesRate'] == dict(score=70, count=5, lower=True, beaten=2, tied=3)
    assert scoring.points(dict(netMargin=-.00125, operatingRate=.00125)) == dict(netMargin=-13, operatingRate=13)


@pytest.mark.parametrize('bad', [None, False, '0', float('nan'), float('inf')])
def test_one_missing_ratio_or_fewer_than_five_peers_never_produces_a_total(bad):
    partial = {**ratios(.1), 'operatingRate': bad}
    others = [ratios(.1)] * 5
    missing = grade(partial, others)
    sparse = grade(ratios(0), others[:4] + [partial])
    for result in (missing, sparse):
        assert result['total'] is None and result['coverage'] == 3
        assert result['parts']['operatingRate']['score'] is None
    assert missing['parts']['operatingRate']['reason'] == 'missing'
    assert sparse['parts']['operatingRate']['reason'] == 'sample'
    assert sparse['parts']['operatingRate']['count'] == 4
    assert grade(ratios(0), [])['coverage'] == 0


def test_year_scope_income_basis_and_one_vote_per_issuer(monkeypatch):
    example = annual_reports.FILINGS['GOOG']
    peers = {}
    for symbol in ('GOOG', 'GOOGL', 'AAPL', 'MSFT', 'IBM', 'ORCL', 'ADBE', 'CSCO'):
        monkeypatch.setitem(catalog.ITEMS[symbol], 'catalog_sector', 'Technology')
        peers[symbol] = replace(example, years=(('2025-12-31', 80, 8, None), ('2024-12-31', 100, 5, None)),
                                facts=({'operating': 0, 'assets': 100, 'liabilities': 20}, {}))
    peers['CSCO'] = replace(example, years=(('2023-12-31', 100, 25, None),), facts=({},))
    peers['ORCL'] = replace(peers['ORCL'], income_basis='autre')
    peers['TTE.PA'] = annual_reports.FILINGS['TTE.PA']
    analysis = fundamentals.compare('GOOG', peers)
    assert analysis['periods'][0]['ratios']['revenueGrowth'] == -.2
    assert 'revenueGrowth' not in analysis['periods'][1]['ratios']
    assert analysis['rating']['coverage'] == 3 and analysis['rating']['total'] is None
    assert analysis['rating']['parts']['netMargin']['count'] == 4
    assert analysis['rating']['parts']['revenueGrowth']['count'] == 5
    assert analysis['rating']['parts']['operatingRate']['score'] == 50
    summaries = {s: summary for s, _, summary in fundamentals.summaries(peers)}
    assert summaries['GOOG'] == summaries['GOOGL'] == dict(total=None, year='2025', coverage=3)
    assert summaries['ORCL']['coverage'] == 3
    assert fundamentals.compare('IBM', peers)['rating']['parts']['liabilitiesRate']['count'] == 5
    peers['ORCL'] = replace(peers['ORCL'], income_basis=example.income_basis)
    assert fundamentals.compare('GOOG', peers)['rating']['total'] == 50


def test_same_rating_in_search_and_archive_independent_of_cached_prices_and_ratios(client, monkeypatch):
    listing = '/api/screener?compact=true&full=true'
    url = '/api/results/AAPL?period=annual&archive=true'
    db.cache_set('metrics:AAPL', '[{"key":"netMargin","value":-0.8}]')
    details = client.get(listing, headers=H).json()['details']
    assert 'WPEA.PA' not in details
    assert details['AAPL']['ratios'] == {'netMargin': -.8}
    assert 'fiscal_end' not in details['AAPL']
    analysis = client.get(url, headers=H).json()['fundamentals']
    rating = analysis['rating']
    assert rating['coverage'] == 4 and 0 <= rating['total'] <= 100
    assert details['AAPL']['annual_rating'] == dict(year='2025', coverage=4, total=rating['total'])
    for key, part in rating['parts'].items():
        assert part['count'] == analysis['counts'][key]
    assert analysis['periods'][0]['ratios']['netMargin'] > 0
    # Une mise à jour sans tableau de flux ne doit pas conserver la note précédente.
    original = annual_reports.FILINGS['AAPL']
    latest, *rest = original.facts
    refreshed = replace(original, facts=({k: v for k, v in latest.items() if k != 'operating'}, *rest))
    monkeypatch.setattr(annual_updates, 'read', lambda: ({'checked': {}}, {'AAPL': refreshed}))
    updated = client.get(listing, headers=H).json()['details']['AAPL']
    assert updated['annual_rating'] == dict(year='2025', coverage=3, total=None)
    assert client.get(url, headers=H).json()['fundamentals']['rating']['parts']['operatingRate']['reason'] == 'missing'
    assert not calls
