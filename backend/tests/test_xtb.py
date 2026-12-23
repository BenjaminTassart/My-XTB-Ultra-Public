from test_api import H, client, fake_http
from app import db, ledger

PATH = '/api/positions/import-xtb'
BUY = dict(reference='123', symbol='AAPL', purchase_date='2025-01-03', quantity=2, entry_price=100, fees=1)
CLOSED = dict(BUY, close_date='2025-02-01', close_price=110)


def send(client, *rows):
    return client.post(PATH, headers=H, json=dict(rows=rows))


def test_xtb_reimport_and_close(client):
    assert client.post(PATH, json=dict(rows=[BUY])).status_code == 401
    assert send(client, BUY).json()['created'] == 1
    assert send(client, BUY).json()['skipped'] == 1
    assert send(client, CLOSED).json() == dict(created=0, sold=1, skipped=0)
    assert send(client, CLOSED).json()['skipped'] == 1
    assert send(client, BUY).status_code == 409
    assert len(ledger.lots()) == 1
    lot = ledger.lots()[0]
    assert lot['quantity'] == 0 and lot['realized'] == 19


def test_xtb_atomic_rollback(client):
    assert send(client, CLOSED).json()['sold'] == 1
    response = send(client, dict(BUY, reference='888', quantity=1), dict(CLOSED, close_price=200))
    assert response.status_code == 409
    assert len(db.records(db.positions)) == 1 and len(db.records(db.ledger)) == 2


def test_xtb_reject_bad_rows(client):
    assert send(client, BUY, CLOSED).status_code == 409
    for changes in (dict(quantity=0), dict(close_price=20), dict(close_date='2020-01-01', close_price=99),
                    dict(reference='abc'), dict(symbol='AAPL.US'), dict(fees=-1)):
        assert send(client, dict(BUY, **changes)).status_code == 422
    assert not db.records(db.positions)


def test_xtb_manual_overlap(client):
    body = {k: v for k, v in BUY.items() if k != 'reference'}
    assert client.post('/api/positions', headers=H, json=dict(body, currency='USD')).status_code == 200
    assert send(client, BUY).status_code == 409
