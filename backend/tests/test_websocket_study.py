"""Le prototype reste hors de l'application et ne touche aucun cache réel."""
import asyncio
import importlib.util
from pathlib import Path

import pytest

path = Path(__file__).resolve().parents[2] / "scripts" / "bench_websocket.py"
spec = importlib.util.spec_from_file_location("bench_websocket", path)
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)


@pytest.mark.parametrize("changes", [
    {"symbol": "HORS_LISTE"}, {"price": 0}, {"price": -1}, {"price": float("nan")},
    {"price": float("inf")}, {"price": True}, {"timestamp": None}, {"timestamp": 11001},
    {"timestamp": 10000}, {"timestamp": 9999},
])
def test_bad_tick_does_not_replace_latest(changes):
    latest = {"AAA": 10000}
    tick = dict(symbol="AAA", timestamp=10500, price=101)
    assert not bench.accept({**tick, **changes}, latest, 11000)
    assert latest == {"AAA": 10000}
    assert bench.accept(tick, latest, 11000)


def test_old_even_after_disconnect():
    latest = {}
    tick = dict(symbol="BBB", timestamp=10000, price=102)
    assert not bench.accept(tick, latest, 16000)
    assert not latest


def test_two_readers_share_one_stream():
    result = asyncio.run(asyncio.wait_for(bench.measure(3, 5, 2), 10))
    assert result["ticks"] == 30
    assert result["viewers"] == 2
    assert 0 < result["bytes_per_viewer"] < result["input_bytes"]
