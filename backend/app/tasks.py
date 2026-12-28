"""Authentification réservée aux traitements automatiques."""
import os
import re
import secrets
import time

import jwt
from fastapi import APIRouter, Depends, Header, HTTPException, Request

from . import annual_updates, config, db, portfolio, screener, valuations

HOST = "my-xtb-ultra.onrender.com"
ISSUER = "https://token.actions.githubusercontent.com"
REPO = "BenjaminTassart/My-XTB-Ultra-Public"
REF = "refs/heads/main"
WORKFLOW = f"{REPO}/.github/workflows/tasks.yml@{REF}"
ANNUAL_WORKFLOW = f"{REPO}/.github/workflows/annual-accounts.yml@{REF}"
ANNUAL_PATH = '/api/tasks/annual-accounts'
KEYS = jwt.PyJWKClient(f"{ISSUER}/.well-known/jwks", timeout=5)


def github_event(token: str, path: str) -> str | None:
    # Une copie de l'application sur un autre service ne doit pas faire confiance à ce dépôt.
    revision = os.getenv("RENDER_GIT_COMMIT", "")
    if os.getenv("RENDER_EXTERNAL_HOSTNAME") != HOST or not re.fullmatch("[a-f0-9]{40}", revision):
        return None
    if not token or len(token) > 8192:
        return None
    try:
        # Seul le jeu de clés de GitHub est utilisé, avec le cache et le délai de rotation de PyJWT.
        key = KEYS.get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token, key.key, algorithms=["RS256"], issuer=ISSUER, audience=f"https://{HOST}{path}",
            options={"require": ["exp", "nbf", "iat", "sub"], "strict_aud": True},
        )
    except (jwt.PyJWTError, ValueError, TypeError, RecursionError):
        return None
    workflow = ANNUAL_WORKFLOW if path == ANNUAL_PATH else WORKFLOW
    if (
        claims.get("repository_id") == "1440292021"
        and claims.get("repository_owner_id") == "189707154"
        and claims.get("repository") == REPO
        and claims.get("ref") == REF
        and claims.get("sha") == revision
        and claims.get("workflow_ref") == workflow
        and claims.get("job_workflow_ref", workflow) == workflow
        and claims.get("event_name") in ("schedule", "workflow_dispatch", "push")
    ):
        return claims["event_name"]
    return None


def require_task(request: Request, x_cron_secret: str | None = Header(default=None)):
    if request.url.path != ANNUAL_PATH and config.CRON_SECRET and x_cron_secret and secrets.compare_digest(
        config.CRON_SECRET.encode(), x_cron_secret.encode("latin-1")
    ):
        return
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() == "bearer":
        event = github_event(token, request.url.path)
        if event:
            request.state.scheduled = event == "schedule"
            return
    raise HTTPException(403, "Accès au traitement refusé.")


router = APIRouter(prefix="/api/tasks", dependencies=[Depends(require_task)])


@router.post("/valuation")
def cron_snapshot(request: Request):
    if getattr(request.state, "scheduled", False):
        return valuations.scheduled("github")
    return portfolio.daily_snapshot(automatic=True)


@router.post("/check-alerts")
def cron_check():
    if not portfolio.recovery_lock.acquire(blocking=False):
        return {'busy': True, 'warnings': []}
    try:
        # Un passage GitHub en retard ne doit pas doubler le secours.
        previous = db.cache_get('scheduler:alerts:checked')
        if previous and 0 <= time.time() - previous[1] < 15 * 60:
            return {'busy': False, 'warnings': [], 'recovery_skipped': True}
        return portfolio.check_alerts(automatic=True)
    finally:
        portfolio.recovery_lock.release()


@router.post("/refresh-screener")
def cron_refresh(only_if_overdue: bool = False):
    if only_if_overdue:
        return screener.refresh(automatic=True, only_if_overdue=True)
    return screener.refresh(automatic=True)


@router.get('/annual-accounts')
def annual_cursor():
    return annual_updates.cursor()


@router.post('/annual-accounts')
async def annual_delivery(request: Request):
    # Seul le traitement dédié de la révision déployée peut livrer des données publiques.
    from starlette.concurrency import run_in_threadpool
    import json

    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > annual_updates.MAX_BYTES:
            raise HTTPException(413, 'Lot trop volumineux.')
        body.extend(chunk)
    try:
        return await run_in_threadpool(annual_updates.publish, json.loads(body))
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError) as exc:
        raise HTTPException(422, 'Lot annuel incohérent. Aucune modification.') from exc
