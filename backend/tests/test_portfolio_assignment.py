from test_api import client, fake_http, H
from test_ledger import create, SELL
from app import db, portfolio
from backup_database import backup
from restore_database import restore
from sqlalchemy import create_engine


def test_move_lot_preserves_journal_and_total(client, tmp_path, monkeypatch):
    ident = create(client)
    create(client)
    path = '/api/positions/' + ident
    assert client.post(path + '/movements', headers=H, json=SELL).is_success
    url = path + '/portfolio'
    assert client.put(url, json=dict(name='PEA')).status_code == 401
    for name in (' ', 'x'*49, 'abc\x00'):
        assert client.put(url, headers=H, json=dict(name=name)).status_code == 422
    before = portfolio.portfolio('USD')
    with db.engine.connect() as conn:
        checks = portfolio.journal_checks(conn, [db.today()])
    assert client.put(url, headers=H, json=dict(name=' PEA ')).json() == {'portfolio_name': 'PEA'}
    after = portfolio.portfolio('USD')
    assert before['total'] == after['total']
    with db.engine.connect() as conn:
        assert portfolio.journal_checks(conn, [db.today()]) == checks
    assert {p['portfolio_name']: p['quantity'] for p in after['items']} == {'Principal': 10, 'PEA': 6}
    saved = backup(tmp_path / 'saved.json')
    monkeypatch.setattr(db, 'engine', create_engine('sqlite://'))
    restore(saved)
    assert {p['portfolio_name'] for p in db.records(db.positions)} == {'Principal', 'PEA'}


def test_new_lot_in_selected_portfolio_preserved_after_edit(client):
    from test_ledger import BUY
    created = client.post('/api/positions', headers=H, json=dict(BUY, portfolio_name=' PEA   Monde '))
    assert created.is_success
    path = '/api/positions/' + created.json()['id']
    assert client.put(path, headers=H, json=dict(BUY, quantity=2)).is_success
    lot, = db.records(db.positions)
    assert lot['portfolio_name'] == 'PEA Monde' and lot['quantity'] == 2


def test_bad_destination_rejected_before_provider_or_write(client):
    from test_api import calls
    from test_ledger import BUY
    from test_xtb import BUY as XTB_BUY
    for route, data in [('', BUY), ('/import', dict(rows=[BUY])), ('/import-xtb', dict(rows=[XTB_BUY]))]:
        for value in (' ', 'x'*49, 'PEA\x00'):
            body = dict(data, portfolio_name=value)
            assert client.post('/api/positions'+route, headers=H, json=body).status_code == 422
    assert not calls and not db.records(db.positions)


def test_change_destination_cannot_duplicate_csv_purchase(client):
    from test_ledger import BUY
    for target, count in [('PEA', 1), ('Autre', 0), ('PEA', 0)]:
        batch = dict(rows=[BUY], portfolio_name=target)
        result = client.post('/api/positions/import', headers=H, json=batch)
        assert result.json() == dict(imported=count, skipped=1-count)
    assert [p['portfolio_name'] for p in db.records(db.positions)] == ['PEA']


def test_xtb_sales_never_cross_accounts_and_roll_back_batch(client):
    from test_xtb import BUY, PART, PATH
    first = dict(rows=[BUY], portfolio_name='Titres')
    assert client.post(PATH, headers=H, json=first).is_success
    other = dict(BUY, symbol='MSFT', reference='999')
    batch = dict(rows=[other, PART], portfolio_name='Autre')
    assert client.post(PATH, headers=H, json=batch).status_code == 409
    assert len(db.records(db.positions)) == len(db.records(db.ledger)) == 1
    batch.update(portfolio_name='Titres')
    assert client.post(PATH, headers=H, json=batch).json()['sold'] == 1
    assert client.post(PATH, headers=H, json=batch).json()['skipped'] == 2


def test_dividends_assigned_to_the_right_lot_of_same_symbol(client):
    from test_xtb import BUY, DIV, PATH
    from app import ledger
    for name, ref, qty in [('A', '800', 2), ('B', '801', 3)]:
        batch = dict(rows=[dict(BUY, reference=ref, quantity=qty)], portfolio_name=name)
        assert client.post(PATH, headers=H, json=batch).is_success
    assert client.post(PATH, headers=H, json=dict(flows=[DIV])).status_code == 409
    dividend = dict(flows=[DIV], portfolio_name='B')
    assert client.post(PATH, headers=H, json=dividend).json()['flows'] == 1
    assert client.post(PATH, headers=H, json=dividend).json()['skipped'] == 1
    dividend.update(portfolio_name='A')
    assert client.post(PATH, headers=H, json=dividend).status_code == 409
    assert {p['portfolio_name']: p['dividends'] for p in ledger.lots()} == {'A': 0, 'B': 8}
