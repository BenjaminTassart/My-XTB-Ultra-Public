from datetime import date
from io import BytesIO
import json
from pathlib import Path
import runpy
from urllib.error import HTTPError
import zipfile

import pytest

from test_api import H, calls, client, fake_http
from test_tasks import signing_key, identity
from app import annual_reports as reports, annual_updates as updates, config, db, tasks

collector = runpy.run_path(str(Path(__file__).resolve().parents[2] / 'scripts/refresh_annual.py'))
amf = collector['amf']
PATH = tasks.ANNUAL_PATH
DAY = date(2027, 4, 17)
SYMBOL = 'CAP.PA'
BASE = reports.SOURCES[SYMBOL]
FILE = '183/8888/01/FC183999999_20270320.zip'


def rows():
    meta = dict(symbol=SYMBOL, isin=BASE.isin, lei=BASE.entity, filed='2027-03-20', path=FILE,
                revenue_tag=BASE.revenue_tag, income_tag=BASE.income_tag, currency='EUR')
    return [dict(meta, period='2026-12-31', revenue=25000000000, net_income=1000000000, eps=''),
            dict(meta, period='2025-12-31', revenue=22465000000, net_income=1601000000, eps=9.13)]


def batch():
    return dict(through='2026q4', reports={SYMBOL: rows()}, checked=['sec', 'amf'])


def test_dedicated_job_scope(client, identity, monkeypatch):
    monkeypatch.setattr(config, 'CRON_SECRET', 'test-legacy')
    for headers in (H, {}, {'X-Cron-Secret': 'test-legacy'}, identity(PATH),
                    identity(PATH, workflow_ref=tasks.ANNUAL_WORKFLOW, job_workflow_ref=tasks.WORKFLOW)):
        assert client.get(PATH, headers=headers).status_code == 403
        assert client.post(PATH, headers=headers, json=batch()).status_code == 403
    other = '/api/tasks/valuation'
    assert client.post(other, headers=identity(other, workflow_ref=tasks.ANNUAL_WORKFLOW)).status_code == 403
    assert not db.cache_get(updates.KEY)


def test_publication_idempotent_and_visible_everywhere(client, identity, monkeypatch):
    monkeypatch.setattr(updates, 'today', lambda: DAY)
    monkeypatch.setattr(config, 'ACCESS_CODE', H['X-Access-Code'])
    job = identity(PATH, workflow_ref=tasks.ANNUAL_WORKFLOW)
    assert client.get(PATH, headers=job).json()['filed'] == {}
    assert client.post(PATH, headers=job, json=batch()).json()['updated'] == 1
    assert client.post(PATH, headers=job, json=batch()).json()['updated'] == 0
    assert client.get(PATH, headers=job).json()['ends'] == {SYMBOL: '2026-12-31'}
    data = client.get('/api/results/CAP.PA?period=annual&archive=true', headers=H).json()
    assert data['archive']['updated'] and data['archive']['checked'] == DAY.isoformat()
    assert data['archive']['url'] == reports.AMF_ROOT + FILE
    assert not data['archive']['month_precision'] and data['rows'][0]['eps'] is None
    detail = client.get('/api/screener?compact=true&full=true', headers=H).json()['details'][SYMBOL]
    assert detail['fiscal_end'] == '2026-12-31' and not detail['ratios_fresh']
    assert detail['ratios'] == {'netMargin': .04} and not calls
    assert BASE.rows()[0]['date'] == '2025-12-31'


@pytest.mark.parametrize('bad', [
    {'isin': 'FR0000000000'}, {'lei': 'A' * 20}, {'currency': 'USD'}, {'income_tag': 'ProfitLoss'},
    {'revenue_tag': 'RevenueFromContractsWithCustomers'}, {'revenue': 0}, {'eps': 'NaN'},
    {'filed': '2027-05-01'}, {'path': '../foreign.zip'}, {'path': 'https://other.invalid/doc.zip'},
    {'net_income': False}, {'period': '2026-01-03'},
])
def test_bad_publication_cannot_replace_saved_accounts(client, monkeypatch, bad):
    monkeypatch.setattr(updates, 'today', lambda: DAY)
    updates.publish(batch())
    saved = db.cache_get(updates.KEY)
    message = batch()
    for row in message['reports'][SYMBOL]:
        row.update(bad)
    with pytest.raises((ValueError, KeyError)):
        updates.publish(message)
    assert db.cache_get(updates.KEY) == saved


def test_delivery_rollback_and_unreadable_cache(client, identity, monkeypatch):
    monkeypatch.setattr(updates, 'today', lambda: DAY)
    bad = batch()
    bad['reports']['ZZZZ'] = rows()
    job = identity(PATH, workflow_ref=tasks.ANNUAL_WORKFLOW)
    assert client.post(PATH, headers=job, json=bad).status_code == 422
    assert not db.cache_get(updates.KEY)
    db.cache_set(updates.KEY, '{')
    assert updates.current()[SYMBOL] is BASE
    db.cache_set(updates.KEY, json.dumps(bad))
    assert updates.current()[SYMBOL].years[0][0] == '2026-12-31'
    assert 'ZZZZ' not in updates.current()
    monkeypatch.setattr(updates, 'MAX_BYTES', 40)
    assert client.post(PATH, headers=job, json=batch()).status_code == 413


def test_sec_rollover_and_no_rollback(client, monkeypatch):
    monkeypatch.setattr(updates, 'today', lambda: DAY)
    assert updates.last_closed_quarter(date(2027, 1, 1)) == '2026q4'
    assert updates.next_quarter('2026q4') == '2027q1'
    with pytest.raises(ValueError):
        updates.publish(dict(through='2027q1', reports={}, checked=['sec']))
    stock = reports.SOURCES['AAPL']
    meta = dict(symbol='AAPL', isin=stock.isin, cik=stock.entity, issuer='Apple', form='10-K',
                accession='0000320193-26-000100', filed='2026-11-02', currency='USD',
                income_tag=stock.income_tag, revenue_tag=stock.revenue_tag)
    records = [dict(meta, period=f'{year}-09-30', revenue=400000000000, net_income=100000000000, eps=7)
               for year in (2026, 2025)]
    updates.publish(dict(through='2026q4', reports={'AAPL': records}, checked=['sec']))
    assert updates.current()['AAPL'].years[0][0] == '2026-09-30'
    with pytest.raises(ValueError):
        updates.publish(dict(through='2026q3', reports={}, checked=[]))
    for row in records:
        row['cik'] = '12'
    with pytest.raises(ValueError):
        updates.checked('AAPL', records, DAY)


def test_amf_index_rejects_mismatch_and_unrelated_url():
    record = dict(identificationsociete_iso_cd_isi=BASE.isin, identificationsociete_iso_cd_lei=BASE.entity,
                  url_de_recuperation=reports.AMF_ROOT + FILE, informationdeposee_inf_lng_inf='Français',
                  uin_dat_amf='2027-03-20T08:00:00+00:00')
    candidates = collector['candidates']
    assert list(candidates([record], reports.SOURCES, {}, DAY)) == [SYMBOL]
    assert candidates([record], reports.SOURCES, {SYMBOL: '2027-03-20'}, DAY) == {}
    for bad in (dict(identificationsociete_iso_cd_lei='X' * 20), dict(identificationsociete_iso_cd_isi='OTHER'),
                dict(url_de_recuperation='https://other.invalid/' + FILE), dict(uin_dat_amf='2028-01-01')):
        assert not candidates([record | bad], reports.SOURCES, {}, DAY)


def test_esef_annual_units_sign_scale_and_exclusions(tmp_path):
    header = f"""<html xmlns:ix="http://www.xbrl.org/2013/inlineXBRL"
        xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:iso4217="http://www.xbrl.org/2003/iso4217"
        xmlns:ifrs-full="https://xbrl.ifrs.org/taxonomy/2024-03-27/ifrs-full">
        <xbrli:unit id="u"><xbrli:measure> iso4217:EUR </xbrli:measure></xbrli:unit>
        <xbrli:unit id="eps"><xbrli:divide>
          <xbrli:unitNumerator><xbrli:measure>iso4217:EUR</xbrli:measure></xbrli:unitNumerator>
          <xbrli:unitDenominator><xbrli:measure>xbrli:shares</xbrli:measure></xbrli:unitDenominator>
        </xbrli:divide></xbrli:unit>"""
    def series(year, ref, dimension=''):
        return f"""<xbrli:context id="{ref}"><xbrli:entity><xbrli:identifier>{BASE.entity}</xbrli:identifier>
          </xbrli:entity><xbrli:period><xbrli:startDate>{year}-01-01</xbrli:startDate>
          <xbrli:endDate>{year}-12-31</xbrli:endDate></xbrli:period>{dimension}</xbrli:context>
          <ix:nonFraction name="ifrs-full:Revenue" contextRef="{ref}" unitRef="u" scale="6"
            format="ixt:num-comma-decimal">1&#160;000,2</ix:nonFraction>
          <ix:nonFraction name="ifrs-full:ProfitLossAttributableToOwnersOfParent"
            contextRef="{ref}" unitRef="u" sign="-" scale="3">5</ix:nonFraction>
          <ix:nonFraction name="ifrs-full:DilutedEarningsLossPerShare"
            contextRef="{ref}" unitRef="eps" scale="3">10</ix:nonFraction>"""
    xml = header + series(2026, 'n') + series(2025, 'prev') + series(2026, 'sector', '<xbrli:scenario/>') + '</html>'
    archive = tmp_path / 'test.zip'
    with zipfile.ZipFile(archive, 'w') as z:
        z.writestr('reports/doc.xhtml', xml)
    assert not amf.extract(archive, 'X' * 20)
    facts = amf.extract(archive, BASE.entity)
    assert len(facts) == 6
    meta = dict(filed='2027-03-01')
    data = amf.statements(facts, meta)
    assert len(data) == 2 and data[0]['revenue'] == 1000200000 and data[0]['net_income'] == -5000
    assert data[0]['eps'] == ''
    assert not amf.statements(facts + [(*facts[0][:-1], 123)], meta)


def test_failed_download_preserves_quarter_and_dates(client, monkeypatch, tmp_path):
    def offline(*_):
        raise OSError('indisponible')
    collect = collector['collect']
    monkeypatch.setitem(collect.__globals__, 'download', offline)
    payload, failed = collect(updates.cursor(), tmp_path, DAY)
    assert failed == ['SEC', 'Index AMF'] and payload['through'] == '2026q3'
    assert payload['reports'] == {} and payload['checked'] == []
    updates.publish(payload)
    assert updates.read()[0]['checked'] == {}


def test_download_retries_only_temporary_errors(monkeypatch, tmp_path):
    download = collector['download']
    url = collector['DILA']
    target = tmp_path / 'index.json'
    def stream(data):
        response = BytesIO(data)
        response.headers = {'Content-Length': '2'}
        return response
    results = iter([HTTPError(url, 503, '', {}, None), stream(b'['), stream(b'[]'),
                    HTTPError(url, 403, '', {}, None), stream(b'[]')])
    def serve(request, timeout):
        value = next(results)
        if isinstance(value, HTTPError):
            raise value
        return value
    waits = []
    monkeypatch.setattr(collector['time'], 'sleep', waits.append)
    monkeypatch.setitem(download.__globals__, 'urlopen', serve)
    download(url, target, 10)
    assert target.read_bytes() == b'[]' and waits == [2, 4]
    with pytest.raises(HTTPError):
        download(url, target, 10)
    with pytest.raises(ValueError):
        download(url, target, 1)
    assert waits == [2, 4]
