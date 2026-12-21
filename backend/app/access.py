"""Protection du code partagé. État local au processus Uvicorn."""
import math
import secrets
from collections import OrderedDict
from threading import Lock
from time import monotonic

from fastapi import Header, HTTPException, Request

from . import config

WINDOW = 900
MAX_CLIENTS = 8192
_failures = OrderedDict()
_lock = Lock()


def verify(request: Request, code: bytes):
    if not config.ACCESS_CODE:
        return
    invalid = HTTPException(401, {"code": "auth", "message": "Code d'accès invalide.", "provider": None})
    if not code:
        raise invalid  # Vérification automatique à l'ouverture de l'application.
    # Laisser le serveur ASGI résoudre les éventuels proxys de confiance.
    host = request.client.host if request.client else "unknown"
    with _lock:
        now = monotonic()
        while _failures and next(iter(_failures.values()))[1] <= now:
            _failures.popitem(last=False)
        count, _, until = _failures.get(host, (0, 0, 0))
        if now >= until:
            if secrets.compare_digest(code, config.ACCESS_CODE.encode("utf-8")):
                _failures.pop(host, None)
                return
            count += 1
            delay = (0, 1, 2, 4, WINDOW)[count - 1]
            until = now + delay
            _failures[host] = (count, now + WINDOW, until)
            _failures.move_to_end(host)
            if len(_failures) > MAX_CLIENTS:
                _failures.popitem(last=False)
            if not delay:
                raise invalid
        wait = math.ceil(until - now)
        raise HTTPException(429, {
            "code": "auth_limit", "provider": None,
            "message": f"Trop de tentatives. Réessaie dans {wait} s.",
        }, headers={"Retry-After": str(wait)})


def require_code(request: Request, x_access_code: str | None = Header(default=None)):
    # Starlette expose les octets des en-têtes HTTP via un décodage latin-1.
    verify(request, (x_access_code or "").encode("latin-1"))
