import asyncio
import json
from datetime import datetime, timezone
from types import SimpleNamespace

import aiohttp
import pytest
from fastapi.testclient import TestClient

from app import access, config, iex, service
from app.main import app

HEADERS = {"Sec-Fetch-Site": "same-origin", "Accept": "text/event-stream"}
URL = "/api/iex/AAPL"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(config, "ACCESS_CODE", "private")
    monkeypatch.setattr(config, "APCA_API_KEY_ID", "test-id")
    monkeypatch.setattr(config, "APCA_API_SECRET_KEY", "test-secret")
    monkeypatch.setattr(config, "ALPACA_PERSONAL_ONLY", True)
    monkeypatch.setattr(access, "_sessions", {})
    monkeypatch.setattr(access, "_failures", {})
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"code": "private"}).status_code == 200
    return c


def test_private_session_and_origin(client, monkeypatch):
    assert TestClient(app).get(URL, headers={**HEADERS, "X-Access-Code": "private"}).status_code == 401
    assert client.get(URL, headers={**HEADERS, "Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert client.get("/api/iex/AI.PA", headers=HEADERS).status_code == 404
    assert client.get("/api/iex/*", headers=HEADERS).status_code == 404
    monkeypatch.setattr(service, "stock", lambda *a, **k: {"currency": "USD"})
    assert client.get("/api/stock/AAPL").json() == {"currency": "USD", "iex_available": True}
    for key in ["APCA_API_KEY_ID", "APCA_API_SECRET_KEY", "ALPACA_PERSONAL_ONLY", "ACCESS_CODE"]:
        with monkeypatch.context() as m:
            m.setattr(config, key, "")
            assert client.get(URL, headers=HEADERS).status_code == 404
            assert client.get("/api/stock/AAPL").json() == {"currency": "USD"}


def test_filter():
    row = dict(T="t", S="AAPL", p=123.5, t="2026-01-05T15:00:00.123456789Z")
    now = datetime(2026, 1, 5, 15, tzinfo=timezone.utc).timestamp()
    assert iex.trade(row, "AAPL", 0, now)["price"] == 123.5
    for patch in [dict(p=0), dict(p=True), dict(p=float("inf")), dict(p="12"),
                  dict(S="MSFT"), dict(t="invalid"), dict(T="q")]:
        assert iex.trade({**row, **patch}, "AAPL", 0, now) is None
    assert iex.trade(row, "AAPL", now + 1, now) is None
    assert iex.trade(row, "AAPL", 0, now + 31) is None
    assert iex.trade(row, "AAPL", 0, now - 5) is None


class FakeSession:
    def __init__(self, packets):
        self.packets = iter(packets)
        self.sent = []
        self.closed = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        self.closed += 1

    def ws_connect(self, url, **kwargs):
        assert url == "wss://stream.data.alpaca.markets/v2/iex"
        return self

    async def send_json(self, data):
        self.sent.append(data)

    async def receive(self, timeout):
        packet = next(self.packets, None)
        if packet is None:
            return SimpleNamespace(type=aiohttp.WSMsgType.CLOSED)
        return SimpleNamespace(type=aiohttp.WSMsgType.TEXT, data=json.dumps(packet))


def test_stream(client, monkeypatch):
    ws = FakeSession([[dict(T="success", msg="connected")], [dict(T="success", msg="authenticated")],
                      [dict(T="subscription", trades=["AAPL"])],
                      [dict(T="t", S="AAPL", p=p, t=f"2026-01-05T15:00:0{i}Z") for i, p in enumerate([99, 101])],
                      [dict(T="error", msg="test-secret")]])
    monkeypatch.setattr(iex, "time", lambda: datetime(2026, 1, 5, 15, 0, 2, tzinfo=timezone.utc).timestamp())
    monkeypatch.setattr(aiohttp, "ClientSession", lambda **kwargs: ws)
    response = client.get(URL, headers=HEADERS)
    assert response.headers["cache-control"] == "no-store"
    assert ws.sent == [{"action": "auth", "key": "test-id", "secret": "test-secret"},
                       {"action": "subscribe", "trades": ["AAPL"]}]
    assert ws.closed == 2 and "test-secret" not in response.text and "test-id" not in response.text
    rows = [json.loads(s[6:]) for s in response.text.splitlines() if s.startswith("data: ")]
    assert [r["state"] for r in rows] == ["waiting", "trade", "refused"]
    assert rows[1]["price"] == 101


def test_busy_and_expiry(client):
    async def check():
        async with iex._slot:
            assert [x async for x in iex.stream("AAPL", None)] == [iex.event("busy")]
        req = SimpleNamespace(cookies=client.cookies)
        access._sessions.clear()
        assert [x async for x in iex.read(FakeSession([]), "AAPL", req)] == [iex.event("expired")]
    asyncio.run(check())
