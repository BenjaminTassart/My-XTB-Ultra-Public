import json

import pytest

from app import catalog, providers, results, universe
from test_api import H, calls, client, fake_http, financial_data


def test_catalog_is_local_and_protected(client):
    assert client.get('/api/catalog').status_code == 401
    data = client.get('/api/catalog', headers=H).json()['items']
    rows = {r['symbol']: r for r in data}
    assert len(rows) == len(data) and set(universe.SYMBOLS) <= rows.keys()
    assert rows['WPEA.PA']['isin'] == 'IE0002XZSHO1'
    assert rows['RUI.PA']['name'] == 'Rubis'
    assert rows['SIE.DE']['place'] == 'XETRA'
    assert not calls


def test_paris_etf_metadata_and_cost(client):
    data = client.get('/api/stock/WPEA.PA', headers=H).json()
    assert data['instrument']['kind'] == 'ETF'
    assert data['name'] == catalog.ITEMS['WPEA.PA']['name']
    assert not data['indicators'] and data['currency'] == 'EUR'
    assert len(calls) == 1


def test_us_etf_skips_ratios(client):
    data = client.get('/api/stock/VOO', headers=H).json()
    assert data['indicators'] == [] and len(calls) == 2


def test_metrics_from_same_two_requests(client, monkeypatch):
    values = {'returnOnInvestedCapitalTTM': .22, 'operatingProfitMarginTTM': .15,
              'dividendPayoutRatioTTM': .3, 'freeCashFlowYieldTTM': -.08,
              'evToEBITDATTM': 16, 'currentRatioTTM': 1.7}
    original = providers._fmp

    def request(path, **params):
        rows = original(path, **params)
        return [{**rows[0], **values}] if path == '/ratios-ttm' else rows

    monkeypatch.setattr(providers, '_fmp', request)
    data = client.get('/api/stock/AAPL', headers=H).json()
    metrics = {m['key']: m['value'] for m in data['indicators']}
    assert [metrics[k] for k in ('roic', 'operatingMargin', 'payout', 'fcfYield', 'evEbitda', 'liquidity')] == list(values.values())
    assert len(calls) == 4


def quarterly(monkeypatch, changes=None):
    row = dict(date='2025-03-31', period='Q1', currency='USD', revenue=120, netIncome=-5, eps=0)
    previous = dict(row, date='2025-01-01', period='Q4', revenue=80)
    last_year = dict(row, date='2024-03-31', revenue=100, netIncome=-10)
    last_year.update(changes or {})
    monkeypatch.setattr(results, 'statements', lambda *_: [row, previous, last_year])
    monkeypatch.setattr(results, 'consensus', lambda *_: [])


@pytest.mark.parametrize('changes', [{'period': 'Q2'}, {'currency': 'EUR'}, {'date': '2024-07-01'}])
def test_skip_incomparable_quarters(client, monkeypatch, changes):
    quarterly(monkeypatch, changes)
    row = results.report('AAPL', 'quarter')['rows'][0]
    assert 'yearAgoDate' not in row and 'revenueYoY' not in row


def test_yoy_is_separate_from_previous_quarter(client, financial_data, monkeypatch):
    quarterly(monkeypatch)
    row = results.report('AAPL', 'quarter')['rows'][0]
    assert row['revenueGrowth'] == 50 and row['revenueYoY'] == 20
    assert row['netIncomeYoY'] == 50 and row['epsYoY'] is None
    assert client.post('/api/results/AAPL/summary', headers=H).status_code == 200
    prompt = financial_data[0]['json']['contents'][0]['parts'][0]['text']
    data = json.loads(prompt.split('\n', 1)[1])
    assert data['trimestre_comparable'] == '2024-03-31'
    assert data['variation_sur_un_an_pourcent']['revenue'] == 20
