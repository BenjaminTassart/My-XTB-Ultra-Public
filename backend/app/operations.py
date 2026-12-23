"""Dernier traitement terminé, sans symbole, message fournisseur ou identifiant."""
import json
import logging
from datetime import datetime, timedelta, timezone
from functools import wraps

from sqlalchemy.exc import SQLAlchemyError

from . import db


def overdue(name, at, now):
    """Dernier créneau UTC de tasks.yml échu depuis au moins 90 minutes."""
    cutoff = now - timedelta(minutes=90)
    slots = {
        'alerts': [(h, m) for h in range(7, 22) for m in (7, 37)],
        'screener': [(15, 19), (18, 19)],
        'valuation': [(22, 17)],
    }
    for days in range(4):
        day = cutoff - timedelta(days=days)
        if name != 'valuation' and day.weekday() >= 5:
            continue
        for hour, minute in reversed(slots[name]):
            scheduled = day.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if scheduled <= cutoff:
                return at < scheduled.timestamp()
    return False


def track(name):
    def decorate(fn):
        @wraps(fn)
        def run(*args, **kwargs):
            status = "error"
            counts = {}
            try:
                result = fn(*args, **kwargs)
                if result.get("busy"):
                    status = None
                else:
                    status = "warning" if result.get("warnings") else "ok"
                    if result.get("budget_deferred"):
                        status = "deferred"
                    counts = {k: result[k] for k in ("updated", "attempted", "denied", "calls", "remaining", "triggered", "sent", "deferred")
                              if type(result.get(k)) is int}
                return result
            finally:
                if status:
                    try:
                        db.cache_set("task:" + name, json.dumps(status))
                        if kwargs.get("automatic"):
                            db.cache_set("task:auto:" + name, json.dumps(dict(status=status, counts=counts)))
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
