from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
import requests

from app import cache, db, network, results
from app.errors import ProviderError
from test_api import client, fake_http, financial_data, H, Resp


def test_delete_during_generation(client, financial_data, monkeypatch):
    started, release = Event(), Event()
    original = requests.post

    def slow(*args, **kwargs):
        started.set()
        assert release.wait(5)
        return original(*args, **kwargs)

    monkeypatch.setattr(requests, "post", slow)
    with ThreadPoolExecutor(2) as pool:
        future = pool.submit(results.generate, "AAPL", "quarter")
        assert started.wait(5)
        try:
            deletion = pool.submit(client.post, "/api/data/delete", headers=H,
                                   json={"scope": "personal", "confirmation": "SUPPRIMER"})
            assert deletion.result(timeout=3).status_code == 200
        finally:
            release.set()
        with pytest.raises(ProviderError, match="annulé"):
            future.result()
    assert client.get("/api/data/export", headers=H).json()["summaries"] == []


def test_independent_locks_and_parallel_cache_creation(client):
    lock = cache.key_lock(1)
    assert lock is cache.key_lock(1) and lock is not cache.key_lock(129)
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(lambda value: db.cache_set("parallel", str(value)), range(12)))
    assert int(db.cache_get("parallel")[0]) in range(12)


@pytest.mark.parametrize("failure,metered,retry", [
    (503, False, True), (429, False, False), (503, True, False),
    (requests.ConnectTimeout(), True, True), (requests.ReadTimeout(), False, True),
    (requests.ReadTimeout(), True, False),
])
def test_retry_policy(monkeypatch, failure, metered, retry):
    attempts = []

    def get(url):
        attempts.append(url)
        if len(attempts) == 1 and isinstance(failure, Exception):
            raise failure
        return Resp(failure if len(attempts) == 1 else 200, {})

    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setattr(network.time, "sleep", lambda _: None)
    if isinstance(failure, Exception) and not retry:
        with pytest.raises(requests.ReadTimeout):
            network.get("test", metered=metered)
    else:
        assert network.get("test", metered=metered).status_code == (200 if retry else failure)
    assert len(attempts) == 1 + retry
