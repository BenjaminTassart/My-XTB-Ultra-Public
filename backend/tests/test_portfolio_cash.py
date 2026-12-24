"""Soldes, relevés et migration sans recours à un portefeuille réel."""
import json
import uuid

import pytest
from sqlalchemy import create_engine

from test_api import client, fake_http, H
from app import db, portfolio, service
from app.errors import ProviderError
from backup_database import backup
from restore_database import restore
from test_ledger import BUY, DIV, SELL
from test_xtb import DEPOSIT, PATH


def post(client, route, **body):
    return client.post('/api/' + route, headers=H, json=body)


def opening(client, name, amount=1500, **changes):
    return post(client, 'cash', **dict(dict(kind='OPEN', day='2025-01-01', currency='USD',
                amount=amount, portfolio_name=name), **changes))


def account(client, name=None):
    params = {'currency': 'USD'}
    if name:
        params['portfolio_name'] = name
    return client.get('/api/portfolio', headers=H, params=params).json()


def lot(client, name, **changes):
    result = post(client, 'positions', **dict(BUY, portfolio_name=name, **changes))
    assert result.is_success, result.text
    return result.json()['id']


def history(client, name=None):
    params = {'currency': 'USD'}
    if name:
        params['portfolio_name'] = name
    return client.get('/api/valuations', headers=H, params=params).json()['items']


def test_two_accounts_same_stock_isolate_every_flow_and_reuse_quotes(client, monkeypatch):
    first = lot(client, 'PEA')
    lot(client, 'CTO', quantity=2)
    assert opening(client, ' PEA ').is_success
    assert opening(client, 'PEA').status_code == 409
    assert opening(client, 'CTO', 500).is_success
    assert opening(client, 'PEA', 25, kind='DEPOSIT').is_success
    assert opening(client, 'CTO', 5, kind='WITHDRAW').is_success
    for event in (DIV, SELL):
        assert post(client, f'positions/{first}/movements', **event).is_success
    assert account(client, 'PEA')['balances'] == {'USD': 1044}
    assert account(client, 'CTO')['balances'] == {'USD': 285}
    calls, rates = [], []
    quote = service.get_quote
    monkeypatch.setattr(service, 'get_quote', lambda s: calls.append(s) or quote(s))
    monkeypatch.setattr(service, 'get_fx', lambda *args: rates.append(args) or
                        dict(rate=0.5, stale=False, date=db.today()))
    all_data = portfolio.portfolio('EUR')
    assert all_data['cash_total'] == 1329 / 2
    assert all_data['net_value'] == sum(a['net_value'] for a in all_data['accounts'])
    assert calls == ['AAPL'] and rates == [('USD', 'EUR')]


def test_empty_cash_only_accounts_and_deletion_scoped(client):
    for bad in ['   ', 'x'*49]:
        assert opening(client, bad).status_code == 422
    a = opening(client, 'A', 10).json()
    b = opening(client, 'B', 0).json()
    assert opening(client, 'B', 30, kind='DEPOSIT').is_success
    portfolio.save_snapshot('USD')
    assert client.delete('/api/cash/' + b['id'], headers=H).status_code == 409
    assert client.delete('/api/cash/' + a['id'], headers=H).is_success
    assert account(client)['net_value'] == 30
    assert set(account(client)['history_names']) == {'A', 'B'}
    assert history(client, 'A')[0]['net_value'] == 10
    assert account(client, 'B')['items'] == []
    assert account(client, 'A')['cash'] == []
    assert opening(client, 'A', 20, kind='DEPOSIT').status_code == 409


def test_import_must_have_own_opening_and_cannot_replay_elsewhere(client):
    opening(client, 'A')
    batch = dict(portfolio_name='B', flows=[DEPOSIT])
    assert client.post(PATH, headers=H, json=batch).status_code == 409
    opening(client, 'B')
    assert client.post(PATH, headers=H, json=batch).json()['flows'] == 1
    assert client.post(PATH, headers=H, json=batch).json()['skipped'] == 1
    batch.update(portfolio_name='A')
    assert client.post(PATH, headers=H, json=batch).status_code == 409
    assert account(client, 'A')['cash_total'] == 1500
    assert account(client, 'B')['cash_total'] == 1700


def test_daily_and_manual_history_are_independent(client, monkeypatch):
    monkeypatch.setattr(db, 'today', lambda: '2025-02-05')
    opening(client, 'A & B')
    opening(client, 'C')
    lot(client, 'A & B')
    for _ in range(2):
        portfolio.save_snapshot('USD')
    assert len(history(client)) == len(history(client, 'A & B')) == len(history(client, 'C')) == 1
    assert history(client, 'A & B')[0]['net_value'] == 2495
    assert history(client, 'C')[0]['net_value'] == 1500
    assert history(client, 'Autre') == []
    assert opening(client, 'C', 200, day='2025-02-01', kind='DEPOSIT').is_success
    assert not history(client, 'C')[0]['verified'] and not history(client)[0]['verified']
    assert history(client, 'A & B')[0]['verified']
    url = '/api/valuations?currency=USD&portfolio_name=C'
    assert client.post(url).status_code == 401
    assert client.post(url, headers=H).is_success
    assert history(client, 'C')[0]['net_value'] == 1700 and history(client, 'C')[0]['verified']
    assert not history(client)[0]['verified']
    assert client.post(url + '2', headers=H).status_code == 409
    monkeypatch.setattr(db, 'today', lambda: '2025-02-06')
    assert client.post('/api/valuations?currency=USD&portfolio_name=A%20%26%20B', headers=H).is_success
    assert len(history(client, 'A & B')) == 2 and len(history(client)) == len(history(client, 'C')) == 1


def test_partial_daily_snapshot_keeps_fresh_account(client, monkeypatch):
    lot(client, 'Indisponible')
    opening(client, 'Valide', 75)

    def failure(symbol):
        raise ProviderError('reseau', 'test', 'indisponible')

    monkeypatch.setattr(service, 'get_quote', failure)
    result = portfolio.daily_snapshot()
    assert 'USD' in result['warnings']
    assert not history(client) and not history(client, 'Indisponible')
    assert history(client, 'Valide')[0]['net_value'] == 75
    assert client.post('/api/valuations?currency=USD&portfolio_name=Valide', headers=H).is_success


def test_reclassification_checks_and_balance_scope(client):
    ident = lot(client, 'A')
    opening(client, 'A')
    opening(client, 'B', 100, day='2025-01-10')
    portfolio.save_snapshot('USD')
    assert client.put('/api/positions/' + ident + '/portfolio', headers=H, json={'name': 'B'}).is_success
    assert all(history(client, name)[0]['verified'] is False for name in ('A', 'B', None))
    assert account(client, 'A')['cash_total'] == 1500
    assert account(client, 'B')['cash_total'] == 100


def test_migrate_v7_distribute_exactly_export_restore_erase(client, tmp_path, monkeypatch):
    lot(client, 'A')
    lot(client, 'B', quantity=1)
    first = opening(client, 'Principal', '1200.0001').json()
    deposit = opening(client, 'Principal', '50.1', kind='DEPOSIT').json()
    saved = backup(tmp_path / 'old.json')
    old = json.loads(saved.read_bytes())
    old['version'] = 7
    del old['tables']['portfolio_values']
    for row in old['tables']['cash']:
        del row['portfolio_name']
    old['tables']['valuations'].append(dict(currency='USD', day='2025-02-01', value=505))
    saved.write_text(json.dumps(old))
    monkeypatch.setattr(db, 'engine', create_engine('sqlite:///' + str(tmp_path / (uuid.uuid4().hex + '.db'))))
    restore(saved)
    assert history(client)[0]['value'] == 505 and history(client, 'A') == []
    assert account(client, 'A')['cash'] == account(client, 'B')['cash'] == []
    total = account(client)['net_value']
    assert account(client)['balances'] == {'USD': 130.1001}
    assert opening(client, 'A').status_code == 409
    url = '/api/cash/' + first['id'] + '/allocate'
    parts = [dict(name='A', amount='1000.0001'), dict(name='B', amount=200)]
    flows = {deposit['id']: 'A'}
    request = dict(shares=parts, flows=flows)
    assert client.post(url, json=request).status_code == 401
    for changes in [dict(shares=[dict(name='A', amount='1200.0001')]),
                    dict(shares=[dict(name='A', amount=1000), parts[1]]),
                    dict(shares=parts + [dict(name=' A ', amount=0)]), dict(flows={}),
                    dict(flows={str(uuid.uuid4()): 'A'}), dict(flows={deposit['id']: 'C'})]:
        assert client.post(url, headers=H, json=dict(request, **changes)).status_code in (409, 422)
        assert all(r['portfolio_name'] is None for r in db.records(db.cash))
    assert client.post(url, headers=H, json=request).is_success
    assert client.post(url, headers=H, json=request).status_code == 409
    assert account(client)['net_value'] == total
    assert account(client, 'A')['cash_total'] == 40.1001
    assert account(client, 'B')['cash_total'] == 90
    portfolio.save_snapshot('USD')
    exported = client.get('/api/data/export', headers=H).json()
    assert len(exported['portfolio_values']) == 2
    path = backup(tmp_path / 'v8.json')
    assert json.loads(path.read_bytes())['version'] == 8
    monkeypatch.setattr(db, 'engine', create_engine('sqlite:///' + str(tmp_path / (uuid.uuid4().hex + '.db'))))
    restore(path)
    assert account(client)['net_value'] == total
    assert history(client, 'A')[0]['verified']
    assert post(client, 'data/delete', scope='positions', confirmation='SUPPRIMER').is_success
    assert not db.records(db.cash) and not db.records(db.portfolio_values)
