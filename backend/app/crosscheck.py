"""Seconde observation indépendante, réservée à la fiche titre."""
import json
import time

from . import catalog, config, db, service, twelvedata, validation
from .cache import key_lock
from .errors import ProviderError


def eligible(symbol, stock):
    return bool(config.TWELVEDATA_API_KEY and config.LIMITS['twelvedata'] >= 10
                and catalog.ITEMS.get(symbol, {}).get('place') == 'États-Unis'
                and stock.get('quote_source') == 'fmp' and stock.get('currency') == 'USD'
                and not stock.get('quote_stale') and validation.freshness(stock.get('market_time')) == 'recent')


def _read(key, ttl):
    row = db.cache_get(key)
    if row and 0 <= time.time() - row[1] < ttl:
        try:
            data = json.loads(row[0])
        except (ValueError, TypeError):
            return {}
        if isinstance(data, dict):
            return data
    return {}


def _reference(symbol):
    # Ne jamais déclencher une nouvelle requête FMP depuis cette route.
    q = _read('quote:' + symbol, service.TTL_QUOTE)
    if q.get('symbol') != symbol or (validation.number(q.get('price')) or 0) <= 0:
        return None
    currency = q.get('currency') or _read('profile:' + symbol, service.TTL_PROFILE).get('currency')
    if eligible(symbol, {**q, 'currency': currency, 'quote_source': q.get('source')}):
        return q['market_time']
    return None


def _observation(data, symbol):
    if (data.get('source') != 'twelvedata' or data.get('currency') != 'USD'
            or data.get('symbol') != symbol or (validation.number(data.get('price')) or 0) <= 0):
        return None
    if validation.freshness(data.get('market_time')) != 'recent':
        return {'status': 'timing'}
    return dict(status='ok', source='twelvedata', symbol=symbol, currency='USD',
                price=validation.number(data['price']), market_time=data['market_time'])


def peer(symbol):
    key = 'crosscheck:' + symbol
    with key_lock(key):
        stamp = _reference(symbol)
        if not stamp:
            return {'status': 'unavailable'}
        saved = _read(key, service.TTL_QUOTE)
        if saved.get('reference') == stamp:
            if saved.get('status') in ('timing', 'unavailable', 'quota'):
                return {'status': saved['status']}
            cached = _observation(saved, symbol)
            if cached:
                return cached
        try:
            result = _observation(twelvedata.quote(symbol, comparison=True), symbol)
        except ProviderError as error:
            result = {'status': 'quota' if error.kind == 'quota' else 'unavailable'}
        result = result or {'status': 'unavailable'}
        # Mémoriser aussi les refus pour éviter une rafale en rouvrant la fiche.
        db.cache_set(key, json.dumps({**result, 'reference': stamp}))
        return result
