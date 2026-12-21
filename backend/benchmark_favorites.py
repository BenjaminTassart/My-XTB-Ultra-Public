"""Mesure locale reproductible sur SQLite temporaire, sans accès aux fournisseurs."""
import os
import statistics
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch


def run():
    with tempfile.TemporaryDirectory() as directory:
        os.environ.update(DATABASE_URL='sqlite:///' + str(Path(directory) / 'bench.db'),
                          FMP_API_KEY='fake', FMP_DAILY_LIMIT='250', TWELVEDATA_API_KEY='')
        from app import db, main, providers, service

        db.init()
        symbols = ['AAPL', 'MSFT', 'NVDA', 'TSLA', 'META', 'IBM', 'ORCL', 'AMZN']
        for symbol in symbols:
            db.add_favorite(symbol)

        lock = threading.Lock()
        calls = 0

        class Response:
            status_code = 200

            def __init__(self, symbol):
                self.symbol = symbol

            def json(self):
                return [dict(symbol=self.symbol, price=10, timestamp=time.time(), currency='USD')]

        def get(url, params, **kwargs):
            nonlocal calls
            with lock:
                calls += 1
            time.sleep(.075)
            return Response(params['symbol'])

        def sequential():
            return {'items': [service.summary(s) for s in db.list_favorites()]}

        with patch.object(providers.requests, 'get', get):
            for method in (sequential, main.get_favorites):
                cold, warm = [], []
                for _ in range(3):
                    with db.engine.begin() as conn:
                        conn.execute(db.cache.delete())
                    for samples, expected in ((cold, 16), (warm, 0)):
                        calls = 0
                        start = time.perf_counter()
                        items = method()['items']
                        samples.append(time.perf_counter() - start)
                        assert [i['symbol'] for i in items] == symbols
                        assert calls == expected and not any('error' in i for i in items)
                print(method.__name__, 'médianes en ms (16 appels, puis 0)',
                      *(round(statistics.median(x) * 1000, 1) for x in (cold, warm)))
        db.engine.dispose()


if __name__ == '__main__':
    run()
