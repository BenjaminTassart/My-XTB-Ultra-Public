"""Réception d’un ordre à usage unique déjà autorisé dans la base de l’application."""
import hashlib
import os
import re
import time

from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import delete

from . import db, operations, portfolio, valuations
from .tasks import HOST

router = APIRouter()
PREFIX = 'scheduler:alerts:'


def consume(reference: str, prefix=PREFIX):
    if os.getenv('RENDER_EXTERNAL_HOSTNAME') != HOST or not re.fullmatch('[a-f0-9]{32}', reference):
        return None
    now = time.time()
    # La base décide du type de livraison. Un appelant ne peut ni le choisir
    # ni transformer un essai en vérification. Pas de clé durable dans pg_net.
    statement = delete(db.cache).where(
        db.cache.c.key.in_([prefix + 'delivery', prefix + 'probe']),
        db.cache.c.payload == hashlib.sha256(reference.encode()).hexdigest(),
        db.cache.c.fetched_at.between(now - 300, now + 5),
    ).returning(db.cache.c.key)
    with db.engine.begin() as conn:
        return conn.execute(statement).scalar_one_or_none()


def run():
    # Même verrou que le rattrapage à l’ouverture. Relire le statut une fois
    # le serveur réveillé, car GitHub peut avoir terminé entre-temps.
    if not portfolio.recovery_lock.acquire(blocking=False):
        return 'busy'
    try:
        last = operations.alert_checks()['last']
        if last and last['status'] in ('ok', 'warning') and 0 <= time.time() - last['at'] <= 1200:
            return 'recent'
        result = portfolio.check_alerts(recovery=True)
        if result.get('busy'):
            return 'busy'
        if result.get('recovery_skipped'):
            return 'idle'
        status = 'warning' if result.get('warnings') else 'ok'
        db.cache_set(PREFIX + 'checked', status)
        return status
    finally:
        portfolio.recovery_lock.release()


@router.post('/api/tasks/fallback-alerts', status_code=204)
def fallback(request: Request):
    key = consume(request.headers.get('x-xtb-delivery', ''))
    if key is None:
        raise HTTPException(403, 'Livraison refusée.')
    if key == PREFIX + 'probe':
        db.cache_set(PREFIX + 'tested', 'ok')
        return Response(status_code=204)
    try:
        status = run()
    except Exception:
        db.cache_set(PREFIX + 'status', 'error')
        raise
    db.cache_set(PREFIX + 'status', status)
    # La réponse HTTP est conservée par pg_net. Ne renvoyer aucune donnée.
    return Response(status_code=204)


@router.post('/api/tasks/fallback-valuation', status_code=204)
def fallback_valuation(request: Request):
    prefix = 'scheduler:valuation:'
    key = consume(request.headers.get('x-xtb-delivery', ''), prefix)
    if not key:
        raise HTTPException(403, 'Livraison refusée.')
    if key == prefix + 'probe':
        db.cache_set(prefix + 'tested', 'ok')
        return Response(status_code=204)
    try:
        result = valuations.scheduled('supabase')
        status = ('busy' if result.get('busy') else 'recent' if result.get('recovery_skipped')
                  else 'warning' if result['warnings'] else 'ok')
    except Exception:
        db.cache_set(prefix + 'status', 'error')
        raise
    db.cache_set(prefix + 'status', status)
    return Response(status_code=204)
