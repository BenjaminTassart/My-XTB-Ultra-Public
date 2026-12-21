"""Cache en base : evite de gaspiller le quota et sert de secours quand l'API est indisponible."""
import json
import time
import threading

from . import db, runtime
from .errors import ProviderError


# Nombre borné de verrous pour les appels concurrents du serveur mono-processus.
_locks = [threading.RLock() for _ in range(128)]


def cached(key, ttl_seconds, fetch, accept=None):
    with _locks[hash(key) % len(_locks)]:
        return _cached(key, ttl_seconds, fetch, accept)


def _cached(key, ttl_seconds, fetch, accept):
    """Renvoie (donnees, perimees). Si l'API echoue (quota/reseau), on ressert l'ancien cache."""
    row = db.cache_get(key)
    if row:
        try:
            previous = json.loads(row[0])
        except (ValueError, TypeError):
            row = None
        else:
            if accept and not accept(previous):
                row = None
    if row and 0 <= time.time() - row[1] < ttl_seconds:
        runtime.cache_event('hit')
        return previous, False
    runtime.cache_event('miss')
    try:
        data = fetch()
    except ProviderError as e:
        if row and e.kind in ("quota", "reseau"):
            runtime.cache_event('stale')
            return previous, True
        raise
    db.cache_set(key, json.dumps(data))
    return data, False
