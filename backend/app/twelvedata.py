"""Secours de cours américains, un crédit par symbole, sans données inventées."""
import json
import math
import threading
import time
from datetime import date, datetime, timezone

import requests
from . import network

from . import runtime

from . import config, db, quota, validation
from .errors import ProviderError

_lock = threading.Lock()


def _get(path, symbol, *, comparison=False, **params):
    provider = 'twelvedata'
    if not config.TWELVEDATA_API_KEY:
        raise ProviderError('config', provider, 'Clé Twelve Data absente du serveur.')
    # Fenêtre glissante persistante ; verrou adapté au serveur à un processus.
    with _lock:
        quota.check(provider)
        now = time.time()
        row = db.cache_get('twelvedata:recent-calls')
        recent = [t for t in json.loads(row[0]) if t > now - 60] if row else []
        if len(recent) >= 8:
            raise ProviderError('quota', provider,
                                'Twelve Data : limite locale de 8 appels par minute. Réessaie dans une minute.')
        if comparison:
            limit = config.LIMITS[provider]
            # Sous le même verrou que le secours. Réserver quatre places par minute
            # et la dernière tranche de 10 % du budget journalier aux usages normaux.
            if (len(recent) >= 4 or db.usage_get(provider) >= limit * 9 // 10
                    or not db.increment('crosscheck', limit=limit // 10)):
                raise ProviderError('quota', provider, 'Budget de comparaison atteint.')
        quota.hit(provider)
        db.cache_set('twelvedata:recent-calls', json.dumps(recent + [now]))
    try:
        response = runtime.request(provider, network.get, 'https://api.twelvedata.com/' + path, metered=True, params={
            **params,
            'symbol': symbol, 'country': 'United States', 'apikey': config.TWELVEDATA_API_KEY,
        }, timeout=5 if comparison else 15)
    except requests.RequestException as e:
        raise ProviderError('reseau', provider, 'Twelve Data ne répond pas.') from e
    try:
        data = response.json()
    except ValueError:
        data = {}
    code = response.status_code
    if isinstance(data, dict) and data.get('status') == 'error' and code < 400:
        try:
            code = int(data.get('code', 500))
        except (TypeError, ValueError):
            code = 500
    if code == 429:
        # Ne jamais exposer le message brut : il peut contenir la clé.
        msg = str(data.get('message', '')).lower() if isinstance(data, dict) else ''
        daily = any(word in msg for word in ('daily', 'per day', 'a day'))
        quota.exhaust(provider, 'Twelve Data signale une limite quotidienne.' if daily
                      else 'Twelve Data signale une limite temporaire.', retry_seconds=None if daily else 60)
        raise ProviderError('quota', provider, quota.message(provider))
    if code == 401:
        raise ProviderError('config', provider, 'Clé Twelve Data refusée par le fournisseur.')
    if code in (402, 403):
        raise ProviderError('payant', provider, 'Twelve Data : ce cours n’est pas inclus dans ton offre.')
    if code == 404:
        raise ProviderError('inconnu', provider, 'Titre introuvable chez Twelve Data.')
    if code >= 400 or not isinstance(data, dict):
        raise ProviderError('reseau', provider, 'Réponse de Twelve Data indisponible ou illisible.')

    return data


def num(value):
    try:
        result = float(value) if not isinstance(value, bool) else math.nan
        return result if math.isfinite(result) else None
    except (ValueError, TypeError):
        return None


def quote(symbol, *, comparison=False):
    provider = 'twelvedata'
    data = _get('quote', symbol, comparison=comparison)

    price = num(data.get('close'))
    if data.get('symbol') != symbol or data.get('currency') != 'USD' or price is None or price <= 0:
        raise ProviderError('reseau', provider, 'Twelve Data n’a pas fourni de cours américain valide pour ce symbole.')
    year = data.get('fifty_two_week') or {}
    if not isinstance(year, dict):
        year = {}
    return validation.check_quote({'source': provider, 'currency': 'USD', 'price': price, 'symbol': symbol,
            'market_time': validation.market_time(data.get('timestamp'), data.get('datetime')),
            'name': data.get('name'), 'exchange': data.get('exchange'),
            'change': num(data.get('change')), 'changePercent': num(data.get('percent_change')),
            'dayLow': num(data.get('low')), 'dayHigh': num(data.get('high')),
            'yearLow': num(year.get('low')), 'yearHigh': num(year.get('high')),
            'volume': num(data.get('volume')), 'marketCap': None}, symbol)


def history(symbol):
    today = datetime.now(timezone.utc).date()
    start = today.replace(year=today.year - 5, day=28 if today.month == 2 and today.day == 29 else today.day)
    data = _get('time_series', symbol, interval='1day', outputsize=1500,
                start_date=start.isoformat(), end_date=today.isoformat(), adjust='splits')
    meta = data.get('meta')
    values = data.get('values')
    if (not isinstance(meta, dict) or meta.get('symbol') != symbol or meta.get('currency') != 'USD'
            or meta.get('interval') != '1day' or not isinstance(values, list)):
        raise ProviderError('reseau', 'twelvedata', 'Historique Twelve Data invalide pour ce symbole.')
    points = []
    for row in values:
        if not isinstance(row, dict):
            continue
        try:
            day = date.fromisoformat(row.get('datetime', ''))
        except (ValueError, TypeError):
            continue
        if not start <= day <= today:
            continue
        points.append([day.isoformat(), *(row.get(k) for k in ('open', 'high', 'low', 'close', 'volume'))])
    return validation.history(points, 'twelvedata')
