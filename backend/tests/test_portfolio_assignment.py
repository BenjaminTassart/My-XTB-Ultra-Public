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
