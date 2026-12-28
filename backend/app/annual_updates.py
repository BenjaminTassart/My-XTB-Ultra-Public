"""Dernières publications validées. Les archives livrées restent le point de repli."""
from datetime import date, datetime, timezone
import json
import re
import time

from . import annual_reports as reports

KEY = 'public-reports:v1'
SEED_QUARTER = '2026q3'
MAX_BYTES = 2_500_000


def today():
    return datetime.now(timezone.utc).date()


def last_closed_quarter(day):
    quarter = (day.month - 1) // 3
    return f'{day.year}q{quarter}' if quarter else f'{day.year-1}q4'


def next_quarter(through):
    year, n = map(int, through.split('q'))
    return f'{year + n // 4}q{n % 4 + 1}'


def checked(symbol, rows, day):
    original = reports.SOURCES[symbol]
    candidate = reports.decode(symbol, rows)
    for field in ('provider', 'entity', 'isin', 'currency', 'revenue_tag', 'income_tag'):
        if getattr(original, field) != getattr(candidate, field):
            raise ValueError(f'Changement de {field} pour {symbol}')
    if candidate.filed > day.isoformat() or candidate.filed <= original.filed:
        raise ValueError('Date du dépôt hors période')
    if candidate.years[0][0] <= original.years[0][0]:
        raise ValueError('Aucun nouvel exercice')
    return candidate


def _load(raw, day):
    saved = {}
    if raw:
        try:
            saved = json.loads(raw)
        except (ValueError, RecursionError):
            pass
    if not isinstance(saved, dict) or not isinstance(saved.get('reports'), dict):
        saved = {}
    entries, valid = {}, {}
    for symbol, rows in saved.get('reports', {}).items():
        try:
            valid[symbol] = checked(symbol, rows, day)
            entries[symbol] = rows
        except (KeyError, ValueError, TypeError, OverflowError):
            continue  # Le catalogue ou la série livrée peut avoir changé depuis le dernier contrôle.
    through = saved.get('through')
    if (not isinstance(through, str) or not re.fullmatch(r'[0-9]{4}q[1-4]', through)
            or not SEED_QUARTER <= through <= last_closed_quarter(day)):
        through = SEED_QUARTER
    dates = saved.get('checked', {})
    verified = {k: v for k, v in dates.items() if k in ('amf', 'sec') and isinstance(v, str)
                and re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', v)} if isinstance(dates, dict) else {}
    return {'through': through, 'reports': entries, 'checked': verified}, valid


def read():
    from . import db
    row = db.cache_get(KEY)
    return _load(row[0] if row else None, today())


def current():
    _, updated = read()
    return reports.FILINGS | updated


def cursor():
    saved, updated = read()
    return {'through': saved['through'], 'filed': {s: f.filed for s, f in updated.items()},
            'ends': {s: f.years[0][0] for s, f in updated.items()}}


def merge(raw, payload, day):
    state, current_reports = _load(raw, day)
    if not isinstance(payload, dict) or set(payload) != {'through', 'reports', 'checked'}:
        raise ValueError('Contenu inattendu')
    through, incoming = payload['through'], payload['reports']
    if (not isinstance(through, str) or not re.fullmatch(r'[0-9]{4}q[1-4]', through)
            or not state['through'] <= through <= last_closed_quarter(day)
            or not isinstance(incoming, dict) or len(incoming) > len(reports.SOURCES)):
        raise ValueError('Période ou taille invalide')
    checked_sources = payload['checked']
    if not isinstance(checked_sources, list) or not set(checked_sources) <= {'sec', 'amf'}:
        raise ValueError('Sources invalides')
    if through != state['through'] and ('sec' not in checked_sources or through != next_quarter(state['through'])):
        raise ValueError('Trimestre non vérifié')
    added = 0
    for symbol, rows in incoming.items():
        new = checked(symbol, rows, day)
        previous = current_reports.get(symbol, reports.SOURCES[symbol])
        if new.filed <= previous.filed or new.years[0][0] <= previous.years[0][0]:
            continue
        if new.years[1][0] != previous.years[0][0]:
            raise ValueError('Exercice antérieur non raccordé')
        state['reports'][symbol] = rows
        added += 1
    state['through'] = through
    state['checked'].update({provider: day.isoformat() for provider in checked_sources})
    return json.dumps(state, separators=(',', ':'), allow_nan=False), added


def publish(payload):
    from sqlalchemy import select, update
    from . import db
    with db.engine.begin() as conn:
        # Verrouiller aussi la toute première livraison et relire après toute attente.
        conn.execute(db.upsert(db.cache).values(key=KEY, payload='{}', fetched_at=0)
                     .on_conflict_do_nothing(index_elements=[db.cache.c.key]))
        target = db.cache.c.key == KEY
        raw = conn.scalar(select(db.cache.c.payload).where(target).with_for_update())
        encoded, added = merge(raw, payload, today())
        conn.execute(update(db.cache).where(target).values(payload=encoded, fetched_at=time.time()))
    return {'updated': added, 'through': payload['through']}
