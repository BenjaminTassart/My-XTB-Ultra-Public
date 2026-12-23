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

DEPOSIT = dict(kind='DEPOSIT', reference='321', day='2025-01-03', currency='USD', amount=200)
DIV = dict(kind='DIVIDEND', symbol='AAPL', reference='322', day='2025-01-04', currency='USD', amount=10, tax=2)
PART = dict(BUY, sales=[dict(day='2025-01-05', price=120, quantity=0.5)])


def test_combined_batch_and_idempotence(client):
    assert client.post('/api/cash', headers=H, json=dict(kind='OPEN', day='2025-01-01', currency='USD', amount=10)).is_success
    batch = dict(rows=[PART], flows=[DEPOSIT, DIV, dict(DEPOSIT, reference='323', kind='WITHDRAW', amount=5)])
    result = client.post(PATH, headers=H, json=batch)
    assert result.json() == dict(created=1, sold=1, flows=3, skipped=0)
    assert client.post(PATH, headers=H, json=batch).json()['skipped'] == 4
    lot = ledger.lots()[0]
    assert lot['quantity'] == 1.5 and lot['dividends'] == 8 and lot['realized'] == 9.75
    from app import cash
    assert cash.balances(db.records(db.cash), ledger.lots()) == {'USD': 72}
    completed = dict(BUY, sales=PART['sales'] + [dict(day='2025-01-08', price=110, quantity=1.5)])
    assert send(client, completed).json()['sold'] == 1
    assert ledger.lots()[0]['quantity'] == 0
    assert send(client, PART).status_code == 409


def test_reject_ambiguous_or_mismatched_imports(client):
    assert client.post(PATH, headers=H, json=dict(rows=[BUY], flows=[DEPOSIT])).status_code == 409
    assert not db.records(db.positions)
    for flows in ([dict(DIV, tax=20)], [DIV, DIV], [dict(DEPOSIT, amount=-1)]):
        assert client.post(PATH, headers=H, json=dict(flows=flows)).status_code == 422
    for flows in ([dict(DIV, currency='EUR')], [dict(DIV, day='2024-12-01')]):
        assert client.post(PATH, headers=H, json=dict(rows=[BUY], flows=flows)).status_code == 409
    assert client.post(PATH, headers=H, json=dict(rows=[BUY, dict(BUY, reference='888')], flows=[DIV])).status_code == 409
    assert not db.records(db.positions)
    assert send(client, dict(BUY, sales=[dict(day='2025-01-05', price=15, quantity=3)])).status_code == 422


def test_dividend_only_and_tax_conflict(client):
    send(client, BUY)
    assert client.post(PATH, headers=H, json=dict(flows=[DIV])).json()['flows'] == 1
    assert client.post(PATH, headers=H, json=dict(flows=[dict(DIV, tax=1)])).status_code == 409
    assert ledger.lots()[0]['dividends'] == 8
