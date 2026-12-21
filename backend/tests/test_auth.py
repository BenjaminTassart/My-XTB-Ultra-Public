import pytest
from fastapi.testclient import TestClient

from app import access, config
from app.main import app


@pytest.fixture
def clock(monkeypatch):
    now = [0]
    monkeypatch.setattr(config, "ACCESS_CODE", "correct")
    monkeypatch.setattr(access, "monotonic", lambda: now[0])
    access._failures.clear()
    yield now
    access._failures.clear()


def test_shared_limit_and_expiry(clock):
    client = TestClient(app)
    path = "/api/auth/check"
    valid = {"X-Access-Code": "correct"}
    for _ in range(7):
        assert client.get(path).status_code == 401
    for i, delay in enumerate([0, 1, 2, 4, 900]):
        response = client.get(path if i % 2 else "/api/favorites", headers={
            "X-Access-Code": "wrong", "X-Forwarded-For": f"192.0.2.{i}",
        })
        if delay:
            assert response.status_code == 429
            assert int(response.headers["Retry-After"]) == delay
            assert client.get(path, headers=valid).status_code == 429
        else:
            assert response.status_code == 401
        clock[0] += delay
    other = TestClient(app, client=("192.0.2.10", 1234))
    clock[0] -= 1
    assert other.get(path, headers=valid).status_code == 200
    assert client.get(path, headers=valid).status_code == 429
    clock[0] += 1
    assert client.get(path, headers=valid).status_code == 200


def test_success_resets_failures(clock):
    client = TestClient(app)
    for code, status in [("bad", 401), ("correct", 200), ("bad", 401)]:
        assert client.get("/api/auth/check", headers={"X-Access-Code": code}).status_code == status


def test_non_ascii_header(clock, monkeypatch):
    monkeypatch.setattr(config, "ACCESS_CODE", "été")
    client = TestClient(app)
    for value, expected in [(b"\xe9", 401), ("été".encode(), 200)]:
        assert client.get("/api/auth/check", headers={b"x-access-code": value}).status_code == expected


@pytest.mark.parametrize("code", ["", "a" * 15])
def test_production_requires_code(monkeypatch, code):
    monkeypatch.setattr(config, "STATIC_DIR", "/app/static")
    monkeypatch.setattr(config, "ACCESS_CODE", code)
    with pytest.raises(RuntimeError, match="ACCESS_CODE"), TestClient(app):
        pass


def test_local_without_code(monkeypatch):
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.setattr(config, "STATIC_DIR", "")
    monkeypatch.setattr(config, "ACCESS_CODE", "")
    with TestClient(app) as client:
        assert client.get("/api/auth/check").json()["protected"] is False
