"""Banc local sans clé, compte utilisateur, base de données ni accès externe."""
import argparse
import asyncio
import json
import math
import time
import tracemalloc

from aiohttp import ClientSession, WSMsgType, web

SYMBOLS = ("AAA", "BBB", "CCC", "DDD", "EEE")


def accept(tick, latest, now):
    symbol = tick.get("symbol")
    price, stamp = tick.get("price"), tick.get("timestamp")
    if (symbol not in SYMBOLS or type(price) not in (int, float)
            or not math.isfinite(price) or price <= 0 or type(stamp) is not int
            or not 0 <= now - stamp <= 5000 or stamp <= latest.get(symbol, 0)):
        return False
    latest[symbol] = stamp
    return True


async def measure(count, hz, seconds):
    symbols = SYMBOLS[:count]
    rounds = hz * seconds
    received = emitted = payload_in = payload_out = 0
    latest, pending = {}, {}
    viewers = []

    async def provider(request):
        ws = web.WebSocketResponse(compress=False)
        await ws.prepare(request)
        if await ws.receive_json() != list(symbols):
            await ws.close(code=1008)
            return ws
        start = time.monotonic()
        for i in range(rounds):
            await asyncio.sleep(max(0, start + i / hz - time.monotonic()))
            for name in symbols:
                await ws.send_json(dict(symbol=name, price=100 + i % 20 / 100,
                                        timestamp=time.time_ns() // 1_000_000, source="simulation"))
        await asyncio.sleep(max(0, start + seconds - time.monotonic()))
        await ws.close()
        return ws

    async def viewer(request):
        ws = web.WebSocketResponse(compress=False)
        await ws.prepare(request)
        viewers.append(ws)
        async for _ in ws:
            pass
        return ws

    async def read(ws):
        total = 0
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                raise RuntimeError("Déconnexion inattendue du lecteur")
            total += len(msg.data.encode())
        return total

    app = web.Application()
    app.router.add_get("/source", provider)
    app.router.add_get("/viewer", viewer)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    try:
        await web.TCPSite(runner, "127.0.0.1", 0).start()
        base = f"ws://127.0.0.1:{runner.addresses[0][1]}"
        async with ClientSession(trust_env=False) as session:
            readers = []
            for _ in range(2):
                client = await session.ws_connect(base + "/viewer")
                readers.append(asyncio.create_task(read(client)))
            async with session.ws_connect(base + "/source") as upstream:
                await upstream.send_json(symbols)
                async for msg in upstream:
                    received += 1
                    payload_in += len(msg.data.encode())
                    tick = msg.json()
                    if tick["symbol"] in symbols and accept(tick, latest, time.time_ns() // 1_000_000):
                        pending[tick["symbol"]] = tick
                    # La source de test produit exactement hz groupes par seconde.
                    if received % (count * hz) == 0:
                        packet = json.dumps(list(pending.values()))
                        for ws in viewers:
                            await ws.send_str(packet)
                        payload_out += len(packet.encode())
                        emitted += len(pending)
                        pending.clear()
            for ws in viewers:
                await ws.close()
            totals = await asyncio.gather(*readers)
            if totals != [payload_out] * 2 or received != rounds * count or emitted != seconds * count:
                raise RuntimeError("Flux incomplet ou cotations rejetées")
            return dict(symbols=count, hz=hz, seconds=seconds, ticks=received,
                        input_bytes=payload_in, bytes_per_viewer=payload_out, viewers=len(totals))
    finally:
        await runner.cleanup()


async def run(seconds):
    for count, hz in ((1, 1), (3, 5), (5, 20)):
        tracemalloc.start()
        start, cpu = time.perf_counter(), time.process_time()
        result = await asyncio.wait_for(measure(count, hz, seconds), seconds + 10)
        elapsed = time.perf_counter() - start
        used = time.process_time() - cpu
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        print(json.dumps(dict(result, wall_s=round(elapsed, 2), cpu_s=round(used, 3),
                              peak_python_kib=round(peak / 1024))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=15, choices=range(2, 61))
    asyncio.run(run(parser.parse_args().seconds))
