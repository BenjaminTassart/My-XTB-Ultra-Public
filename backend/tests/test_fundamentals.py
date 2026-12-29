"""Contrôles des montants, du périmètre et des comparaisons entre émetteurs."""
from dataclasses import replace
from datetime import date
from decimal import Decimal
import io
import json
from pathlib import Path
import runpy
import zipfile

import pytest

from test_api import H, calls, client, fake_http
from app import annual_reports as reports, annual_updates, catalog, fundamentals as f

scripts = runpy.run_path(str(Path(__file__).resolve().parents[2] / 'scripts/refresh_annual.py'))
sec = scripts['sec']
amf = scripts['amf']


def test_archived_fundamentals_are_local_and_match_the_filing(client):
    url = '/api/results/AAPL?period=annual&archive=true'
    assert client.get(url).status_code == 401
    data = client.get(url, headers=H).json()
    analysis = data['fundamentals']
    assert [r['date'] for r in analysis['periods']] == [r['date'] for r in data['rows']]
    current = analysis['periods'][0]
    assert current['amounts']['averageEquity'] == 65341500000
    assert current['ratios']['roe'] == pytest.approx(112010 / 65341.5)
    assert current['amounts']['freeCash'] == (111482 - 12715) * 1_000_000
    assert current['ratios']['freeCashRate'] == pytest.approx(98767 / 416161)
    assert current['ratios']['liabilitiesRate'] == pytest.approx(285508 / 359241)
    assert current['amounts']['current_maturities'] == 12350000000
    assert 'netBorrowings' not in current['amounts']
    assert analysis['sector'] == 'Technologie' and analysis['counts']['roe'] >= 30
    assert all(p['date'].startswith('2025-') and p['symbol'] != 'AAPL' for p in analysis['peers'])
    assert not calls


def test_french_manual_and_automatic_sources_are_consistent():
    filings = reports.FILINGS
    tte = f.compare('TTE.PA', filings)
    rubis = next(p for p in tte['peers'] if p['symbol'] == 'RUI.PA')
    assert rubis['ratios']['operatingRate'] == pytest.approx(734795 / 6534000)
    assert tte['periods'][0]['amounts']['netBorrowings'] == 34831000000
    assert tte['periods'][0]['ratios']['roe'] == pytest.approx(13127 * 2 / (114883 + 117858))
    assert f.periods('RUI.PA', filings['RUI.PA'])[0]['amounts']['netBorrowings'] == 1165677000
    assert f.periods('CAP.PA', filings['CAP.PA'])[0]['amounts']['liabilities'] == 17388000000
    assert f.periods('ADS.DE', filings['ADS.DE'])[0]['amounts']['freeCash'] == 388000000
    assert 'freeCash' not in f.periods('BAS.DE', filings['BAS.DE'])[0]['amounts']
    assert 'roe' not in f.periods('BA', filings['BA'])[0]['ratios']
    assert 'roe' not in f.periods('CAT', filings['CAT'])[0]['ratios']


def test_amounts_are_not_implicitly_zero_and_losses_remain_signed():
    row = dict(date='2025-06-30', revenue=100, netIncome=-10)
    data = dict(operating=0, capex=3, current_debt=0, long_debt=0, cash=10, parent_equity=50, total_equity=90)
    result = f._period(row, data, {'parent_equity': 30}, 'part du groupe', False)
    assert result['ratios']['roe'] == -.25 and result['ratios']['operatingRate'] == 0
    assert result['amounts']['freeCash'] == -3 and result['amounts']['netBorrowings'] == -10
    for opening in (-20, 0, None):
        prior = {} if opening is None else {'parent_equity': opening}
        assert 'roe' not in f._period(row, data, prior, 'part du groupe', False)['ratios']
    assert f._period(row, {'capex': 1}, {}, 'part du groupe', False)['ratios'] == {'netMargin': -.1}
    assert 'liabilities' not in f._period(row, dict(data, assets=100), {}, 'part du groupe', False)['amounts']


def test_sector_excludes_duplicate_classes_target_and_different_years(monkeypatch):
    example = reports.FILINGS['GOOG']
    subset = {}
    for symbol, margin in [('GOOG', 95), ('GOOGL', 95), ('AAPL', 1), ('MSFT', 7), ('IBM', 2)]:
        monkeypatch.setitem(catalog.ITEMS[symbol], 'catalog_sector', 'Technology')
        subset[symbol] = replace(example, years=(('2025-12-31', 100, margin, None),), facts=({},))
    subset['ORCL'] = replace(example, years=(('2023-12-31', 100, 25, None),), facts=({},))
    subset['BP.L'] = reports.FILINGS['BP.L']
    d = f.compare('GOOG', subset)
    assert d['medians'] == {'netMargin': .02} and d['counts']['netMargin'] == 3
    assert {p['symbol'] for p in d['peers']} == {'AAPL', 'MSFT', 'IBM'}
    d = f.compare('IBM', subset)
    assert d['counts']['netMargin'] == 3 and d['medians']['netMargin'] == .07
    subset['IBM'] = replace(subset['IBM'], income_basis='part des actionnaires ordinaires')
    d = f.compare('GOOG', subset)
    assert d['counts']['netMargin'] == 2 and 'netMargin' not in d['medians']


@pytest.mark.parametrize('bad', [
    {'assets': True}, {'parent_equity': '2.7'}, {'operating': 'NaN'}, {'financing': '1e8'},
    {'long_debt': -5}, {'capex': -9}, {'cash': 11, 'assets': 10},
    {'liabilities': 9, 'current_debt': 6, 'long_debt': 4},
])
def test_bad_delivery_is_atomic(client, monkeypatch, bad):
    monkeypatch.setattr(annual_updates, 'today', lambda: date(2027, 5, 1))
    rows = new_french_report()
    rows[0].update(bad)
    with pytest.raises(ValueError):
        annual_updates.publish(dict(through='2026q4', checked=['sec', 'amf'], reports={'CAP.PA': rows}))
    assert annual_updates.cursor()['through'] == '2026q3' and not annual_updates.cursor()['filed']


def new_french_report():
    base = reports.SOURCES['CAP.PA']
    meta = dict(symbol='CAP.PA', isin=base.isin, lei=base.entity, filed='2027-03-20',
                path='183/8888/01/FC183999999_20270320.zip')
    facts = []
    for year, amount in ((2026, 50), (2025, 30)):
        start, end = f'{year}-01-01', f'{year}-12-31'
        for tag, value in [(base.income_tag, 10), (base.revenue_tag, 100),
                           ('CashFlowsFromUsedInOperatingActivities', -1)]:
            facts.append((tag, start, end, 'EUR', Decimal(value)))
        facts.extend([('EquityAttributableToOwnersOfParent', '', end, 'EUR', Decimal(amount)),
                      ('EquityAttributableToOwnersOfParent', '', end, 'USD', Decimal(150)),
                      ('Assets', start, end, 'EUR', Decimal(500)),
                      ('CashFlowsFromUsedInOperatingActivities', '', end, 'EUR', Decimal(5))])
    return amf.statements(facts, meta)


def test_refresh_validates_and_replaces_financials_together(client, monkeypatch):
    monkeypatch.setattr(annual_updates, 'today', lambda: date(2027, 5, 1))
    rows = new_french_report()
    msg = dict(through='2026q4', checked=['sec', 'amf'], reports={'CAP.PA': rows})
    assert annual_updates.publish(msg)['updated'] == 1
    assert annual_updates.publish(msg)['updated'] == 0
    data = client.get('/api/results/CAP.PA?period=annual&archive=true', headers=H).json()
    current = data['fundamentals']['periods'][0]
    assert current['date'] == '2026-12-31' and current['ratios']['roe'] == .25
    assert current['amounts'] == {'operating': -1, 'parent_equity': 50, 'averageEquity': 40}
    assert not calls


def test_sec_uses_the_right_statement_currency_duration_and_scope():
    stock = dict(symbol='TEST', isin='US0000000000')
    ref = '0000000123-26-000001'
    stream = io.BytesIO()
    tags = [('IS', 'Revenues'), ('IS', 'NetIncomeLoss'), ('BS', 'StockholdersEquity'),
            ('CF', 'NetCashProvidedByUsedInOperatingActivities'), ('BS', 'Assets'),
            ('CF', 'PaymentsToAcquirePropertyPlantAndEquipment'), ('IS', 'Liabilities')]
    pre, num = [], []

    def add(i, end, value, qtrs, unit='USD', segment=''):
        num.append([ref, tags[i][1], 'us-gaap/2025', end, qtrs, unit, segment, '', value])

    for i, (statement, tag) in enumerate(tags):
        pre.append([ref, 1, i, statement, 0, tag, 'us-gaap/2025', tag])
        for end in ('20251231', '20241231'):
            add(i, end, [50, 5, 20, -8, 100, 4, 90][i], 4 if statement != 'BS' else 0)
    add(2, '20251231', 30, 0, 'EUR')
    add(2, '20251231', 19, 0, segment='Europe')
    add(2, '20251231', 18, 4)
    add(3, '20251231', 2, 1)
    add(4, '20251231', 120, 0)
    add(6, '20251231', 90, 0)
    with zipfile.ZipFile(stream, 'w') as archive:
        def table(name, header, rows):
            archive.writestr(name + '.txt', header.replace(' ', '\t') + '\n' +
                             ''.join('\t'.join(map(str, row)) + '\n' for row in rows))
        table('sub', 'adsh cik name period fp form filed', [[ref, 123, 'Exemple', '20251231', 'FY', '10-K', '20260212']])
        table('pre', 'adsh report line stmt inpth tag version plabel', pre)
        table('num', 'adsh tag version ddate qtrs uom segments coreg value', num)
    sub, = sec.submissions(stream, {'123'})
    rows = sec.statements(sub, stock)
    filing = reports.decode('TEST', rows)
    facts = filing.facts[0]
    assert facts == {'parent_equity': 20, 'operating': -8, 'capex': 4}
    assert filing.facts[1]['assets'] == 100
    assert f.periods('TEST', filing)[0]['amounts']['freeCash'] == -12


def test_catalogue_coverage_with_finite_values():
    latest = [f.periods(s, filing)[0] for s, filing in reports.FILINGS.items()]
    assert all('assets' in item['amounts'] for item in latest)
    assert sum('roe' in item['ratios'] for item in latest) >= 550
    assert sum('operating' in item['amounts'] for item in latest) >= 650
    assert sum('freeCash' in item['amounts'] for item in latest) >= 400
    assert sum('netBorrowings' in item['amounts'] for item in latest) >= 95
    json.dumps(latest, allow_nan=False)
