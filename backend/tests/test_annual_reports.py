import pytest
from test_api import H, calls, client, fake_http
from app import annual_reports, catalog, config, results


@pytest.mark.parametrize('ticker, amount, profit, diluted, currency', [
    ('TTE.PA', 182344000000, 13127000000, 5.78, 'USD'),
    ('RUI.PA', 6534000000, 309000000, 2.98, 'EUR'),
    ('ORA.PA', 40396000000, 538000000, 0.14, 'EUR'),
    ('SAP.DE', 36800000000, 7161000000, 6.10, 'EUR'),
    ('MC.PA', 80807000000, 10878000000, 21.85, 'EUR'),
    ('AI.PA', 26940200000, 3517900000, 6.08, 'EUR'),
])
def test_local_accounts_without_market_call(client, ticker, amount, profit, diluted, currency):
    path = f'/api/results/{ticker}?period=annual'
    assert client.get(path).status_code == 401
    assert catalog.ITEMS[ticker]['annual_archive']
    data = client.get(path, headers=H).json()
    assert data['archive']['url'].startswith('https://') and data['source']
    latest, previous, *_ = data['rows']
    assert latest['date'] == '2025-12-31' and previous['date'] == '2024-12-31'
    assert latest['currency'] == previous['currency'] == currency
    assert (latest['revenue'], latest['netIncome'], latest['eps']) == (amount, profit, diluted)
    assert latest['netIncomeGrowth'] == pytest.approx((profit/previous['netIncome'] - 1) * 100)
    assert not data['earnings'] and not data['summary'] and not calls
    assert client.get(f'/api/results/{ticker}?period=quarter', headers=H).status_code == 403
    assert not calls


def test_separate_price_and_publication_currencies(client):
    stock = client.get('/api/stock/TTE.PA', headers=H).json()
    assert stock['currency'] == 'EUR' and stock['instrument']['annual_archive']
    assert len(calls) == 1
    assert results.report('TTE.PA', 'annual')['rows'][0]['currency'] == 'USD'
    assert len(calls) == 1
    assert client.get('/api/results/WPEA.PA?period=annual', headers=H).status_code == 404
    assert client.get('/api/results/SU.PA?period=annual', headers=H).status_code == 403


def test_archive_does_not_replace_configured_worldwide_provider(client, monkeypatch):
    monkeypatch.setattr(config, 'FMP_COVERS_WORLD', True)
    assert not annual_reports.available('RUI.PA')
    monkeypatch.setattr(results, 'statements', lambda *_: annual_reports.FILINGS['RUI.PA'].rows())
    monkeypatch.setattr(results, 'consensus', lambda *_: [])
    assert results.report('RUI.PA', 'annual')['source'] == 'Financial Modeling Prep'
