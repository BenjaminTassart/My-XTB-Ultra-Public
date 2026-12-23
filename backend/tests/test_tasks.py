"""Jetons signés localement et clés de test, sans service externe."""
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app import config, portfolio, screener, tasks
from app.main import app

ALERTS = "/api/tasks/check-alerts"
SHA = "a" * 40


@pytest.fixture(scope="module")
def signing_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def identity(monkeypatch, signing_key):
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", tasks.HOST)
    monkeypatch.setenv("RENDER_GIT_COMMIT", SHA)
    monkeypatch.setattr(config, "CRON_SECRET", "")
    monkeypatch.setattr(config, "ACCESS_CODE", "private-test")
    public = jwt.algorithms.RSAAlgorithm.to_jwk(signing_key.public_key(), as_dict=True)
    keys = jwt.PyJWKClient(tasks.ISSUER + "/.well-known/jwks")
    monkeypatch.setattr(keys, "fetch_data", lambda: {"keys": [dict(public, kid="test", alg="RS256")]})
    monkeypatch.setattr(tasks, "KEYS", keys)

    def issue(path=ALERTS, key=signing_key, **changes):
        now = int(time.time())
        claims = {
            "iss": tasks.ISSUER, "aud": f"https://{tasks.HOST}{path}",
            "iat": now, "nbf": now - 1, "exp": now + 300,
            "sub": f"repo:{tasks.REPO}:ref:{tasks.REF}", "sha": SHA, "ref": tasks.REF,
            "repository": tasks.REPO, "repository_id": "1440292021", "repository_owner_id": "189707154",
            "workflow_ref": tasks.WORKFLOW, "event_name": "schedule",
        }
        token = jwt.encode({**claims, **changes}, key, algorithm="RS256", headers={"kid": "test"})
        return {"Authorization": f"Bearer {token}"}

    return issue


@pytest.mark.parametrize("path,module,handler,event", [
    (ALERTS, portfolio, "check_alerts", "schedule"),
    ("/api/tasks/valuation", portfolio, "daily_snapshot", "workflow_dispatch"),
    ("/api/tasks/refresh-screener", screener, "refresh", "push"),
])
def test_scope_and_automatic_flag(monkeypatch, identity, path, module, handler, event):
    monkeypatch.setattr(module, handler, lambda *, automatic: {"automatic": automatic})
    client = TestClient(app)
    assert client.post(path, headers=identity(path, event_name=event)).json() == {"automatic": True}
    assert client.post(path, headers=identity("/api/other")).status_code == 403
    assert client.post(path).status_code == 403
    assert client.get("/api/auth/check", headers=identity(path)).status_code == 401


@pytest.mark.parametrize("change", [
    {"iss": "https://example.org"}, {"exp": 1}, {"exp": None}, {"nbf": 4102444800},
    {"aud": [f"https://{tasks.HOST}{ALERTS}", "another"]}, {"sha": "b" * 40},
    {"repository_id": "0"}, {"repository_owner_id": "0"}, {"repository": "fork/project"},
    {"workflow_ref": "another"}, {"job_workflow_ref": "another"},
    {"ref": "refs/heads/topic"}, {"event_name": "pull_request_target"},
])
def test_reject_other_identities(identity, change):
    assert TestClient(app).post(ALERTS, headers=identity(**change)).status_code == 403


def test_reject_other_service_and_key(monkeypatch, identity):
    client = TestClient(app)
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    assert client.post(ALERTS, headers=identity(key=other_key)).status_code == 403
    assert client.post(ALERTS, headers={"Authorization": "Bearer invalid"}).status_code == 403
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", "other.onrender.com")
    assert client.post(ALERTS, headers=identity()).status_code == 403
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", tasks.HOST)
    monkeypatch.delenv("RENDER_GIT_COMMIT")
    assert client.post(ALERTS, headers=identity()).status_code == 403


def test_jwks_outage_denies_token_and_preserves_existing_scheduler(monkeypatch, identity):
    def offline():
        raise jwt.PyJWKClientError("offline")

    monkeypatch.setattr(tasks.KEYS, "fetch_data", offline)
    monkeypatch.setattr(config, "CRON_SECRET", "test-secret")
    monkeypatch.setattr(portfolio, "check_alerts", lambda *, automatic: {"automatic": automatic})
    client = TestClient(app)
    assert client.post(ALERTS, headers=identity()).status_code == 403
    assert client.post(ALERTS, headers={"X-Cron-Secret": "test-secret"}).json() == {"automatic": True}
