import time
from test_api import H, client, fake_http
from app import db, portfolio, validation


def test_history_is_private_and_retains_original_threshold(client):
    body = dict(symbol='AAPL', threshold=200, direction='above')
    path = '/api/alerts/' + client.post('/api/alerts', headers=H, json=body).json()['id']
    history = path + '/history'
    assert client.get(history).status_code == 401
    assert client.get(history, headers=H).json()['items'] == []
    for _ in range(2):
        client.post('/api/alerts/check', headers=H)
    assert client.put(path, headers=H, json=dict(body, threshold=180)).is_success
    client.post('/api/alerts/check', headers=H)
    events = client.get(history, headers=H).json()['items']
    assert [row['threshold'] for row in events] == [180, 200]
    assert all(row['price'] == 200.5 and row['market_time'] for row in events)
    assert len(client.get('/api/data/export', headers=H).json()['alert_events']) == 2
    assert client.delete(path, headers=H).is_success
    assert not db.records(db.alert_events)


def test_history_recurring_cycles_and_limit(client, monkeypatch):
    body = dict(symbol='AAPL', threshold=200, direction='below', recurring=True)
    ident = client.post('/api/alerts', headers=H, json=body).json()['id']
    start = time.time() - 90
    for i, price in enumerate([190, 188, 201, 191]):
        q = dict(price=price, currency='USD', market_time=validation.market_time(start+i))
        monkeypatch.setattr(portfolio, 'load_quotes', lambda symbols: {'AAPL': (q, False)})
        portfolio.check_alerts(automatic=True)
    path = '/api/alerts/' + ident + '/history'
    assert [e['price'] for e in client.get(path, headers=H).json()['items']] == [191, 190]
    alert = db.records(db.alerts)[0]
    with db.engine.begin() as conn:
        for i in range(52):
            portfolio.record_trigger(conn, alert, q, i)
    assert len(db.records(db.alert_events)) == 50
    assert client.get(path, headers=H).json()['items'][-1]['triggered_at'] == 4
    assert client.post('/api/data/delete', headers=H, json=dict(scope='alerts', confirmation='SUPPRIMER')).is_success
    assert not db.records(db.alert_events)
