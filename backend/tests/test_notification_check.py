"""Notifications d’essai, sans requête réseau ni alerte de marché."""
import base64
import uuid
from types import SimpleNamespace

import pytest

from test_api import calls, client, fake_http, H
from app import db, portfolio

PATH = '/api/push/test'


def subscribe(client, device):
    sub = dict(endpoint='https://fcm.googleapis.com/fcm/send/' + device, keys={
        key: base64.urlsafe_b64encode(b'a' * size).decode().rstrip('=')
        for key, size in [('p256dh', 65), ('auth', 16)]})
    assert client.post('/api/push/subscribe', headers=H, json=sub).is_success
    return dict(subscription=sub, test_id=str(uuid.uuid4()))


@pytest.fixture
def sent(monkeypatch):
    delivered = []
    monkeypatch.setattr(portfolio, 'push_ready', lambda: True)
    monkeypatch.setattr(portfolio, '_recent_tests', {})
    monkeypatch.setattr(portfolio, 'send_notification', lambda *args: delivered.append(args))
    return delivered


def test_trial_only_contacts_matching_device_without_portfolio_effects(client, sent):
    first, second = subscribe(client, 'one'), subscribe(client, 'two')
    before = db.records(db.subscriptions)
    body = {**first, 'title': 'custom', 'body': 'private', 'url': 'https://other.invalid'}
    assert client.post(PATH, json=body).status_code == 401
    result = client.post(PATH, headers=H, json=body)
    assert result.status_code == 202 and result.json() == {'accepted': True}
    assert len(sent) == 1
    device, message = sent[0]
    assert first['subscription']['endpoint'] in device['payload']
    assert message['testId'] == first['test_id'] and message['tag'] == 'xtb-notification-test'
    assert message['title'] != 'custom' and message['body'] != 'private' and 'url' not in message
    assert client.post(PATH, headers=H, json=first).status_code == 429
    assert client.post(PATH, headers=H, json=second).status_code == 202
    assert len(sent) == 2 and not calls and db.records(db.subscriptions) == before
    for table in (db.deliveries, db.alerts, db.alert_events, db.usage):
        assert not db.records(table)


def test_wrong_or_inactive_subscription_cannot_send(client, monkeypatch, sent):
    body = subscribe(client, 'mobile')
    sub = body['subscription']
    assert client.post(PATH, headers=H, json={**body, 'test_id': 'invalid'}).status_code == 422
    wrong = {**sub, 'keys': {**sub['keys'], 'auth': base64.urlsafe_b64encode(b'x'*16).decode()}}
    assert not client.post('/api/push/status', headers=H, json=wrong).json()['subscribed']
    assert client.post(PATH, headers=H, json={**body, 'subscription': wrong}).status_code == 404
    assert client.post('/api/push/unsubscribe', headers=H, json=sub).is_success
    assert client.post(PATH, headers=H, json=body).status_code == 404
    monkeypatch.setattr(portfolio, 'push_ready', lambda: False)
    assert client.post(PATH, headers=H, json=body).status_code == 503
    assert not sent and not calls


@pytest.mark.parametrize('upstream,expected', [(404, 410), (410, 410), (503, 502), (None, 502)])
def test_provider_errors_are_private_and_tests_are_throttled(client, sent, monkeypatch, upstream, expected):
    def fail(*args):
        exc = RuntimeError('private-provider-error')
        if upstream:
            exc.response = SimpleNamespace(status_code=upstream)
        raise exc

    body = subscribe(client, 'mobile')
    monkeypatch.setattr(portfolio, 'send_notification', fail)
    result = client.post(PATH, headers=H, json=body)
    assert result.status_code == expected and 'private-provider-error' not in result.text
    assert client.post(PATH, headers=H, json=body).status_code == 429
    assert len(db.records(db.subscriptions)) == 1 and not calls
