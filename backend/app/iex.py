"""Lecture IEX personnelle à la demande. Aucune écriture ni utilisation par les tâches."""
import asyncio
import json
import math
import re
from datetime import datetime
from time import monotonic, time

import aiohttp
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from . import access, catalog, config

router = APIRouter()
URL = "wss://stream.data.alpaca.markets/v2/iex"
_slot = asyncio.Lock()


def available(symbol):
    return bool(config.ALPACA_PERSONAL_ONLY and config.ACCESS_CODE and
                config.APCA_API_KEY_ID and config.APCA_API_SECRET_KEY and
                re.fullmatch(r"[A-Z]{1,5}", symbol) and
                catalog.ITEMS.get(symbol, {}).get("place") == "États-Unis")


def trade(row, symbol, previous, now):
    if row.get("T") != "t" or row.get("S") != symbol:
        return None
    price, stamp = row.get("p"), row.get("t")
    if type(price) not in (int, float) or not 0 < price < 1e9 or not math.isfinite(price):
        return None
    if not isinstance(stamp, str) or not re.fullmatch(
            r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,9})?Z", stamp):
        return None
    try:
        ts = datetime.fromisoformat(stamp).timestamp()
    except (ValueError, OverflowError, OSError):
        return None
    if ts <= previous or not -2 <= now - ts <= 30:
        return None
    return {"price": price, "time": ts}


def event(state, **fields):
    return "data: " + json.dumps({"state": state, **fields}) + "\n\n"


async def read(ws, symbol, request):
    stage = "connected"
    deadline = monotonic() + 12
    end = monotonic() + 300
    previous = sent = 0
    pending = None
    while True:
        try:
            access.require_code(request, None)
        except HTTPException:
            yield event("expired")
            return
        clock = monotonic()
        if clock >= end:
            yield event("finished")
            return
        if clock >= deadline:
            if stage != "reading":
                yield event("unavailable")
                return
            yield ": keepalive\n\n"
            deadline = clock + 10
        if pending and clock - sent >= 1:
            if time() - pending["time"] <= 30:
                yield event("trade", **pending)
            sent, pending = clock, None
        try:
            message = await ws.receive(timeout=1 if pending else 4)
        except asyncio.TimeoutError:
            continue
        if message.type != aiohttp.WSMsgType.TEXT:
            return
        batch = json.loads(message.data)
        if not isinstance(batch, list):
            raise ValueError()
        for row in batch:
            if not isinstance(row, dict) or row.get("T") == "error":
                yield event("refused")
                return
            if stage == "reading":
                tick = trade(row, symbol, previous, time())
                if tick:
                    previous, pending = tick["time"], tick
            elif stage == "subscription" and row.get("T") == stage and row.get("trades") == [symbol]:
                stage = "reading"
                deadline = monotonic() + 10
                yield event("waiting")
            elif row.get("T") == "success" and row.get("msg") == stage:
                if stage == "connected":
                    await ws.send_json({"action": "auth", "key": config.APCA_API_KEY_ID,
                                        "secret": config.APCA_API_SECRET_KEY})
                    stage = "authenticated"
                elif stage == "authenticated":
                    await ws.send_json({"action": "subscribe", "trades": [symbol]})
                    stage = "subscription"


async def stream(symbol, request):
    if _slot.locked():
        yield event("busy")
        return
    async with _slot:
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as client:
                async with client.ws_connect(URL, heartbeat=20, max_msg_size=262144) as ws:
                    async for item in read(ws, symbol, request):
                        yield item
        except (aiohttp.ClientError, OSError, ValueError, asyncio.TimeoutError):
            # Ne jamais renvoyer les messages d'authentification ou exceptions du fournisseur.
            yield event("unavailable")


@router.get("/api/iex/{symbol}")
async def watch(symbol: str, request: Request):
    access.require_code(request, None)
    if not available(symbol):
        raise HTTPException(404)
    if request.headers.get("sec-fetch-site") != "same-origin" or "text/event-stream" not in request.headers.get("accept", ""):
        raise HTTPException(403)
    return StreamingResponse(stream(symbol, request), media_type="text/event-stream",
                             headers={"X-Accel-Buffering": "no"})
