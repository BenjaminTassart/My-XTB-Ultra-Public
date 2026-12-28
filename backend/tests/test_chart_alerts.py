from test_api import calls, client, fake_http, H
from app import db


def alert(client, **options):
    body = dict(symbol='AAPL', currency='USD', threshold=210, direction='above', recurring=False)
    body.update(options)
    ident = client.post('/api/alerts', headers=H, json=body).json()['id']
    return '/api/alerts/' + ident + '/threshold', dict(body, previous=body['threshold'], threshold=180)


def test_move_preserves_observation_and_never_triggers(client):
    path, body = alert(client, recurring=True)
    client.post('/api/alerts/check', headers=H)
    before = db.records(db.alerts)[0]
    assert before['observed_at'] is not None
    count = len(calls)
    assert client.patch(path, json=body).status_code == 401
    assert client.patch(path, headers=H, json=body).is_success
    assert db.records(db.alerts) == [dict(before, threshold=180)]
    assert not db.records(db.alert_events) and not db.records(db.deliveries)
    assert len(calls) == count
    assert client.patch(path, headers=H, json=dict(body, threshold=190)).status_code == 409


def test_move_cannot_change_currency_symbol_direction_or_recurrence(client):
    path, body = alert(client)
    for change in [dict(currency='EUR'), dict(symbol='MSFT'), dict(direction='below'), dict(recurring=True)]:
        assert client.patch(path, headers=H, json=dict(body, **change)).status_code == 409
    for value in (0, -5, 1e13):
        assert client.patch(path, headers=H, json=dict(body, threshold=value)).status_code == 422
    assert db.records(db.alerts)[0]['threshold'] == 210


def test_daily_and_triggered_alerts_are_read_only(client):
    path, body = alert(client, daily=True, threshold=3)
    assert client.patch(path, headers=H, json=body).status_code == 422
    assert client.patch(path, headers=H, json=dict(body, daily=False)).status_code == 409
    for recurring in [False, True]:
        path, body = alert(client, threshold=190, recurring=recurring)
        client.post('/api/alerts/check', headers=H)
        before = db.records(db.alert_events)
        assert before
        assert client.patch(path, headers=H, json=body).status_code == 409
        assert db.records(db.alert_events) == before
    assert all(a['triggered_at'] for a in db.records(db.alerts) if not a['daily'])
