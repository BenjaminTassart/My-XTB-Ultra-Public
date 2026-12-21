"""Concurrence bornée et statistiques agrégées du processus, sans URL ni symbole."""
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix='market')
_limits = {name: threading.BoundedSemaphore(n) for name, n in {
    'fmp': 4, 'alphavantage': 1, 'twelvedata': 2, 'fx': 2,
    'news': 3, 'gemini': 1, 'sec': 1,
}.items()}
_lock = threading.Lock()
_stats = {name: Counter() for name in _limits}
_cache = Counter()


def batch(function, items):
    """Réservé aux traitements de premier niveau, sans sous-lot imbriqué."""
    items = list(items)
    if len(items) <= 1:
        return list(map(function, items))
    return list(_pool.map(function, items))


def request(provider, send, *args, **kwargs):
    with _limits[provider]:
        start = time.monotonic()
        failed = True
        try:
            response = send(*args, **kwargs)
            failed = response.status_code >= 400
            return response
        finally:
            elapsed = time.monotonic() - start
            with _lock:
                _stats[provider].update(calls=1, errors=int(failed), seconds=elapsed)


def cache_event(kind):
    with _lock:
        _cache[kind] += 1


def snapshot():
    with _lock:
        return {'cache': dict(_cache), 'providers': {
            name: {'calls': s['calls'], 'errors': s['errors'],
                   'mean_ms': round(s['seconds'] * 1000 / s['calls']) if s['calls'] else None}
            for name, s in _stats.items()}}
