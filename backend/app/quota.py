"""Compteur local séparé des refus de quota signalés par les fournisseurs."""
import json
from contextvars import ContextVar
from contextlib import contextmanager
import time
from datetime import datetime, timedelta, timezone

from . import config, db
from .errors import ProviderError

NOMS = {'fmp': 'Financial Modeling Prep', 'alphavantage': 'Alpha Vantage', 'gemini': 'Gemini (limite locale)'}
NOMS['twelvedata'] = 'Twelve Data (secours cours)'


def blocked(provider):
    row = db.cache_get('quota-block:' + provider)
    if not row:
        return False
    info = json.loads(row[0])
    return time.time() < info['until'] if info.get('until') else info.get('day') == db.today()


def message(provider):
    reason = ('Le fournisseur signale une limite d’appels.' if blocked(provider)
              else 'La limite quotidienne configurée dans l’application est atteinte.')
    return (f'{NOMS.get(provider, provider)} : {reason} '
            'Les données en cache restent affichées. Le compteur local repart à zéro à minuit UTC ; '
            'cela ne garantit pas la disponibilité du quota chez le fournisseur.')


def check(provider):
    if blocked(provider) or db.usage_get(provider) >= config.LIMITS[provider]:
        raise ProviderError('quota', provider, message(provider))


_search = ContextVar('search_budget', default=None)


def screening():
    return _search.get() is not None


@contextmanager
def search_budget(reserve, daily_limit=40, remaining=20, *, provider='fmp'):
    budget = {'reserve': reserve, 'calls': 0, 'daily': daily_limit, 'remaining': remaining,
              'provider': provider}
    token = _search.set(budget)
    try:
        yield budget
    finally:
        _search.reset(token)


def hit(provider):
    budget = _search.get()
    if budget and provider != budget['provider']:
        raise ProviderError('quota', provider, 'Fournisseur réservé aux autres usages.')
    limit = config.LIMITS[provider] - (budget['reserve'] if budget else 0)
    if budget and budget['calls'] >= budget['remaining']:
        raise ProviderError('quota', provider, 'Budget du lot de recherche atteint.')
    if blocked(provider) or not db.increment(provider, limit=limit, search_limit=budget['daily'] if budget else None):
        raise ProviderError('quota', provider, message(provider))
    if budget:
        budget['calls'] += 1


def exhaust(provider, reason=None, retry_seconds=None):
    # Un refus ne signifie pas que cette application a effectué tous les appels autorisés.
    db.cache_set('quota-block:' + provider, json.dumps({'day': db.today(), 'reason': reason, 'at': time.time(),
        'until': time.time() + retry_seconds if retry_seconds else None}))


def status():
    tomorrow = datetime.now(timezone.utc).date() + timedelta(days=1)
    reset = datetime.combine(tomorrow, datetime.min.time(), tzinfo=timezone.utc).isoformat()
    out = []
    for provider, limit in config.LIMITS.items():
        used = db.usage_get(provider)
        provider_blocked = blocked(provider)
        row = db.cache_get('quota-block:' + provider)
        info = json.loads(row[0]) if row else {}
        out.append({'provider': provider, 'name': NOMS.get(provider, provider), 'used': used,
                    'limit': limit, 'remaining': max(limit - used, 0),
                    'provider_blocked': provider_blocked, 'reset_at': reset,
                    'last_refusal': info.get('reason'), 'last_refusal_at': info.get('at'),
                    'retry_at': info.get('until'),
                    'exhausted': provider_blocked or used >= limit})
    return out
