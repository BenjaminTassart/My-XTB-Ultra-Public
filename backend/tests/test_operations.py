import logging

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app import cache, config, db
from app.errors import ProviderError
from app.main import app


def test_health_checks_database(monkeypatch, caplog):
    client = TestClient(app)
    assert client.get("/api/health").json() == {"ok": True}

    def unavailable():
        raise OperationalError("SELECT 1", {}, Exception("private-db-value"))

    monkeypatch.setattr(db.engine, "connect", unavailable)
    response = client.get("/api/health")
    assert response.status_code == 503
    assert response.json() == {"ok": False}
    assert "database_unavailable" in caplog.text
    assert "private-db-value" not in caplog.text


def test_operation_logs_exclude_secrets(monkeypatch, caplog):
    monkeypatch.setattr(config, "ACCESS_CODE", "expected-code")
    monkeypatch.setattr(config, "CRON_SECRET", "expected-cron")
    caplog.set_level(logging.INFO, logger="uvicorn.error.xtb")
    client = TestClient(app, client=("192.0.2.77", 1234))
    assert client.post("/api/auth/login", json={"code": "private-login"}).status_code == 401
    assert client.post("/api/tasks/check-alerts", headers={"X-Cron-Secret": "private-cron"}).status_code == 403
    monkeypatch.setattr(db, "cache_get", lambda key: ('{"ok": true}', 0))

    def fail():
        raise ProviderError("reseau", "test", "private-provider-key")

    assert cache.cached("private-cache-key", 1, fail) == ({"ok": True}, True)
    for event in ("access_denied", "scheduled_task=alerts status=403", "provider_cache_fallback"):
        assert event in caplog.text
    assert "private-" not in caplog.text
    assert "expected-" not in caplog.text


def test_task_status_and_busy(monkeypatch):
    from app import operations
    values = {}
    monkeypatch.setattr(db, "cache_set", lambda k, v: values.update({k: (v, 123)}))
    monkeypatch.setattr(db, "cache_get", values.get)
    run = operations.track("alerts")(lambda result: result)
    run({"warnings": ["private"]})
    run({"busy": True})
    assert operations.latest()["alerts"] == {"at": 123, "status": "warning"}
    assert "private" not in repr(values)


def test_extra_symbols_and_margin():
    from app import universe, screener
    assert universe.extend(["AAPL"], "aapl, AMD, amd") == ["AAPL", "AMD"]
    for value, expected in [(None, False), (.1, False), (.11, True), (2, False)]:
        assert screener.matches({"indicators": [{"key": "netMargin", "value": value}]}, "margin") == expected


def test_health_only_exposes_valid_revision(monkeypatch):
    client = TestClient(app)
    for value in ("", "private-value", "0" * 41, "a" * 40):
        monkeypatch.setenv("RENDER_GIT_COMMIT", value)
        response = client.get("/api/health")
        assert response.headers["cache-control"] == "no-store"
        expected = {"ok": True}
        if value == "a" * 40:
            expected["revision"] = value
        assert response.json() == expected
