"""Cache en base : evite de gaspiller le quota et sert de secours quand l'API est indisponible."""
import json
import logging
import time
import threading
from weakref import WeakValueDictionary

from . import db, runtime
from .errors import ProviderError


# Les verrous sont libérés dès que le dernier utilisateur quitte la section.
_locks = WeakValueDictionary()
_registry = threading.Lock()


def key_lock(key):
    with _registry:
        lock = _locks.get(key)
        if lock is None:
            lock = threading.RLock()
            _locks[key] = lock
        return lock


def cached(key, ttl_seconds, fetch, accept=None, *, fetched_after=None):
    with key_lock(key):
        return _cached(key, ttl_seconds, fetch, accept, fetched_after)


def _cached(key, ttl_seconds, fetch, accept, fetched_after):
    """Renvoie (donnees, perimees). Si l'API echoue (quota/reseau), on ressert l'ancien cache."""
    row = db.cache_get(key)
    if row and fetched_after is not None and row[1] < fetched_after:
        row = None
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
            logging.getLogger("uvicorn.error.xtb").warning("provider_cache_fallback kind=%s", e.kind)
            runtime.cache_event('stale')
            return previous, True
        raise
    db.cache_set(key, json.dumps(data))
    return data, False
