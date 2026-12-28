"""Recherche locale uniquement ; enrichissement FMP borné et séparé de la consultation."""
import json
import threading
import time
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy import select, update, insert
from . import catalog, config, db, ledger, market, operations, quota, ranking, service, us_session
from .errors import ProviderError
from .market_overview import PRESETS, finite, matches, overview, quote_details
from .universe import SECTORS

SYMBOLS = sorted(symbol for symbol, item in catalog.ITEMS.items()
                 if item['kind'] == 'Action' and item['place'] == 'États-Unis')

_lock = threading.Lock()
DAILY_BUDGET = 40
RESERVE = 50
TTL = 24 * 3600
PAID_TTL = 30 * TTL
PAID_ERROR = "Donnée non incluse dans l’offre gratuite."
# Anciens refus déjà enregistrés dans la base avant l’introduction du délai.
PAID_ERRORS = {PAID_ERROR, "Cette donnée n'est pas incluse dans l'offre gratuite pour ce titre.",
               "Cotation FMP indisponible pour la recherche."}
AV_BUDGET = 5
AV_RESERVE = 20


def paused(row, now):
    return row['error'] in PAID_ERRORS and 0 <= now - row['attempted_at'] < PAID_TTL


def _snapshot(row):
    # Une entrée endommagée ne doit ni casser la liste ni fausser un filtre.
    try:
        data = json.loads(row['payload'])
    except (ValueError, TypeError, RecursionError):
        return None
    if not isinstance(data, dict) or data.get('symbol') != row['symbol']:
        return None
    if not finite(data.get('marketCap')) or data['marketCap'] <= 0 or data.get('currency', 'USD') != 'USD':
        return None
    indicators = data.get('indicators', [])
    if not isinstance(indicators, list) or not all(
            isinstance(i, dict) and isinstance(i.get('key'), str)
            and (i.get('value') is None or finite(i['value'])) for i in indicators):
        return None
    return data


def listing(sector, region, preset, offset, *, compact=False, full=False):
    eligible = set(SYMBOLS)
    stored = [r for r in db.records(db.screener) if r['symbol'] in eligible]
    items = []
    loaded = fresh = failed = 0
    now = time.time()
    for row in stored:
        d = _snapshot(row) if row['payload'] is not None else None
        failed += int(bool(row['error']) or (row['payload'] is not None and d is None))
        if d is None:
            continue
        loaded += 1
        current = finite(row['updated_at']) and 0 <= now - row['updated_at'] < TTL
        fresh += int(current)
        if sector and row['sector'] != sector:
            continue
        if region == 'US' and row['country'] != 'US':
            continue
        if region == 'other' and (not row['country'] or row['country'] == 'US'):
            continue
        if not matches(d, preset):
            continue
        items.append({**d, 'updated_at': row['updated_at'],
            'outdated': not current, 'refresh_error': row['error']})
    # La sélection ne conserve que des capitalisations USD, comparables entre elles.
    items.sort(key=lambda d: (-d['marketCap'], d['symbol']))
    page = items if full else items[offset:offset + 50]
    extra = {}
    if full:
        # Un instantané léger pour l’interface, sans relire 600 fiches à chaque page.
        extra['details'] = overview(items, now)
        page = [{key: item.get(key) for key in ('symbol', 'name', 'marketCap', 'sector', 'country',
                                                'updated_at', 'outdated', 'refresh_error')} for item in items]
    elif compact:
        # Seules les règles du serveur évaluent les ratios. Les filtres suivants
        # peuvent ensuite se combiner localement sans transporter les indicateurs.
        for item in page:
            item['presets'] = [key for key in PRESETS if matches(item, key)]
            item.pop('indicators', None)
    return {**extra, 'fresh': fresh, 'items': page, 'total': len(items),
        'next_offset': offset + 50 if not full and offset + 50 < len(items) else None,
        'loaded': loaded, 'universe_size': len(SYMBOLS), 'failed': failed,
        'av_daily_calls': db.usage_get('screener_av'), 'av_daily_budget': AV_BUDGET,
        'session': us_session.window(),
        'paused': sum(paused(row, now) for row in stored),
        'daily_calls': db.usage_get('screener'), 'daily_budget': DAILY_BUDGET,
        'sectors': [{'id': k, 'label': v[0]} for k, v in SECTORS.items()]}


def estimate_calls(symbols):
    # Lectures groupées. La limite réelle reste vérifiée avant chaque requête.
    parts = [('quote', service.TTL_QUOTE, 1), ('profile', service.TTL_PROFILE, 1),
             ('metrics', service.TTL_METRICS, 2)]
    keys = [f'{part}:{symbol}' for symbol in symbols for part, _, _ in parts]
    with db.engine.connect() as conn:
        stamps = {}
        for i in range(0, len(keys), 900):
            stamps.update(conn.execute(select(db.cache.c.key, db.cache.c.fetched_at)
                          .where(db.cache.c.key.in_(keys[i:i+900]))).all())
    now = time.time()
    return {symbol: sum(cost for part, ttl, cost in parts
                        if not 0 <= now - stamps.get(f'{part}:{symbol}', 0) < ttl)
            for symbol in symbols}


@operations.track("screener")
def refresh(*, automatic=False, only_if_overdue=False):
    if not _lock.acquire(blocking=False):
        return {'busy': True, 'updated': 0, 'warnings': []}
    try:
        if not us_session.is_open(us_session.now()):
            return dict(market_closed=True, session=us_session.window(), busy=False, warnings=[],
                        attempted=0, updated=0, denied=0, calls=0, remaining=max(0, DAILY_BUDGET - db.usage_get('screener')))
        if only_if_overdue:
            # Un passage manuel peut aussi avoir couvert le créneau entre-temps.
            previous = db.cache_get('task:screener')
            if previous and not operations.overdue('screener', previous[1], datetime.now(timezone.utc)):
                return {'recovery_skipped': True, 'busy': False, 'warnings': [], 'calls': 0, 'updated': 0}
        existing = {r['symbol']: r for r in db.records(db.screener)}
        now = time.time()
        eligible = [s for s in SYMBOLS if s not in existing or now - existing[s]['attempted_at'] >= TTL]
        cached_cost = estimate_calls(eligible) if eligible else {}
        # Une fiche de nouveau disponible en cache peut réintégrer la sélection sans frais.
        candidates = [s for s in eligible if s not in existing or not paused(existing[s], now)
                      or cached_cost[s] == 0]
        candidates.sort(key=lambda s: (existing.get(s, {}).get('attempted_at', 0), s))
        # Deux places prioritaires au maximum pour les favoris et positions.
        watched = set(db.list_favorites()) | {p['symbol'] for p in ledger.lots() if p['quantity'] > 0}
        first = [s for s in candidates if s in watched][:2]
        rotation = [s for s in candidates if s not in first]
        # Une place pour un titre déjà en partie chargé. Les deux dernières
        # restent à la rotation même avec des favoris et un cache bien rempli.
        warm = [s for s in rotation if cached_cost[s] < 4]
        # Sans cache utilisable, maintenir une fiche déjà classée plutôt que
        # d'attendre l'examen de tout le catalogue pour la revoir.
        priority = (min(warm, key=cached_cost.get) if warm else
                    next((s for s in rotation if existing.get(s, {}).get('payload')), None))
        if priority:
            rotation.remove(priority)
            rotation.insert(0, priority)
        candidates = first + rotation
        updated, warnings, consumed = 0, [], 0
        attempted = denied = stale_quotes = 0
        available = max(0, DAILY_BUDGET - db.usage_get('screener'))
        # Une seule lecture pour planifier. quota.hit valide les deux compteurs
        # atomiquement à chaque appel, y compris si un autre traitement intervient.
        provider = max(0, config.LIMITS['fmp'] - RESERVE - db.usage_get('fmp'))
        blocked = quota.blocked('fmp')
        if blocked:
            provider = 0
        deferred = limited = False
        for symbol in candidates:
            if updated >= 5 or attempted >= 10 or not us_session.is_open(us_session.now()):
                break
            remaining = max(0, min(20, available, provider) - consumed)
            if remaining < 4:
                cost = cached_cost[symbol]
                if cost > remaining:
                    # Même avec un solde nul, un autre titre peut être entièrement en cache.
                    if cost > available - consumed:
                        deferred = True
                    elif cost > provider - consumed:
                        limited = True
                    continue
            cache_only = symbol in existing and paused(existing[symbol], now)
            if cache_only:
                remaining = 0  # Le cache peut expirer entre l’estimation et la lecture.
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
                if cache_only:
                    # Conserver la date du refus et les dernières données valides.
                    continue
                denied += int(e.kind == 'payant')
                stale_quotes += int(e.kind == 'stale_quote')
                stop = e.kind in ('quota', 'config', 'reseau') or (stale_quotes >= 2 and not updated)
                values['error'] = PAID_ERROR if e.kind == 'payant' else e.message
                warnings.append(symbol + ' : ' + e.message)
            finally:
                cost = budget['calls']
                consumed += cost
            with db.engine.begin() as c:
                result = c.execute(update(db.screener).where(db.screener.c.symbol == symbol).values(**values))
                if not result.rowcount:
                    c.execute(insert(db.screener).values(symbol=symbol, **values))
            if stop:
                if stale_quotes >= 2 and not updated:
                    warnings.append('Deux cours trop anciens. Lot interrompu pour préserver le budget.')
                break
        try:
            ranking.record(SYMBOLS)
        except Exception:
            warnings.append('Suivi des sélections indisponible. Nouvelle tentative au prochain passage.')
        left = max(0, DAILY_BUDGET - db.usage_get('screener'))
        if limited and not warnings and not updated:
            warnings.append('Appels suspendus par FMP.' if blocked else
                            'Quota FMP insuffisant : 50 appels sont réservés aux autres fonctions.')
        postponed = deferred and not attempted and not warnings
        if postponed:
            warnings.append(f'Budget restant de {left} appel(s) insuffisant pour les titres à traiter. Reprise après minuit UTC.')
        return {'busy': False, 'budget_deferred': postponed, 'remaining': left, 'attempted': attempted, 'denied': denied, 'stale_quotes': stale_quotes, 'updated': updated, 'calls': consumed, 'warnings': warnings}
    finally:
        _lock.release()


def refresh_quotes(symbols):
    """Lot explicite de cours seuls. Ne décale jamais la rotation automatique des ratios."""
    if len(set(symbols)) != len(symbols) or any(s not in catalog.ITEMS for s in symbols):
        raise HTTPException(400, 'Choisis des titres distincts dans le catalogue.')
    if not _lock.acquire(blocking=False):
        return {'busy': True}
    try:
        if not us_session.is_open(us_session.now()):
            return {'market_closed': True}
        now = time.time()
        with db.engine.connect() as conn:
            table = db.screener.c
            rows = conn.execute(select(table.symbol, table.error, table.attempted_at)
                                .where(table.symbol.in_(symbols))).mappings()
            denied = {r['symbol'] for r in rows if paused(r, now)}
        calls = 0
        statuses = {}
        for symbol in symbols:
            if not us_session.is_open(us_session.now()):
                statuses[symbol] = 'closed'
                continue
            provider = market.primary(symbol).name
            reserve, daily = (AV_RESERVE, AV_BUDGET) if provider == 'alphavantage' else (RESERVE, DAILY_BUDGET)
            if symbol in denied:
                statuses[symbol] = 'payant'
                continue
            with quota.search_budget(reserve, daily, 1, provider=provider) as budget:
                try:
                    quote, stale = service.get_quote(symbol)
                    if not quote_details(quote, symbol):
                        statuses[symbol] = 'undated'
                    else:
                        statuses[symbol] = 'old' if stale else 'ok'
                except ProviderError as error:
                    statuses[symbol] = 'undated' if error.kind == 'stale_quote' else error.kind
            calls += budget['calls']
        return dict(statuses=statuses, calls=calls)
    finally:
        _lock.release()


def router(require_code):
    r = APIRouter(prefix='/api', dependencies=[Depends(require_code)])

    @r.get('/screener')
    def get_screener(sector: str = '', region: Literal['all', 'US', 'other'] = 'all',
                     preset: Literal['all', 'value', 'growth', 'dividend', 'margin'] = 'all', offset: int = Query(default=0, ge=0, le=10000),
                     compact: bool = False, full: bool = False):
        if full and (not compact or sector or region != 'all' or preset != 'all' or offset):
            raise HTTPException(400, 'La vue complète nécessite le format compact sans filtre ni pagination.')
        if sector and sector not in SECTORS:
            raise HTTPException(400, 'Secteur inconnu.')
        return listing(sector, region, preset, offset, compact=compact, full=full)

    @r.get('/screener/ranking')
    def get_ranking():
        return ranking.report(SYMBOLS)

    @r.post('/screener/quotes')
    def load_quotes(symbols: list[str] = Body(embed=True, min_length=1, max_length=5)):
        return refresh_quotes(symbols)

    @r.post('/screener/refresh')
    def refresh_screener():
        return refresh()
    return r
