from test_api import client, fake_http, H
from test_ledger import create, BUY, SELL, DIV
from app import service


def test_holding_is_private_scoped_and_never_refreshes_prices(client, monkeypatch):
    first = create(client)
    second = create(client)
    assert client.post('/api/positions', headers=H, json=dict(BUY, symbol='MSFT')).is_success
    assert client.put(f'/api/positions/{first}/portfolio', headers=H, json={'name': 'PEA'}).is_success
    for ident, quantity in ((first, 4), (second, 10)):
        assert client.post(f'/api/positions/{ident}/movements', headers=H,
                           json=dict(SELL, quantity=quantity)).is_success
    assert client.post(f'/api/positions/{first}/movements', headers=H, json=DIV).is_success
    ids = {}
    for symbol in ['AAPL', 'MSFT']:
        ids[symbol] = client.post('/api/alerts', headers=H, json=dict(
            symbol=symbol, daily=True, recurring=True, threshold=3, direction='below')).json()['id']

    def unexpected(*args):
        raise AssertionError("Une fiche ne doit pas revaloriser le portefeuille.")

    monkeypatch.setattr(service, 'get_quote', unexpected)
    monkeypatch.setattr(service, 'get_fx', unexpected)
    url = '/api/portfolio/holding/'
    assert client.get(url + 'AAPL').status_code == 401
    assert client.get(url + 'A%20B', headers=H).status_code == 400
    assert client.get(url + 'aapl', headers=H).json() == {
        'symbol': 'AAPL', 'lots': [{'portfolio': 'PEA', 'quantity': 6}],
        'markers': [dict(day=BUY['purchase_date'], kind='BUY')] * 2 +
                   [dict(day=SELL['day'], kind='SELL')] * 2 + [dict(day=DIV['day'], kind='DIVIDEND')],
        'alerts': [dict(id=ids['AAPL'], threshold=3, direction='below', daily=True, recurring=True,
                        currency='USD', triggered_at=None)]}
    assert client.get(url + 'MC.PA', headers=H).json() == {
        'symbol': 'MC.PA', 'lots': [], 'alerts': [], 'markers': []}
