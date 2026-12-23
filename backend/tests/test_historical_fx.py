import pytest
from test_api import H, Resp, client, fake_http
from app import providers

URL = '/api/fx?from=USD&to=EUR&day='


def test_historical_fx_cache(client, monkeypatch):
    calls = []

    def get(url, **kwargs):
        calls.append(url)
        return Resp(200, dict(base='USD', date='2025-01-03', rates={'EUR': 0.94}))

    monkeypatch.setattr(providers.requests, 'get', get)
    assert client.get(URL + '2025-01-05').status_code == 401
    for _ in range(2):
        result = client.get(URL + '2025-01-05', headers=H).json()
        assert result['rate'] == 0.94 and result['date'] == '2025-01-03'
    assert len(calls) == 1 and calls[0].endswith('/v1/2025-01-05')


@pytest.mark.parametrize('day', ['2025-01-06', '2024-12-01'])
def test_bad_fx_day(client, monkeypatch, day):
    monkeypatch.setattr(providers.requests, 'get', lambda *args, **kwargs:
                        Resp(200, dict(base='USD', date=day, rates={'EUR': 0.9})))
    assert client.get(URL + '2025-01-05', headers=H).status_code >= 400
    assert client.get(URL + '2999-01-01', headers=H).status_code == 422


def test_snapshot_detects_retroactive_edits(client, monkeypatch):
    from app import db
    day = '2025-01-03'
    monkeypatch.setattr(db, 'today', lambda: day)
    base = dict(kind='OPEN', currency='EUR', day=day, amount='100')
    path = '/api/valuations'

    def verified():
        return client.get(path, headers=H).json()['items'][0]['verified']

    assert client.post('/api/cash', json=base, headers=H).status_code == 200
    assert client.post(path, headers=H).status_code == 200
    assert verified() is True
    monkeypatch.setattr(db, 'today', lambda: '2025-01-04')
    client.post('/api/cash', headers=H, json={**base, 'kind': 'DEPOSIT', 'day': '2025-01-04'})
    assert verified() is True
    event = client.post('/api/cash', headers=H, json={**base, 'kind': 'DEPOSIT'}).json()
    assert verified() is False
    client.delete('/api/cash/' + event['id'], headers=H)
    assert verified() is True
