import pytest

from test_api import H, Resp, client, fake_http
from app import config, db, providers, service
from app.errors import ProviderError


def sample(symbol):
    row = {"1. open": "10", "2. high": "12", "3. low": "9", "4. close": "11", "5. volume": "20"}
    return {"Meta Data": {"2. Symbol": symbol}, "Time Series (Daily)": {
        "2025-01-03": row, "2025-01-02": row, "2025-01-01": {**row, "4. close": "999"},
        "2099-01-01": row,
    }}


@pytest.mark.parametrize("ticker,remote", [("MC.PA", "MC.PAR"), ("TSCO.L", "TSCO.LON"),
                                           ("MBG.DE", "MBG.DEX"), ("SHOP.TO", "SHOP.TRT")])
def test_foreign_history(client, monkeypatch, ticker, remote):
    seen = []

    def fetch(url, params, timeout):
        assert url == providers.AV_BASE and params["symbol"] == remote
        assert params["function"] == "TIME_SERIES_DAILY" and params["outputsize"] == "compact"
        seen.append(remote)
        return Resp(200, sample(remote))

    monkeypatch.setattr(providers.requests, "get", fetch)
    path = "/api/history/" + ticker
    assert client.get(path).status_code == 401
    result = client.get(path, headers=H).json()
    assert result["source"] == "alphavantage" and result["symbol"] == ticker
    assert [row[0] for row in result["points"]] == ["2025-01-02", "2025-01-03"]
    assert client.get(path, headers=H).json() == result
    assert seen == [remote] and db.usage_get("alphavantage") == 1
    with db.engine.begin() as conn:
        conn.execute(db.cache.update().values(fetched_at=0))
    db.usage_set("alphavantage", config.LIMITS["alphavantage"])
    assert client.get(path, headers=H).json()["stale"]
    assert seen == [remote]


@pytest.mark.parametrize("bad", [None, {}, sample("OTHER.PAR"), {"Meta Data": {"2. Symbol": "MC.PAR"}},
                                 {"Meta Data": {"2. Symbol": "MC.PAR"}, "Time Series (Daily)": {}}])
def test_reject_invalid_history(monkeypatch, bad):
    monkeypatch.setattr(providers, "_get", lambda *args: bad)
    with pytest.raises(ProviderError):
        service.get_history("MC.PA")
    assert not db.cache_get("history:alphavantage:MC.PA")


def test_foreign_fmp_rejection_never_uses_us_fallback(monkeypatch):
    monkeypatch.setattr(config, "FMP_COVERS_WORLD", True)
    monkeypatch.setattr(config, "TWELVEDATA_API_KEY", "test-key")
    with pytest.raises(ProviderError) as error:
        service.get_history("MC.PA")
    assert error.value.provider == "fmp"
    assert db.usage_get("twelvedata") == 0
