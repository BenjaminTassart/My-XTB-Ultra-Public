import json
import pytest

from test_api import H, client, fake_http
from test_ledger import create, SELL, DIV
from app import config, db, service, operations
from app.errors import ProviderError

OPEN = dict(kind='OPEN', day='2025-01-02', currency='USD', amount='1500')
TASK = '/api/tasks/valuation'
CRON = {'X-Cron-Secret': 'test'}


def add(client, **changes):
    return client.post('/api/cash', headers=H, json={**OPEN, **changes})


def test_flows_and_fees(client):
    assert client.post('/api/cash', json=OPEN).status_code == 401
    first = add(client).json()
    assert add(client).status_code == 409
    assert add(client, kind='DEPOSIT', day='2024-01-01').status_code == 409
    assert add(client, kind='DEPOSIT', amount='50.20').status_code == 200
    withdrawal = add(client, kind='WITHDRAW', amount='30.10').json()
    path = f'/api/positions/{create(client)}/movements'
    for event in [SELL, DIV]:
        assert client.post(path, headers=H, json=event).status_code == 200
    data = client.get('/api/portfolio?currency=USD', headers=H).json()
    assert data['balances'] == {'USD': 1039.1}
    assert data['net_value'] == pytest.approx(2242.1)
    assert client.delete('/api/cash/' + first['id'], headers=H).status_code == 409
    assert client.delete('/api/cash/' + withdrawal['id'], headers=H).status_code == 200
    assert client.get('/api/portfolio?currency=USD', headers=H).json()['cash_total'] == 1069.2


@pytest.mark.parametrize('bad', [dict(day='2999-01-01'), dict(amount='-1'), dict(amount='0.00001'),
                                dict(kind='WITHDRAW', amount=0), dict(currency='ABC')])
def test_bad_entry(client, bad):
    assert add(client, **bad).status_code == 422


def test_cron_and_stale_prices(client, monkeypatch):
    monkeypatch.setattr(config, 'CRON_SECRET', 'test')
    assert client.post(TASK, headers=H).status_code == 403
    assert client.post(TASK, headers=CRON).json()['updated'] == 0
    create(client)
    add(client, day='2025-02-01')
    for _ in range(2):
        assert client.post(TASK, headers=CRON).json()['updated'] == 2
    assert len(db.records(db.valuations)) == len(db.records(db.cash_values)) == 2
    assert client.get('/api/valuations?currency=USD', headers=H).json()['items'][0]['net_value'] == 3505
    quote = service.get_quote('AAPL')[0]
    monkeypatch.setattr(service, 'get_quote', lambda _: (quote, True))
    assert client.post(TASK, headers=CRON).json()['updated'] == 0

    def missing(_):
        raise ProviderError('reseau', 'test', 'indisponible')
    monkeypatch.setattr(service, 'get_quote', missing)
    assert client.post(TASK, headers=CRON).json()['updated'] == 0
    assert operations.latest('task:auto:')['valuation']['status'] == 'warning'
    assert len(db.records(db.valuations)) == 2


def test_cash_only_stale_fx_export_and_delete(client, monkeypatch):
    monkeypatch.setattr(config, 'CRON_SECRET', 'test')
    monkeypatch.setattr(service, 'get_fx', lambda *_: dict(rate=1, stale=True, date=db.today()))
    add(client)
    assert client.post(TASK, headers=CRON).json() == {'updated': 1, 'warnings': ['EUR']}
    exported = client.get('/api/data/export', headers=H).json()
    assert len(exported['cash']) == len(exported['cash_values']) == 1
    client.post('/api/data/delete', headers=H, json=dict(scope='personal', confirmation='SUPPRIMER'))
    assert not db.records(db.cash) and not db.records(db.cash_values)


def test_version_two_restore(client, tmp_path):
    from restore_database import restore
    tables = {t.name: [] for t in db.metadata.sorted_tables if t.name not in ('cash', 'cash_values')}
    tables['valuations'] = [dict(day='2025-01-01', value=42, currency='USD')]
    path = tmp_path / 'old.json'
    path.write_text(json.dumps(dict(format='my-xtb-ultra-full-backup', version=2, tables=tables)))
    restore(path)
    assert client.get('/api/valuations?currency=USD', headers=H).json()['items'] == tables['valuations']
