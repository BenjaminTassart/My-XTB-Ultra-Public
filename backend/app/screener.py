"""Recherche locale uniquement ; enrichissement FMP borné et séparé de la consultation."""
import json
import math
import threading
import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, update, insert
from . import config, db, ledger, operations, quota, service
from .errors import ProviderError
from .universe import SECTORS, SYMBOLS

_lock = threading.Lock()
DAILY_BUDGET = 40
RESERVE = 50
TTL = 24 * 3600


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def matches(data, preset):
    values = {i['key']: i.get('value') for i in data.get('indicators', [])}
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


def listing(sector, region, preset, offset):
    # L’univers est volontairement petit : le filtrage reste intégralement local.
    stored = [r for r in db.records(db.screener) if r['symbol'] in SYMBOLS]
    items = []
    loaded = 0
    for row in stored:
        if not row['payload']:
            continue
        loaded += 1
        d = json.loads(row['payload'])
        if sector and row['sector'] != sector:
            continue
        if region == 'US' and row['country'] != 'US':
            continue
        if region == 'other' and (not row['country'] or row['country'] == 'US'):
            continue
        if not matches(d, preset):
            continue
        items.append({**d, 'updated_at': row['updated_at'],
            'outdated': time.time() - row['updated_at'] >= TTL, 'refresh_error': row['error']})
    # La sélection ne conserve que des capitalisations USD, comparables entre elles.
    items.sort(key=lambda d: (-d['marketCap'], d['symbol']))
    page = items[offset:offset + 50]
    fresh = sum(bool(r['payload']) and r['updated_at'] is not None and
                time.time() - r['updated_at'] < TTL for r in stored)
    return {'fresh': fresh, 'items': page, 'total': len(items), 'next_offset': offset + 50 if offset + 50 < len(items) else None,
        'loaded': loaded, 'universe_size': len(SYMBOLS), 'failed': sum(bool(r['error']) for r in stored),
        'daily_calls': db.usage_get('screener'), 'daily_budget': DAILY_BUDGET,
        'sectors': [{'id': k, 'label': v[0]} for k, v in SECTORS.items()]}


def estimate_calls(symbols):
    # Une lecture groupée suffit. La limite réelle reste vérifiée avant chaque requête.
    parts = [('quote', service.TTL_QUOTE, 1), ('profile', service.TTL_PROFILE, 1),
             ('metrics', service.TTL_METRICS, 2)]
    keys = [f'{part}:{symbol}' for symbol in symbols for part, _, _ in parts]
    with db.engine.connect() as conn:
        stamps = dict(conn.execute(select(db.cache.c.key, db.cache.c.fetched_at)
                                  .where(db.cache.c.key.in_(keys))).all())
    now = time.time()
    return {symbol: sum(cost for part, ttl, cost in parts
                        if not 0 <= now - stamps.get(f'{part}:{symbol}', 0) < ttl)
            for symbol in symbols}


@operations.track("screener")
def refresh(*, automatic=False):
    if not _lock.acquire(blocking=False):
        return {'busy': True, 'updated': 0, 'warnings': []}
    try:
        existing = {r['symbol']: r for r in db.records(db.screener)}
        candidates = [s for s in SYMBOLS if not existing.get(s) or time.time() - existing[s]['attempted_at'] >= TTL]
        candidates.sort(key=lambda s: (existing.get(s, {}).get('attempted_at', 0), s))
        # Deux places prioritaires, les trois autres suivent la rotation globale.
        watched = set(db.list_favorites()) | {p['symbol'] for p in ledger.lots() if p['quantity'] > 0}
        first = [s for s in candidates if s in watched][:2]
        candidates = first + [s for s in candidates if s not in first]
        updated, warnings, consumed = 0, [], 0
        attempted = denied = 0
        available = DAILY_BUDGET - db.usage_get('screener')
        cached_cost = None
        deferred = False
        for symbol in candidates:
            remaining = min(20, available) - consumed
            if updated >= 5 or attempted >= 10 or consumed >= 20:
                break
            if remaining <= 0:
                deferred = True
                break
            if remaining < 4:
                if cached_cost is None:
                    cached_cost = estimate_calls(candidates)
                if cached_cost[symbol] > remaining:
                    deferred = True
                    continue
            if config.LIMITS['fmp'] - db.usage_get('fmp') < RESERVE + min(4, remaining) or quota.blocked('fmp'):
                warnings.append('Quota FMP insuffisant : 50 appels sont réservés aux autres fonctions.')
                break
            attempted += 1
            stop = False
            values = {'attempted_at': time.time(), 'error': None}
            try:
                with quota.search_budget(RESERVE, DAILY_BUDGET, remaining) as budget:
                    data = service.stock(symbol)
                if data['stale'] or data['warnings']:
                    raise ProviderError('reseau', 'fmp', 'Données incomplètes ou périmées ; ancienne version conservée. ' + ' '.join(w['message'] for w in data['warnings']))
                if data['currency'] != 'USD' or not finite(data['marketCap']) or data['marketCap'] <= 0:
                    raise ProviderError('inconnu', 'fmp', 'Capitalisation en USD indisponible ; titre non classé.')
                # Projection minimale : pas de description ni de détail de séance dans la liste.
                small = {k: data[k] for k in ('symbol', 'name', 'logo', 'sector', 'country', 'currency', 'marketCap', 'indicators')}
                values.update(payload=json.dumps(small), sector=data['sector'], country=data['country'],
                              market_cap=data['marketCap'], updated_at=time.time())
                updated += 1
            except ProviderError as e:
                denied += int(e.kind == 'payant')
                stop = e.kind in ('quota', 'config', 'reseau')
                values['error'] = e.message
                warnings.append(symbol + ' : ' + e.message)
            finally:
                cost = budget['calls']
                consumed += cost
            with db.engine.begin() as c:
                result = c.execute(update(db.screener).where(db.screener.c.symbol == symbol).values(**values))
                if not result.rowcount:
                    c.execute(insert(db.screener).values(symbol=symbol, **values))
            if stop:
                break
        left = max(0, DAILY_BUDGET - db.usage_get('screener'))
        postponed = deferred and not attempted and not warnings
        if postponed:
            warnings.append(f'Budget restant de {left} appel(s) insuffisant pour les titres à traiter. Reprise après minuit UTC.')
        return {'busy': False, 'budget_deferred': postponed, 'remaining': left, 'attempted': attempted, 'denied': denied, 'updated': updated, 'calls': consumed, 'warnings': warnings}
    finally:
        _lock.release()


def router(require_code):
    r = APIRouter(prefix='/api', dependencies=[Depends(require_code)])

    @r.get('/screener')
    def get_screener(sector: str = '', region: Literal['all', 'US', 'other'] = 'all',
                     preset: Literal['all', 'value', 'growth', 'dividend', 'margin'] = 'all', offset: int = Query(default=0, ge=0, le=10000)):
        if sector and sector not in SECTORS:
            raise HTTPException(400, 'Secteur inconnu.')
        return listing(sector, region, preset, offset)

    @r.post('/screener/refresh')
    def refresh_screener():
        return refresh()
    return r
