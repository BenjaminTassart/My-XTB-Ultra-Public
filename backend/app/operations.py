"""Dernier traitement terminé, sans symbole, message fournisseur ou identifiant."""
import json
import logging
import time
from datetime import datetime, timedelta, timezone
from functools import wraps

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from . import db, us_session


def overdue(name, at, now):
    """Dernier créneau UTC de tasks.yml échu depuis au moins 90 minutes."""
    cutoff = now - timedelta(minutes=90)
    slots = {
        'alerts': [(h, m) for h in range(7, 22) for m in (7, 37)],
        'screener': [(15, 19), (18, 19)],
        'valuation': [(22, 17)],
    }
    for days in range(8):
        day = cutoff - timedelta(days=days)
        if name != 'valuation' and day.weekday() >= 5:
            continue
        for hour, minute in reversed(slots[name]):
            scheduled = day.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if name == 'screener' and not us_session.is_open(scheduled):
                continue
            if scheduled <= cutoff:
                return at < scheduled.timestamp()
    return False


def track(name):
    def decorate(fn):
        @wraps(fn)
        def run(*args, **kwargs):
            status = "error"
            counts = {}
            details = {}
            try:
                result = fn(*args, **kwargs)
                if name == 'valuation' and result.get('day'):
                    details = dict(day=result['day'], trigger=result['trigger'])
                if result.get("busy") or result.get("recovery_skipped"):
                    status = None
                elif result.get("market_closed"):
                    status = "closed" if kwargs.get("automatic") else None
                else:
                    status = "warning" if result.get("warnings") else "ok"
                    if result.get("budget_deferred"):
                        status = "deferred"
                    counts = {k: result[k] for k in ("updated", "attempted", "denied", "calls", "remaining", "triggered", "sent", "deferred")
                              if type(result.get(k)) is int}
                    if result.get("stale_quotes"):
                        counts["stale_quotes"] = result["stale_quotes"]
                return result
            finally:
                if status:
                    try:
                        if status != "closed":
                            db.cache_set("task:" + name, json.dumps(status))
                        if kwargs.get("automatic"):
                            db.cache_set("task:auto:" + name, json.dumps(dict(status=status, counts=counts, **details)))
                    except SQLAlchemyError:
                        logging.getLogger("uvicorn.error.xtb").warning("task_status_unavailable")
        return run
    return decorate


def latest(prefix="task:"):
    tasks = {}
    for name in ("alerts", "screener", "valuation"):
        row = db.cache_get(prefix + name)
        tasks[name] = None
        if row:
            value = json.loads(row[0])
            entry = value if isinstance(value, dict) else {"status": value}
            if prefix == "task:auto:":
                entry["overdue"] = overdue(name, row[1], datetime.now(timezone.utc))
            tasks[name] = {**entry, "at": row[1]}
    return tasks


def alert_checks():
    """Lire les passages ensemble, sans exposer de symbole ni de notification."""
    records = {'last': None, 'scheduled': None}
    keys = {'task:alerts': 'last', 'task:auto:alerts': 'scheduled',
            'scheduler:alerts:status': 'fallback', 'scheduler:alerts:checked': 'checked'}
    with db.engine.connect() as c:
        rows = c.execute(select(db.cache).where(db.cache.c.key.in_(keys))).mappings()
        for row in rows:
            if row['key'].startswith('scheduler:'):
                status = row['payload']
                if status not in ('ok', 'warning', 'error', 'pending', 'busy', 'recent', 'idle'):
                    status = 'unknown'
                if status == 'pending' and time.time() - row['fetched_at'] > 300:
                    status = 'timeout'
                records[keys[row['key']]] = dict(at=row['fetched_at'], status=status,
                    overdue=overdue('alerts', row['fetched_at'], datetime.now(timezone.utc) - timedelta(minutes=10)))
                continue
            try:
                payload = json.loads(row['payload'])
            except (TypeError, ValueError):
                payload = None
            status = payload.get('status') if isinstance(payload, dict) else payload
            records[keys[row['key']]] = dict(at=row['fetched_at'],
                status=status if status in ('ok', 'warning', 'error') else 'unknown')
    if records['scheduled']:
        records['scheduled']['overdue'] = overdue('alerts', records['scheduled']['at'], datetime.now(timezone.utc))
    return records


def recovery_due(checks, now):
    if now.weekday() >= 5 or not 7 * 60 + 7 <= now.hour * 60 + now.minute <= 21 * 60 + 37:
        return False
    last = checks['last']
    scheduled = checks['scheduled']
    return ((not last or now.timestamp() - last['at'] >= 1800)
            and (not scheduled or overdue('alerts', scheduled['at'], now)))
