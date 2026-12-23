import json
import time

import pytest
from sqlalchemy import create_engine

from test_api import H, client, fake_http
from app import db, portfolio, validation
from backup_database import backup
from restore_database import restore


@pytest.mark.parametrize('direction,other', [('above', 199), ('below', 201)])
def test_cycles_and_deliveries(client, monkeypatch, direction, other):
    body = dict(symbol='AAPL', threshold=200, direction=direction, recurring=True)
    ident = client.post('/api/alerts', headers=H, json=body).json()['id']
    with db.engine.begin() as conn:
        conn.execute(db.subscriptions.insert().values(id='phone', payload='{}'))
    sent = []
    monkeypatch.setattr(portfolio, 'push_ready', lambda: True)
    monkeypatch.setattr(portfolio, 'send_notification', lambda *args: sent.append(args))
    start = time.time() - 60

    def check(price, offset, stale=False, currency='USD'):
        quote = dict(price=price, currency=currency, market_time=validation.market_time(start + offset))
        monkeypatch.setattr(portfolio, 'load_quotes', lambda symbols: {'AAPL': (quote, stale)})
        result = portfolio.check_alerts(automatic=True)
        return result['triggered'], result['rearmed'], result['sent']

    assert check(200, 1) == (1, 0, 1)
    assert check(200, 2) == (0, 0, 0)
    assert check(other, 2) == check(other, 1) == (0, 0, 0)
    assert check(other, 3, stale=True) == check(other, 4, currency='EUR') == (0, 0, 0)
    assert check(other, 5) == (0, 1, 0)
    assert not db.records(db.deliveries)
    assert check(200, 4) == (0, 0, 0)
    assert check(200, 6) == (1, 0, 1)
    assert len(sent) == 2
    body.pop('recurring')
    assert client.put('/api/alerts/' + ident, headers=H, json=body).is_success
    assert check(200, 7) == (1, 0, 1)
    assert check(other, 8) == check(200, 9) == (0, 0, 0)


def test_old_schema_and_backups(client, monkeypatch, tmp_path):
    monkeypatch.setattr(db, 'engine', create_engine('sqlite://'))
    with db.engine.begin() as conn:
        conn.exec_driver_sql('CREATE TABLE alerts (id TEXT PRIMARY KEY, symbol TEXT, threshold FLOAT, direction TEXT, currency TEXT, triggered_at FLOAT, price FLOAT)')
        conn.exec_driver_sql("INSERT INTO alerts VALUES ('old','AAPL',200,'above','USD',10,210)")
    db.init()
    db.init()
    old = db.records(db.alerts)[0]
    assert old['triggered_at'] == 10 and not old['recurring']
    path = backup(tmp_path / 'old.json')
    data = json.loads(path.read_text())
    data['version'] = 3
    for field in ('observed_at', 'recurring'):
        del data['tables']['alerts'][0][field]
    path.write_text(json.dumps(data))
    monkeypatch.setattr(db, 'engine', create_engine('sqlite://'))
    restore(path)
    assert db.records(db.alerts) == [old]
    with db.engine.begin() as conn:
        conn.execute(db.alerts.update().values(recurring=True, observed_at=9))
    path = backup(tmp_path / 'new.json')
    monkeypatch.setattr(db, 'engine', create_engine('sqlite://'))
    restore(path)
    assert db.records(db.alerts) == [dict(old, recurring=True, observed_at=9)]
