"""Chiffres consultables dans la recherche sans appel à un fournisseur."""
import json
import math
import time

from sqlalchemy import select

from . import annual_updates, catalog, db, fundamentals, providers, validation
from .errors import ProviderError

RATIOS = ('per', 'pb', 'peg', 'roe', 'netMargin', 'dividendYield')
PRESETS = ('value', 'growth', 'dividend', 'margin')


def finite(value):
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False


def matches_values(values, preset):
    def between(key, low, high):
        v = values.get(key)
        return finite(v) and low < v <= high

    if preset == 'value':
        return between('per', 0, 20) and between('pb', 0, 3)
    if preset == 'growth':
        return between('peg', 0, 2) and between('roe', 0.15, 10)
    if preset == 'margin':
        return between('netMargin', 0.1, 1)
    if preset == 'dividend':
        v = values.get('dividendYield')
        return finite(v) and v >= 0.02
    return True


def matches(data, preset):
    return matches_values({i['key']: i.get('value') for i in data.get('indicators', [])}, preset)


def quote_details(data, symbol):
    """Séparer la date de cotation de celle de la dernière requête."""
    try:
        q = validation.check_quote(data, symbol)
    except ProviderError:
        return None
    freshness = validation.freshness(q.get('market_time'))
    foreign = bool(providers.suffix(symbol))
    sources = ('fmp', 'alphavantage') if foreign else ('fmp', 'twelvedata')
    if freshness == 'unknown' or q.get('source') not in sources:
        return None
    expected = providers.guess_currency(symbol) if foreign else 'USD'
    if expected and q.get('currency') not in (None, expected):
        return None
    # Une variation en pourcentage reste exploitable à Londres même si
    # l'unité de cotation (livre ou penny) ne peut pas être certifiée.
    change = q['changePercent']
    if change is not None and change <= -100:
        change = None
    if not expected and change is None:
        return None
    return dict(price=q['price'] if expected else None, currency=expected,
                changePercent=change, market_time=q['market_time'],
                source=q['source'], freshness=freshness)


def _values(indicators):
    if not isinstance(indicators, list):
        return {}
    values = {}
    seen = set()
    for item in indicators:
        if not isinstance(item, dict) or not isinstance(item.get('key'), str):
            return {}
        key = item['key']
        if key in seen:
            return {}
        seen.add(key)
        if key in RATIOS and finite(item.get('value')):
            values[key] = item['value']
    return values


def _cached():
    # N'envoyer à la base que les clés utiles. Aucune série de cours, description
    # d'entreprise ou donnée personnelle ne fait partie de cette consultation.
    keys = ['quote:' + symbol for symbol in catalog.ITEMS]
    keys.extend('metrics:' + symbol for symbol in catalog.ITEMS if not catalog.is_etf(symbol))
    with db.engine.connect() as conn:
        for i in range(0, len(keys), 900):
            yield from conn.execute(select(db.cache).where(db.cache.c.key.in_(keys[i:i+900])))


def overview(ranked, now=None):
    """Une seule source et une seule date par jeu de ratios, sans compléter les trous."""
    now = time.time() if now is None else now
    details, ratings = {}, {}
    filings = annual_updates.current()
    for symbol, row, rating in fundamentals.summaries(filings):
        if catalog.ITEMS[symbol].get('has_archive'):
            ratios = {key: value for key, value in row['ratios'].items() if key in RATIOS}
            details[symbol] = dict(ratios=ratios, fiscal_end=row['date'], income_basis=filings[symbol].income_basis)
            ratings[symbol] = rating
    for row in ranked:
        values = _values(row.get('indicators'))
        stamp = row.get('updated_at')
        if values and finite(stamp) and 0 < stamp <= now:
            details[row['symbol']] = dict(ratios=values, ratios_at=stamp)
    for key, raw, stamp in _cached():
        if not finite(stamp) or not 0 < stamp <= now:
            continue
        part, symbol = key.split(':', 1)
        try:
            data = json.loads(raw)
        except (ValueError, TypeError, RecursionError):
            continue
        if part == 'quote':
            quote = quote_details(data, symbol)
            if quote:
                details.setdefault(symbol, {})['quote'] = quote
        else:
            values = _values(data)
            previous = details.get(symbol, {})
            # L'horodatage des ratios en cache reflète leur vraie date de collecte,
            # même si la rotation les a réutilisés pour un classement plus récent.
            if values and (stamp >= previous.get('ratios_at', 0) or values == previous.get('ratios')):
                details.setdefault(symbol, {}).update(ratios=values, ratios_at=stamp)
                details[symbol].pop('fiscal_end', None)
                details[symbol].pop('income_basis', None)
    # Les ratios glissants peuvent remplacer les ratios affichés, jamais la note annuelle.
    for symbol, rating in ratings.items():
        details[symbol]['annual_rating'] = rating
    for detail in details.values():
        if 'ratios' in detail:
            detail['presets'] = [key for key in PRESETS if matches_values(detail['ratios'], key)]
            detail['ratios_fresh'] = 'ratios_at' in detail and now - detail['ratios_at'] < 86400
    return details
