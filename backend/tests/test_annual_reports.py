import pytest
from test_api import H, calls, client, fake_http, financial_data
from app import annual_reports, catalog, config, results, service
from app.errors import ProviderError


@pytest.mark.parametrize('ticker, amount, profit, diluted, currency', [
    ('TTE.PA', 182344000000, 13127000000, 5.78, 'USD'),
    ('RUI.PA', 6534000000, 309000000, 2.98, 'EUR'),
    ('ORA.PA', 40396000000, 538000000, 0.14, 'EUR'),
    ('SAP.DE', 36800000000, 7161000000, 6.10, 'EUR'),
    ('MC.PA', 80807000000, 10878000000, 21.85, 'EUR'),
    ('OR.PA', 44052000000, 6127200000, 11.44, 'EUR'),
    ('BN.PA', 27283000000, 1825000000, 2.82, 'EUR'),
    ('SU.PA', 40152000000, 4163000000, 7.33, 'EUR'),
    ('ADS.DE', 24811000000, 1340000000, 7.51, 'EUR'),
    ('BAS.DE', 59657000000, 1619000000, 1.81, 'EUR'),
    ('SAN.PA', 43626000000, 7813000000, 6.37, 'EUR'),
    ('GSK.L', 32667000000, 5716000000, 1.388, 'GBP'),
    ('STLAP.PA', 153508000000, -22368000000, -7.75, 'EUR'),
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
    assert client.get('/api/results/ABCA.PA?period=annual', headers=H).status_code == 403


def test_archive_does_not_replace_configured_worldwide_provider(client, monkeypatch):
    monkeypatch.setattr(config, 'FMP_COVERS_WORLD', True)
    assert not annual_reports.available('RUI.PA')
    monkeypatch.setattr(results, 'statements', lambda *_: annual_reports.FILINGS['RUI.PA'].rows())
    monkeypatch.setattr(results, 'consensus', lambda *_: [])
    assert results.report('RUI.PA', 'annual')['source'] == 'Financial Modeling Prep'


def test_archive_integrity_and_issuer_identity():
    from datetime import date
    from math import isfinite

    filings = annual_reports.FILINGS
    assert len(filings) >= 675
    assert len([s for s in filings if '.' in s]) >= 125
    for symbol, filing in filings.items():
        item = catalog.ITEMS[symbol]
        assert item['kind'] == 'Action' and item['has_archive']
        rows = filing.rows()
        assert 2 <= len(rows) <= 3
        assert all(r['currency'] == filing.currency and r['revenue'] > 0
                   and isfinite(r['netIncome']) and (r['eps'] is None or isfinite(r['eps'])) for r in rows)
        ends = [date.fromisoformat(r['date']) for r in rows]
        assert all(345 <= (a-b).days <= 385 for a, b in zip(ends, ends[1:]))
        if filing.filed:
            assert ends[0] <= date.fromisoformat(filing.filed)
            assert item['isin'] == filing.isin
            if filing.provider == 'amf':
                assert filing.url.startswith(annual_reports.AMF_ROOT) and symbol.endswith('.PA')
            else:
                assert filing.url.startswith('https://www.sec.gov/Archives/edgar/data/')
    assert '/1121404/' in filings['SAN.PA'].url and 'SANOFI' in filings['SAN.PA'].source
    assert 'T.TO' not in filings and 'AT&T' in filings['T'].source
    assert filings['GOOGL'].isin != filings['GOOG'].isin and filings['GOOGL'].url == filings['GOOG'].url
    assert filings['NI'].rows()[0]['revenue'] == 6642200000
    assert filings['CVX'].rows()[0]['revenue'] == 184432000000
    assert not {'CPT', 'NTRS', 'JOBY', 'WFC'}.intersection(filings)


def test_archive_opt_in_and_month_precision(client):
    assert not catalog.ITEMS['AAPL']['annual_archive']
    path = '/api/results/AAPL?period=annual&archive=true'
    assert client.get(path).status_code == 401
    data = client.get(path, headers=H).json()
    assert data['archive']['month_precision'] and data['archive']['filed'] == '2025-10-31'
    assert not data['archive']['fallback'] and data['period'] == 'annual'
    assert data['rows'][0]['revenue'] == 416161000000
    assert data['rows'][0]['eps'] == 7.46
    assert data['rows'][0]['revenueGrowth'] == pytest.approx(100 * (416161 / 391035 - 1))
    assert results.archived_report('BP.L')['rows'][0]['eps'] is None
    for url in ('AAPL?period=quarter', 'WPEA.PA?period=annual', 'UNKNOWN?period=annual'):
        assert client.get('/api/results/' + url + '&archive=true', headers=H).status_code == 404
    assert not calls


def test_archive_summary_uses_same_filing_and_distinct_cache(client, financial_data):
    path = '/api/results/AAPL/summary?period=annual&archive=true'
    assert not client.post(path, headers=H).json()['cached']
    assert client.post(path, headers=H).json()['cached']
    prompt = financial_data[0]['json']['contents'][0]['parts'][0]['text']
    assert '416161000000' in prompt and '2025-09' in prompt and '2025-09-30' not in prompt
    archive = results.archived_report('AAPL')
    assert results.saved_summary(archive)
    del archive['archive']
    assert results.saved_summary(archive) is None
    assert not calls and len(financial_data) == 1


@pytest.mark.parametrize('kind', ['payant', 'quota', 'reseau', 'inconnu'])
def test_annual_fallback_does_not_replace_quarters(client, monkeypatch, kind):
    def denied(*args, **kwargs):
        raise ProviderError(kind, 'fmp', 'Indisponible')

    monkeypatch.setattr(results, 'statements', denied)
    monkeypatch.setattr(results, 'av_statements', denied)
    monkeypatch.setattr(service, 'stock', denied)
    assert client.get('/api/stock/CAT', headers=H).json()['detail']['has_archive']
    assert 'has_archive' not in client.get('/api/stock/WPEA.PA', headers=H).json()['detail']
    archived = client.get('/api/results/CAT?period=annual', headers=H).json()
    assert archived['archive']['fallback'] and archived['rows'][0]['netIncome'] == 8884000000
    assert client.get('/api/results/CAT?period=quarter', headers=H).status_code == ProviderError.HTTP[kind]
    assert not calls


@pytest.mark.parametrize('ticker, end, amount, profit, diluted', [
    ('CAP.PA', '2025-12-31', 22465000000, 1601000000, 9.13),
    ('RMS.PA', '2025-12-31', 16002000000, 4524000000, 43.07),
    ('UBI.PA', '2026-03-31', 1395700000, -1475200000, -11.16),
    ('OVH.PA', '2026-08-31', 1145100000, 9400000, .06),
    ('NRG.PA', '2025-12-31', 338627000, 83797000, None),
])
def test_amf_fiscal_date_and_currency(client, ticker, end, amount, profit, diluted):
    data = client.get(f'/api/results/{ticker}?period=annual', headers=H).json()
    archive, latest = data['archive'], data['rows'][0]
    assert archive['provider'] == 'amf' and archive['automatic'] and not archive['month_precision']
    assert archive['url'].startswith(annual_reports.AMF_ROOT) and archive['filed'] >= end
    assert latest['date'] == end and latest['currency'] == 'EUR'
    assert (latest['revenue'], latest['netIncome'], latest['eps']) == (amount, profit, diluted)
    assert not calls
