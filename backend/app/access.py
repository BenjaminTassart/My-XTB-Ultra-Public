"""Protection du code partagé. État local au processus Uvicorn."""
import logging
import math
import secrets
from collections import OrderedDict
from threading import Lock
from time import monotonic

from fastapi import APIRouter, Header, HTTPException, Request, Response
from pydantic import BaseModel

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
            if delay:
                logging.getLogger("uvicorn.error.xtb").warning("access_throttled seconds=%d", delay)
            if not delay:
                raise invalid
        wait = math.ceil(until - now)
        raise HTTPException(429, {
            "code": "auth_limit", "provider": None,
            "message": f"Trop de tentatives. Réessaie dans {wait} s.",
        }, headers={"Retry-After": str(wait)})


SESSION_TTL = 7 * 86400
COOKIE = "xtb_session"
_sessions = OrderedDict()
router = APIRouter(prefix="/api/auth")


class Login(BaseModel):
    code: str


@router.post("/login")
def login(data: Login, request: Request, response: Response):
    verify(request, data.code.encode())
    if config.ACCESS_CODE:
        token = secrets.token_urlsafe(32)
        with _lock:
            _sessions.pop(request.cookies.get(COOKIE), None)
            _sessions[token] = monotonic() + SESSION_TTL
            if len(_sessions) > 128:
                _sessions.popitem(last=False)
        response.set_cookie(COOKIE, token, max_age=SESSION_TTL, httponly=True,
                            secure=config.production(), samesite="strict", path="/api")
    return {"ok": True}


@router.post("/logout")
def logout(request: Request, response: Response):
    with _lock:
        _sessions.pop(request.cookies.get(COOKIE), None)
    response.delete_cookie(COOKIE, path="/api", secure=config.production(),
                           httponly=True, samesite="strict")
    return {"ok": True}


def require_code(request: Request, x_access_code: str | None = Header(default=None)):
    token = request.cookies.get(COOKIE)
    if token and not x_access_code:
        with _lock:
            if _sessions.get(token, 0) > monotonic():
                return
            _sessions.pop(token, None)
    # Starlette expose les octets des en-têtes HTTP via un décodage latin-1.
    verify(request, (x_access_code or "").encode("latin-1"))
