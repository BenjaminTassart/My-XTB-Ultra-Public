"""Contrôles communs aux réponses réseau et aux valeurs relues en cache."""
import math
import re
import time
from datetime import date, datetime, timedelta, timezone

from .errors import ProviderError


def number(value):
    if isinstance(value, bool):
        return None
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return value if math.isfinite(value) else None


def day(value):
    try:
        parsed = date.fromisoformat(value)
        return parsed if parsed.isoformat() == value else None
    except (TypeError, ValueError):
        return None


def today():
    return datetime.now(timezone.utc).date()


def market_time(timestamp=None, trading_day=None):
    if timestamp is not None:
        ts = number(timestamp)
        if ts is None or ts <= 0 or ts > time.time():
            return None
        return datetime.fromtimestamp(ts, timezone.utc).isoformat()
    d = day(trading_day)
    return d.isoformat() if d and d <= today() else None


def freshness(value):
    # Une date sans heure ne prouve jamais une cotation intrajournalière.
    if not isinstance(value, str):
        return 'unknown'
    if len(value) == 10:
        d = day(value)
        if not d or d > today():
            return 'unknown'
        return 'daily' if d == today() else 'old'
    try:
        stamp = datetime.fromisoformat(value)
        if stamp.tzinfo is None:
            return 'unknown'
        age = time.time() - stamp.timestamp()
    except (ValueError, OverflowError, OSError):
        return 'unknown'
    return 'unknown' if age < 0 else 'recent' if age <= 1800 else 'old'


def check_quote(data, symbol):
    if not isinstance(data, dict):
        raise ProviderError('reseau', None, 'Réponse de cotation invalide.')
    price = number(data.get('price'))
    currency = data.get('currency')
    if (data.get('symbol') != symbol or price is None or price <= 0
            or (currency is not None and not re.fullmatch('[A-Z]{3}', str(currency)))):
        raise ProviderError('reseau', data.get('source'), 'Symbole, devise ou cours invalide.')
    data['price'] = price
    for key in ('change', 'changePercent', 'volume', 'marketCap', 'dayLow', 'dayHigh', 'yearLow', 'yearHigh'):
        data[key] = number(data.get(key))
        value = data[key]
        if value is None or key in ('change', 'changePercent'):
            continue
        if value < 0 or (value == 0 and key != 'volume'):
            data[key] = None
    if data['changePercent'] is not None and data['changePercent'] <= -100:
        data['changePercent'] = None
    if data['change'] is not None and data['change'] >= price:
        data['change'] = None
    for prefix in ('day', 'year'):
        low, high = prefix + 'Low', prefix + 'High'
        if data[low] and data[high] and data[low] > data[high]:
            data[low] = data[high] = None
    return data


def check_fx(data, frm, to):
    if not isinstance(data, dict):
        raise ProviderError('reseau', 'fx', 'Réponse de change invalide.')
    rate = number(data.get('rate'))
    d = day(data.get('date'))
    if (rate is None or rate <= 0 or not d or d > today()
            or data.get('from') != frm or data.get('to') != to):
        raise ProviderError('reseau', 'fx', 'Taux, date ou devises invalides.')
    return {**data, 'rate': rate}


def fx_expired(data):
    # Dernier jour ouvré écoulé, avec tolérance pour le week-end.
    previous = today() - timedelta(days=1)
    while previous.weekday() >= 5:
        previous -= timedelta(days=1)
    return day(data['date']) < previous


def history(points, provider):
    if not isinstance(points, (list, tuple)):
        raise ProviderError('reseau', provider, 'Historique invalide.')
    valid = {}
    for row in points:
        if not isinstance(row, (tuple, list)) or len(row) != 6:
            continue
        d = day(row[0])
        o, h, l, c, volume = map(number, row[1:])
        if (not d or d > today() or None in (o, h, l, c)
                or not 0 < l <= min(o, c) <= max(o, c) <= h):
            continue
        point = [d.isoformat(), o, h, l, c, volume if volume is not None and volume >= 0 else None]
        if d in valid:
            if valid[d][:5] != point[:5]:
                raise ProviderError('reseau', provider, 'Cours contradictoires pour une même séance.')
            if valid[d][5] != point[5]:
                point[5] = None
        valid[d] = point
    if not valid:
        raise ProviderError('reseau', provider, 'Aucune séance valide dans cet historique.')
    return [valid[d] for d in sorted(valid)]
