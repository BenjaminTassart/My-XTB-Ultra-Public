"""Dernier traitement terminé, sans symbole, message fournisseur ou identifiant."""
import json
import logging
from functools import wraps

from sqlalchemy.exc import SQLAlchemyError

from . import db


def track(name):
    def decorate(fn):
        @wraps(fn)
        def run(*args, **kwargs):
            status = "error"
            try:
                result = fn(*args, **kwargs)
                if result.get("busy"):
                    status = None
                else:
                    status = "warning" if result.get("warnings") else "ok"
                return result
            finally:
                if status:
                    try:
                        db.cache_set("task:" + name, json.dumps(status))
                        if kwargs.get("automatic"):
                            db.cache_set("task:auto:" + name, json.dumps(status))
                    except SQLAlchemyError:
                        logging.getLogger("uvicorn.error.xtb").warning("task_status_unavailable")
        return run
    return decorate


def latest(prefix="task:"):
    tasks = {}
    for name in ("alerts", "screener", "valuation"):
        row = db.cache_get(prefix + name)
        tasks[name] = {"status": json.loads(row[0]), "at": row[1]} if row else None
    return tasks
