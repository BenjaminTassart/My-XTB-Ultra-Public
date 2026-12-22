import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from test_api import H, client, fake_http
from app import db, ledger, service
from fastapi import HTTPException

BUY = dict(symbol='AAPL', purchase_date='2025-01-02', currency='USD', quantity=10, entry_price=100, fees=10)
SELL = dict(kind='SELL', day='2025-02-01', quantity=4, price=130, fees=2)
DIV = dict(kind='DIVIDEND', day='2025-03-01', price=12, fees=1)


def create(client):
    return client.post('/api/positions', headers=H, json=BUY).json()['id']


def item(client):
    return client.get('/api/portfolio?currency=USD', headers=H).json()['items'][0]


def test_partial_sale_fees_income_and_reversal(client):
    ident = create(client)
    path = f'/api/positions/{ident}/movements'
    assert client.post(path, json=SELL).status_code == 401
    sale = client.post(path, headers=H, json=SELL).json()
    assert client.post(path, headers=H, json=DIV).status_code == 200
    p = item(client)
    assert p['quantity'] == 6 and p['remaining_cost'] == 606
    assert p['realized'] == 114 and p['dividends'] == 11
    assert p['unrealized'] == 597 and p['gain_pct'] == pytest.approx(597 / 606 * 100)
    assert client.put('/api/positions/' + ident, headers=H, json=BUY).status_code == 409
    assert client.delete(path + '/' + sale['id'], headers=H).status_code == 200
    assert item(client)['quantity'] == 10


@pytest.mark.parametrize('bad', [dict(quantity=11), dict(day='2024-12-01'), dict(day='2999-01-01'),
                                 dict(price=-1), dict(fees=-2), dict(quantity=None)])
def test_bad_sales(client, bad):
    path = f'/api/positions/{create(client)}/movements'
    assert client.post(path, headers=H, json={**SELL, **bad}).status_code in (409, 422)
    assert item(client)['movements'] == []


def test_concurrent_sale(client):
    ident = create(client)

    def attempt(_):
        try:
            ledger.record(ident, ledger.Movement(**{**SELL, 'quantity': 8}))
            return 1
        except HTTPException as error:
            assert error.status_code == 409
            return 0

    with ThreadPoolExecutor(2) as pool:
        assert sum(pool.map(attempt, range(2))) == 1
    assert item(client)['quantity'] == 2


def test_full_sale_no_external_fetch(client, monkeypatch):
    path = f'/api/positions/{create(client)}/movements'
    client.post(path, headers=H, json={**SELL, 'quantity': 10})
    monkeypatch.setattr(service, 'get_quote', lambda _: pytest.fail('activité sur lot clôturé'))
    row = item(client)
    assert row['value'] == 0 and row['realized'] == 288 and row['gain_pct'] is None


def test_import_atomic_and_repeat(client):
    path = '/api/positions/import'
    assert client.post(path, json={'rows': [BUY]}).status_code == 401
    assert client.post(path, headers=H, json={'rows': [BUY, dict(BUY, currency='EUR')]}).status_code == 400
    assert not db.records(db.positions)
    assert client.post(path, headers=H, json={'rows': [BUY, BUY]}).json() == {'imported': 1, 'skipped': 1}
    assert client.post(path, headers=H, json={'rows': [BUY]}).json()['imported'] == 0
    assert len(db.records(db.ledger)) == 1


def test_snapshots_export_and_cleanup(client, monkeypatch):
    path = '/api/valuations?currency=USD'
    assert client.post(path, headers=H).status_code == 409
    ident = create(client)
    client.post(path, headers=H)
    client.post(f'/api/positions/{ident}/movements', headers=H, json=SELL)
    assert client.post(path, headers=H).json()['value'] == 1203
    assert len(client.get(path, headers=H).json()['items']) == 1
    quote = service.get_quote('AAPL')[0]
    monkeypatch.setattr(service, 'get_quote', lambda _: (quote, True))
    assert client.post(path, headers=H).status_code == 409
    data = client.get('/api/data/export', headers=H).json()
    assert len(data['ledger']) == 2 and len(data['valuations']) == 1
    client.post('/api/data/delete', headers=H, json={'scope': 'positions', 'confirmation': 'SUPPRIMER'})
    assert not db.records(db.ledger) and not db.records(db.valuations)


def test_old_backup_restores_undated_lot(client, tmp_path):
    from restore_database import restore
    tables = {t.name: [] for t in db.metadata.sorted_tables if t.name not in ('ledger', 'valuations')}
    tables['positions'] = [dict(id='legacy', symbol='AAPL', currency='USD', entry_price=0, quantity=1)]
    path = tmp_path / 'old.json'
    path.write_text(json.dumps(dict(format='my-xtb-ultra-full-backup', version=1, tables=tables)))
    restore(path)
    row = item(client)
    assert row['purchase_date'] is None and row['gain_pct'] is None and row['fees'] == 0


def test_unknown_insert_rowcount(client, monkeypatch):
    # Le pilote peut laisser rowcount à -1 après un INSERT, même réussi.
    from sqlalchemy.engine import CursorResult
    monkeypatch.setattr(CursorResult, 'rowcount', property(lambda _: -1))
    assert db.increment('demo', limit=1)
    assert not db.increment('demo', limit=1)
    result = client.post('/api/positions/import', headers=H, json={'rows': [BUY, BUY]})
    assert result.json() == {'imported': 1, 'skipped': 1}


def test_reimport_after_edit_keeps_one_imported_lot(client):
    def upload(row):
        return client.post('/api/positions/import', headers=H, json={'rows': [row]}).json()

    assert upload(BUY)['imported'] == 1
    ident = item(client)['id']
    corrected = dict(BUY, quantity=12)
    assert client.put('/api/positions/' + ident, headers=H, json=corrected).status_code == 200
    assert upload(corrected) == {'imported': 0, 'skipped': 1}
    assert upload(BUY)['skipped'] == 1
    assert client.post('/api/positions/' + ident + '/movements', headers=H, json=SELL).status_code == 200
    assert upload(corrected)['skipped'] == 1
    assert len(db.records(db.positions)) == 1
    assert item(client)['quantity'] == 8
    assert upload(dict(corrected, fees=11))['imported'] == 1


def test_manual_lot_does_not_hide_csv_purchase(client):
    create(client)
    result = client.post('/api/positions/import', headers=H, json={'rows': [BUY]})
    assert result.json()['imported'] == 1
