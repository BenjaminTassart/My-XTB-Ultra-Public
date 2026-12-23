import time
import pytest
from test_api import client, fake_http, H
from app import db, portfolio, validation


@pytest.mark.parametrize('direction,sign', [('above', 1), ('below', -1)])
def test_daily_crossings_and_history(client, monkeypatch, direction, sign):
    body = dict(symbol='AAPL', direction=direction, threshold=3, daily=True, recurring=True)
    ident = client.post('/api/alerts', headers=H, json=body).json()['id']
    start = time.time() - 70
    sent = []
    with db.engine.begin() as conn:
        conn.execute(db.subscriptions.insert().values(id='phone', payload='{}'))
    monkeypatch.setattr(portfolio, 'push_ready', lambda: True)
    monkeypatch.setattr(portfolio, 'send_notification', lambda sub, data: sent.append(data['body']))

    def check(i, change):
        quote = dict(price=202, currency='USD', changePercent=change, market_time=validation.market_time(start+i))
        monkeypatch.setattr(portfolio, 'load_quotes', lambda symbols: {'AAPL': (quote, False)})
        return portfolio.check_alerts(automatic=True)

    assert check(1, -sign * 6)['triggered'] == 0
    assert check(2, sign * 3)['triggered'] == 1
    assert check(3, None)['warnings']
    assert check(4, -101)['warnings']
    assert check(5, sign * 4)['sent'] == 0
    assert check(6, 0)['rearmed'] == 1
    assert check(7, sign * 5)['triggered'] == 1
    assert len(sent) == 2 and f'{sign*5:+g} %' in sent[-1]
    path = '/api/alerts/' + ident
    rows = client.get(path + '/history', headers=H).json()['items']
    assert [r['daily_change'] for r in rows] == [sign*5, sign*3]
    assert all(r['daily'] and r['price'] == 202 for r in rows)
    assert client.put(path, headers=H, json=dict(body, daily=False)).is_success
    assert db.records(db.alerts)[0]['daily_change'] is None


def test_daily_validation(client):
    body = dict(symbol='AAPL', direction='below', daily=True)
    for value in (0, -1, 100, 101):
        assert client.post('/api/alerts', headers=H, json=dict(body, threshold=value)).status_code == 422
    assert client.post('/api/alerts', headers=H, json=dict(body, threshold=101, daily=False)).is_success
