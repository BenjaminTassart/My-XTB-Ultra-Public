"""Hypothèses de valorisation sur les seules archives et cotations déjà en cache."""
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from statistics import quantiles
import time

from sqlalchemy import select

from . import catalog, db, fundamentals, market_overview, providers, service, validation
from .errors import ProviderError

MIN_PEERS = 5
MAX_AGE = 550  # Même limite que le PER annuel de sec_metrics.


def _blocker(symbol, filing, row, multi_class, today):
    end = validation.day(row.get('date'))
    if (row.get('period') != 'FY' or not end or not 0 <= (today - end).days <= MAX_AGE
            or (filing.filed and not end.isoformat() <= filing.filed <= today.isoformat())):
        return 'period'
    if symbol.endswith('.L'):
        return 'unit'
    if '.' not in symbol and getattr(filing, 'form', None) not in ('10-K', '10-K/A'):
        # Un BPA par action ordinaire n'est pas forcément le BPA par certificat US.
        return 'receipt'
    if fundamentals.issuer(symbol) in multi_class:
        return 'classes'
    if row['currency'] not in ('EUR', 'USD'):
        return 'currency'
    if not market_overview.finite(row['eps']):
        return 'missing'
    if row['eps'] <= 0 or not market_overview.finite(row['netIncome']) or row['netIncome'] <= 0:
        return 'loss'
    return None


def _cached(keys, now):
    # Une lecture groupée, aucun rafraîchissement ni écriture de cache.
    with db.engine.connect() as conn:
        rows = conn.execute(select(db.cache).where(db.cache.c.key.in_(keys))).all()
    result = {}
    for key, raw, stamp in rows:
        try:
            item = json.loads(raw)
        except (ValueError, TypeError, RecursionError):
            continue
        if isinstance(item, dict) and market_overview.finite(stamp) and 0 < stamp <= now:
            result[key] = (item, stamp)
    return result


def _quote(cache, symbol, now):
    data, stamp = cache.get('quote:' + symbol, (None, None))
    if (not data or not market_overview.finite(data.get('price')) or now - stamp >= service.TTL_QUOTE
            or not isinstance(data.get('market_time'), str)):
        return None
    quote = market_overview.quote_details(data, symbol)
    if not quote or not quote['price'] or quote['freshness'] not in ('recent', 'daily'):
        return None
    market = quote['market_time']
    tomorrow = datetime.combine(validation.today() + timedelta(days=1), datetime.min.time(), timezone.utc)
    expires = min(tomorrow.timestamp(), stamp + service.TTL_QUOTE)
    if quote['freshness'] == 'recent':
        expires = min(expires, datetime.fromisoformat(market).timestamp() + 1800)
    if expires <= now:
        return None
    return dict(quote, expires=expires)


def _convert(cache, quote, currency, now):
    """Ramener le cours au BPA, sans jamais utiliser le sélecteur d'affichage."""
    base = quote['currency']
    for frm, to in ((base, currency), (currency, base)):
        data, stamp = cache.get(f'fx:{frm}:{to}', (None, None))
        if not data or now - stamp >= service.TTL_FX:
            continue
        try:
            fx = validation.check_fx(data, frm, to)
        except ProviderError:
            continue
        if validation.fx_expired(fx):
            continue
        rate = fx['rate'] if frm == base else 1 / fx['rate']
        price = quote['price'] * rate
        if market_overview.finite(price) and price > 0:
            return dict(quote, price=price, currency=currency,
                        fx=dict(price=quote['price'], currency=base, date=fx['date'], rate=rate),
                        expires=min(quote['expires'], stamp + service.TTL_FX))
    return None


def assumptions(symbol, filings):
    now, today = time.time(), validation.today()
    filing = filings[symbol]
    latest = filing.rows()[0]
    counts = Counter(fundamentals.issuer(s) for s in filings)
    multi_class = {key for key, n in counts.items() if n > 1}
    blocked = _blocker(symbol, filing, latest, multi_class, today)
    if blocked:
        return {'blocked': blocked}

    item = catalog.ITEMS[symbol]
    sector, currency = item['catalog_sector'], latest['currency']
    peers = {}
    for other, report in filings.items():
        candidate = catalog.ITEMS.get(other)
        if (not sector or other == symbol or not candidate or candidate['place'] != item['place']
                or candidate['catalog_sector'] != sector or report.currency != currency):
            continue
        row = report.rows()[0]
        if (row['date'][:4] == latest['date'][:4]
                and not _blocker(other, report, row, multi_class, today)):
            peers[other] = row['eps']

    keys = ['quote:' + s for s in [symbol, *peers]]
    listed = providers.guess_currency(symbol) or 'USD'
    if listed != currency:
        keys.extend([f'fx:{listed}:{currency}', f'fx:{currency}:{listed}'])
    cache = _cached(keys, now)
    quote = _quote(cache, symbol, now)
    reason = None
    if not quote:
        reason = 'quote'
    elif quote['currency'] != currency:
        quote = _convert(cache, quote, currency, now)
        if not quote:
            reason = 'fx'

    # Le cours de la cible n'entre jamais dans les multiples de référence.
    sample = []
    for other, eps in peers.items():
        price = _quote(cache, other, now)
        if not price or price['currency'] != currency:
            continue
        ratio = price['price'] / eps
        if market_overview.finite(ratio) and ratio > 0:
            sample.append(dict(symbol=other, pe=ratio, date=price['market_time'], source=price['source']))
    sample.sort(key=lambda r: (r['pe'], r['symbol']))
    levels = None
    if len(sample) >= MIN_PEERS:
        values = [round(x, 2) for x in quantiles([r['pe'] for r in sample], n=4, method='inclusive')]
        if 0 < values[0] < values[1] < values[2] <= 1000:
            levels = values
    return dict(quote=quote, reason=reason, minimum=MIN_PEERS, peers=sample, multiples=levels,
                asOf=now, listedCurrency=listed)
