"""API My XTB Ultra (FastAPI). Sert aussi l'interface compilee en production."""
from datetime import date
import gzip
import logging
import os
import re
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from . import analysis, catalog, config, data_management, db, news, operations, portfolio, quota, results, screener, service, runtime
from .access import require_code, router as auth_router
from . import channels, crosscheck, iex
from .errors import ProviderError
from .tasks import router as tasks_router
from .alert_fallback import router as fallback_router


logger = logging.getLogger("uvicorn.error.xtb")
TASKS = {"/api/tasks/fallback-valuation": "fallback-valuation", "/api/tasks/fallback-alerts": "fallback-alerts", "/api/tasks/valuation": "valuation", "/api/tasks/check-alerts": "alerts", "/api/tasks/refresh-screener": "screener"}


@asynccontextmanager
async def lifespan(_):
    if config.production() and len(config.ACCESS_CODE) < 16:
        raise RuntimeError("ACCESS_CODE doit contenir au moins 16 caractères en production.")
    db.init()
    yield


app = FastAPI(title="My XTB Ultra", lifespan=lifespan)

app.include_router(auth_router)
app.include_router(tasks_router)
app.include_router(fallback_router)
app.include_router(iex.router)


@app.middleware("http")
async def security_headers(request, call_next):
    task = TASKS.get(request.url.path)
    try:
        response = await call_next(request)
    except Exception:
        if task:
            logger.error("scheduled_task=%s failed", task)
        raise
    if task:
        logger.info("scheduled_task=%s status=%d", task, response.status_code)
    if response.status_code == 401 and (
        request.url.path == "/api/auth/login" or request.headers.get("x-access-code")
    ):
        logger.warning("access_denied")
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    if response.status_code == 200 and re.fullmatch(r"/assets/[\w.-]+-[\w-]{8,}\.(js|css)", request.url.path):
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    if request.url.path not in {"/docs", "/docs/oauth2-redirect", "/redoc"}:
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; "
            "form-action 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https:"
        )
    return response


SYMBOL_RE = re.compile(r"^[A-Z0-9.\-^=]{1,15}$")
CURRENCY_RE = re.compile(r"^[A-Z]{3}$")


def error_body(code, message, provider=None):
    return {"detail": {"code": code, "message": message, "provider": provider}}


@app.exception_handler(ProviderError)
async def provider_error_handler(request: Request, e: ProviderError):
    logger.warning("provider_failure status=%d", e.status)
    body = error_body(e.kind, e.message, e.provider)
    if request.url.path.startswith('/api/stock/'):
        symbol = request.path_params.get('symbol', '').strip().upper()
        if catalog.ITEMS.get(symbol, {}).get('has_archive'):
            body['detail']['has_archive'] = True
    return JSONResponse(status_code=e.status, content=body)


def clean_symbol(raw: str) -> str:
    symbol = raw.strip().upper()
    if not SYMBOL_RE.match(symbol):
        raise HTTPException(status_code=400, detail=error_body("invalide", "Symbole invalide.")["detail"])
    return symbol


class FavoriteIn(BaseModel):
    symbol: str


@app.get("/api/health")
def health():
    try:
        db.ping()
    except SQLAlchemyError:
        logger.error("database_unavailable")
        return JSONResponse(status_code=503, content={"ok": False})
    revision = os.getenv("RENDER_GIT_COMMIT", "")
    if re.fullmatch(r"[a-f0-9]{40}", revision):
        return {"ok": True, "revision": revision}
    return {"ok": True}


@app.get("/api/auth/check", dependencies=[Depends(require_code)])
def auth_check():
    return {"ok": True, "protected": bool(config.ACCESS_CODE)}


@app.get("/api/quota", dependencies=[Depends(require_code)])
def get_quota():
    return {"providers": quota.status(), "tasks": operations.latest(), "automated_tasks": operations.latest("task:auto:"), "runtime": runtime.snapshot()}


# Le répertoire est identique pour toute la durée du processus. Préparer les deux
# représentations une seule fois sans conserver de réponse personnalisée.
_CATALOG = JSONResponse({"items": list(catalog.ITEMS.values())}).body
_CATALOG_GZIP = gzip.compress(_CATALOG, mtime=0)


@app.get("/api/catalog", dependencies=[Depends(require_code)])
def get_catalog(request: Request):
    headers = {"Vary": "Accept-Encoding"}
    encodings = request.headers.get("accept-encoding", "").lower().split(",")
    compressed = any(value.strip() == "gzip" for value in encodings)
    if compressed:
        headers["Content-Encoding"] = "gzip"
    return Response(_CATALOG_GZIP if compressed else _CATALOG, media_type="application/json", headers=headers)


@app.get("/api/favorites", dependencies=[Depends(require_code)])
def get_favorites():
    return {"items": runtime.batch(service.summary, db.list_favorites())}


@app.post("/api/favorites", dependencies=[Depends(require_code)])
def add_favorite(body: FavoriteIn):
    symbol = clean_symbol(body.symbol)
    service.get_quote(symbol)  # verifie que le titre existe avant de l'enregistrer
    db.add_favorite(symbol)
    return {"ok": True, "symbol": symbol}


@app.delete("/api/favorites/{symbol}", dependencies=[Depends(require_code)])
def delete_favorite(symbol: str):
    db.remove_favorite(clean_symbol(symbol))
    return {"ok": True}


@app.get("/api/stock/{symbol}", dependencies=[Depends(require_code)])
def get_stock(symbol: str):
    symbol = clean_symbol(symbol)
    result = service.stock(symbol, use_sec=True)
    if crosscheck.eligible(symbol, result):
        result = {**result, 'comparison_available': True}
    if iex.available(symbol) and result.get("currency") == "USD":
        return {**result, "iex_available": True}
    return result


@app.get("/api/stock/{symbol}/peer", dependencies=[Depends(require_code)])
def get_peer(symbol: str):
    return crosscheck.peer(clean_symbol(symbol))


@app.get("/api/history/{symbol}", dependencies=[Depends(require_code)])
def get_history(symbol: str):
    return service.get_history(clean_symbol(symbol))


@app.get("/api/fx", dependencies=[Depends(require_code)])
def get_fx(frm: str = Query(alias="from"), to: str = Query(), day: date | None = None):
    frm, to = frm.strip().upper(), to.strip().upper()
    if not (CURRENCY_RE.match(frm) and CURRENCY_RE.match(to)):
        raise HTTPException(status_code=400, detail=error_body("invalide", "Devise invalide.")["detail"])
    if day is not None:
        if not date(1999, 1, 4) <= day <= date.fromisoformat(db.today()):
            raise HTTPException(422, 'Date de change hors limites.')
        return service.historical_fx(frm, to, day)
    return service.get_fx(frm, to)


@app.get("/api/news", dependencies=[Depends(require_code)])
def get_news():
    return {"items": news.latest(db.list_favorites())}


app.include_router(portfolio.router(require_code, clean_symbol))


app.include_router(results.router(require_code, clean_symbol))
app.include_router(analysis.router(require_code, clean_symbol))
app.include_router(channels.router(require_code))

app.include_router(screener.router(require_code))

app.include_router(data_management.router(require_code))

# Interface compilee (production) : servie par le meme serveur
if config.STATIC_DIR and os.path.isdir(config.STATIC_DIR):
    static = StaticFiles(directory=config.STATIC_DIR, html=True)
    app.mount("/", GZipMiddleware(static, minimum_size=1024), name="static")
