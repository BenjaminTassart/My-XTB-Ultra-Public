import json
import pytest

from test_api import H, client, db, fake_http
from app import channels

URL = "https://discord.com/api/webhooks/123456789012345678/" + "secret" * 10
BASE = "/api/channels"


@pytest.fixture
def sends(monkeypatch):
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", URL)
    monkeypatch.setenv("NTFY_TOPIC", "secret-topic")
    monkeypatch.setenv("NTFY_TOKEN", "secret-token")
    calls = []

    class Connection:
        def __init__(self, host, timeout):
            assert timeout == 3
            self.host = host

        def request(self, method, path, body, headers):
            calls.append((self.host, method, path, json.loads(body), headers))

        def getresponse(self):
            return self

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        status = 200

        def getheader(self, key, default):
            return default

        def close(self):
            pass

    monkeypatch.setattr(channels, "HTTPSConnection", Connection)
    return calls


def configure(client, name="discord", enabled=True, details=False):
    return client.put(BASE + "/" + name, headers=H, json=dict(enabled=enabled, details=details))


def trigger(client):
    body = dict(symbol="AAPL", threshold=200, direction="above", currency="USD")
    assert client.post("/api/alerts", headers=H, json=body).is_success
    result = client.post("/api/alerts/check", headers=H).json()
    assert result["triggered"] == 1
    return result


def unpause(name="discord"):
    state = channels.load(name)[1]
    state["after"] = 0
    db.cache_set("channel:" + name, json.dumps(state))


def test_opt_in_and_test(client, sends, monkeypatch):
    assert client.get(BASE).status_code == 401
    assert client.post(BASE + "/discord/test").status_code == 401
    assert client.put(BASE + "/discord", json={"enabled": True}).status_code == 401
    assert "secret" not in client.get(BASE, headers=H).text
    assert client.post(BASE + "/discord/test", headers=H).status_code == 409
    trigger(client)
    assert configure(client).is_success
    client.post("/api/alerts/check", headers=H)
    assert not sends
    assert client.post(BASE + "/discord/test", headers=H).json()["last"]["ok"]
    assert client.post(BASE + "/discord/test", headers=H).status_code == 429
    assert len(sends) == 1 and "AAPL" not in sends[0][3]["content"]
    assert not configure(client, enabled=False).json()["enabled"]
    assert client.post(BASE + "/discord/test", headers=H).status_code == 409
    configure(client)
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", URL + "new")
    assert not client.get(BASE, headers=H).json()["discord"]["enabled"]


@pytest.mark.parametrize("url", [URL + "?x", URL + "/..", URL.replace("discord.com", "discord.com@localhost"),
                                 URL.replace("https:", "http:"), URL.replace("discord.com", "127.0.0.1")])
def test_invalid_destination(client, sends, monkeypatch, url):
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", url)
    monkeypatch.setenv("NTFY_TOPIC", "a/b")
    assert configure(client).status_code == configure(client, "ntfy").status_code == 409
    assert not sends


def test_private_by_default_and_once(client, sends):
    configure(client)
    configure(client, "ntfy", details=True)
    trigger(client)
    discord, ntfy = sends
    assert discord[:3] == ("discord.com", "POST", URL.removeprefix("https://discord.com") + "?wait=true")
    assert discord[3]["allowed_mentions"] == {"parse": []}
    assert "AAPL" not in discord[3]["content"] and "200" not in discord[3]["content"]
    assert ntfy[:3] == ("ntfy.sh", "POST", "/")
    assert ntfy[4]["Authorization"] == "Bearer secret-token"
    assert "AAPL" in ntfy[3]["message"] and "200.5" in ntfy[3]["message"]
    for name in channels.locks:
        unpause(name)
        assert channels.load(name)[1]["cursor"][1] == db.records(db.alert_events)[0]["id"]
        assert "secret" not in db.cache_get("channel:" + name)[0]
    client.post("/api/alerts/check", headers=H)
    assert len(sends) == 2


@pytest.mark.parametrize("code,attempts", [(429, 2), (503, 2), (302, 1), (400, 1), (0, 1)])
def test_isolated_failures(client, sends, monkeypatch, caplog, code, attempts):
    def post(name, target, message):
        sends.append(name)
        if name == "ntfy":
            return 200, 0
        if not code:
            raise TimeoutError(URL)
        return code, 120

    monkeypatch.setattr(channels, "post", post)
    configure(client)
    configure(client, "ntfy")
    result = trigger(client)
    assert result["warnings"] and "secret" not in str(result)
    assert sends == ["discord", "ntfy"]
    assert channels.load("ntfy")[1]["last"]["ok"]
    assert not channels.load("discord")[1]["last"]["ok"]
    client.post("/api/alerts/check", headers=H)
    assert len(sends) == 2
    for _ in range(3):
        unpause()
        client.post("/api/alerts/check", headers=H)
    assert sends.count("discord") == attempts
    assert "secret" not in client.get(BASE, headers=H).text + caplog.text


def test_export_and_erasure(client, sends):
    configure(client, details=True)
    trigger(client)
    exported = client.get("/api/data/export", headers=H)
    assert exported.is_success and "secret" not in exported.text
    assert client.post("/api/data/delete", headers=H,
                       json={"scope": "personal", "confirmation": "SUPPRIMER"}).is_success
    assert db.cache_get("channel:discord") is None
    assert not client.get(BASE, headers=H).json()["discord"]["enabled"]


def test_disabling_discards_deferred_events(client, sends):
    configure(client)
    client.post(BASE + "/discord/test", headers=H)
    trigger(client)
    configure(client, enabled=False)
    configure(client)
    unpause()
    client.post("/api/alerts/check", headers=H)
    assert len(sends) == 1
