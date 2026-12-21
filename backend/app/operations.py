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
                    except SQLAlchemyError:
                        logging.getLogger("uvicorn.error.xtb").warning("task_status_unavailable")
        return run
    return decorate


def latest():
    tasks = {}
    for name in ("alerts", "screener"):
        row = db.cache_get("task:" + name)
        tasks[name] = {"status": json.loads(row[0]), "at": row[1]} if row else None
    return tasks
