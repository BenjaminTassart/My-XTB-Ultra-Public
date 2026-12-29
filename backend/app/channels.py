"""Canaux facultatifs. Les secrets ne quittent jamais le transport HTTPS."""
import hashlib
from http.client import HTTPSConnection
import json
import os
import re
import threading
import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, StrictBool
from sqlalchemy import and_, or_, select, update

from . import db

Channel = Literal["discord", "ntfy"]
locks = {"discord": threading.Lock(), "ntfy": threading.Lock()}


class Preferences(BaseModel, extra="forbid"):
    enabled: StrictBool
    details: StrictBool = False


def destination(name):
    if name == "discord":
        url = os.getenv("DISCORD_WEBHOOK_URL", "")
        if re.fullmatch(r"https://discord\.com/api/webhooks/[0-9]{15,22}/[A-Za-z0-9_-]{30,200}", url):
            return url.removeprefix("https://discord.com"), ""
    else:
        topic = os.getenv("NTFY_TOPIC", "")
        token = os.getenv("NTFY_TOKEN", "")
        if (re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", topic) and topic.lower() not in {"app", "docs", "file", "v1", "static"}
                and re.fullmatch(r"[a-zA-Z0-9_-]{0,256}", token)):
            return topic, token
    return None


def post(name, target, message):
    address, token = target
    headers = {"Content-Type": "application/json"}
    if name == "discord":
        host, path = "discord.com", address + "?wait=true"
        body = {"content": message, "allowed_mentions": {"parse": []}}
    else:
        host, path = "ntfy.sh", "/"
        body = {"topic": address, "message": message}
        if token:
            headers["Authorization"] = "Bearer " + token
    # Hôtes fixes, aucune redirection, ni journalisation des URL ou corps de réponse.
    conn = HTTPSConnection(host, timeout=3)
    try:
        conn.request("POST", path, json.dumps(body).encode(), headers)
        with conn.getresponse() as response:
            delay = response.getheader("Retry-After", "")
            return response.status, int(delay) if re.fullmatch(r"[0-9]{1,7}", delay) else 60
    finally:
        conn.close()


def load(name):
    target = destination(name)
    row = db.cache_get("channel:" + name)
    state = json.loads(row[0]) if row else {}
    # Toute nouvelle destination exige une nouvelle activation explicite.
    fingerprint = hashlib.sha256(target[0].encode()).hexdigest() if target else None
    if not target or state.get("target") != fingerprint:
        state = dict(target=fingerprint, enabled=False, details=False)
    return target, state


def public(state):
    return dict(configured=bool(state["target"]), enabled=state["enabled"],
                details=state["details"], last=state.get("last"))


def batch(state):
    e = db.alert_events.c
    stamp, ident = state["cursor"]
    with db.engine.connect() as conn:
        return conn.execute(select(db.alert_events).where(or_(
            e.triggered_at > stamp, and_(e.triggered_at == stamp, e.id > ident)
        )).order_by(e.triggered_at, e.id).limit(20)).all()


def content(events, details):
    if not events:
        return "My XTB Ultra · Test de notification."
    if not details:
        return "My XTB Ultra · Seuil atteint. Consulte tes alertes dans l’application."
    lines = [f"{e.symbol} · {e.price:g} {e.currency}" for e in events]
    return "My XTB Ultra · Alertes\n" + "\n".join(lines)


def deliver(name, test=False):
    key = "channel:" + name
    with locks[name]:
        target, state = load(name)
        if not state["enabled"]:
            if test:
                raise HTTPException(409, "Configure et active ce canal avant le test.")
            return
        now = time.time()
        if now < state.get("after", 0):
            if test:
                raise HTTPException(429, "Canal en pause. Réessaie plus tard.")
            return
        events = [] if test else batch(state)
        if not test and not events:
            return

        # Réserver le lot avant le POST, même si deux processus le voient en même temps.
        previous = json.dumps(state)
        state["after"] = now + 30
        reserved = json.dumps(state)
        with db.engine.begin() as conn:
            changed = conn.execute(update(db.cache).where(
                db.cache.c.key == key, db.cache.c.payload == previous
            ).values(payload=reserved, fetched_at=now))
            if not changed.rowcount:
                if test:
                    raise HTTPException(409, "Canal occupé. Actualise les réglages.")
                return

        try:
            code, delay = post(name, target, content(events, state["details"]))
        except Exception:
            # Livraison incertaine après un délai dépassé. Aucun renvoi automatique.
            code, delay = 0, 0
        ok = 200 <= code < 300
        retry = bool(events and (code == 429 or 500 <= code < 600)
                     and state.get("retry") != events[0].id)
        if code == 429 or retry:
            state["after"] = now + max(60, delay)
        if retry:
            state["retry"] = events[0].id
        elif events:
            state.pop("retry", None)
            state["cursor"] = [events[-1].triggered_at, events[-1].id]
        status = "Accepté" if ok else (f"Refus HTTP {code}" if code else "Livraison incertaine")
        if retry:
            status += " · un nouvel essai prévu"
        state["last"] = dict(at=now, test=test, status=status, ok=ok)
        with db.engine.begin() as conn:
            conn.execute(update(db.cache).where(db.cache.c.key == key, db.cache.c.payload == reserved)
                         .values(payload=json.dumps(state), fetched_at=time.time()))
        return public(state)


def dispatch(result):
    for name in locks:
        if not destination(name):
            continue
        try:
            outcome = deliver(name)
            if outcome and not outcome["last"]["ok"]:
                result["warnings"].append(name + " · " + outcome["last"]["status"])
        except Exception:
            result["warnings"].append(name + " · canal indisponible")
    return result


def router(require_code):
    routes = APIRouter(prefix="/api/channels", dependencies=[Depends(require_code)])

    @routes.get("")
    def list_channels():
        return {name: public(load(name)[1]) for name in locks}

    @routes.put("/{name}")
    def configure(name: Channel, body: Preferences):
        with locks[name]:
            target, state = load(name)
            if body.enabled and not target:
                raise HTTPException(409, "Configuration serveur absente ou invalide.")
            if not state["enabled"] or not body.enabled:
                state["cursor"] = [time.time(), ""]
                state.pop("retry", None)
            state.update(enabled=body.enabled, details=body.enabled and body.details)
            db.cache_set("channel:" + name, json.dumps(state))
            return public(state)

    @routes.post("/{name}/test")
    def test_channel(name: Channel):
        return deliver(name, test=True)

    return routes
