"""Classements descriptifs sur données déjà collectées. Aucun accès aux fournisseurs."""
import json
import math
from datetime import timedelta
from statistics import mean, stdev

from sqlalchemy import select

from . import catalog, closing, db, market_overview, us_session, validation

METHOD = 'US-1'
HORIZONS = (1, 5, 21)
CLASSES = {'GOOGL': 'GOOG', 'FOXA': 'FOX', 'NWSA': 'NWS'}
PROFILES = ('value', 'trend', 'compression', 'volume', 'rebound')
PREFIX = 'research:selection:'
DAY = timedelta(days=1)


def scale(value):
    return round(max(0, min(100, value)), 2)


def dates(end, count):
    result = []
    for _ in range(count):
        result.append(end.isoformat())
        end = closing.session('SPY', end - DAY)
    return result[::-1]


def completed(instant):
    local = instant.astimezone(us_session.NEW_YORK)
    day = local.date()
    hours = us_session.bounds(day)
    return day if hours and local >= hours[1] else closing.session('SPY', day - DAY)


def history(data, stamp, end):
    source = 'fmp' if isinstance(data, list) else data.get('source') if isinstance(data, dict) else None
    if source not in ('fmp', 'twelvedata'):
        return None
    rows = data if isinstance(data, list) else data.get('points')
    if not isinstance(rows, list):
        return None
    prices = {}
    for row in rows:
        if not isinstance(row, list) or len(row) != 6:
            continue
        day = validation.day(row[0])
        if not day or day > end or day.year not in closing.US:
            continue
        hours = us_session.bounds(day)
        if not hours or stamp < hours[1].timestamp():
            continue
        close, volume = validation.number(row[4]), validation.number(row[5])
        if day.isoformat() in prices:
            return None
        if close and 1e-10 <= close <= 1e12:
            prices[day.isoformat()] = (close, volume if volume is not None and 0 <= volume <= 1e16 else None)
    return source, prices


def inputs(instant, symbols, tracked=()):
    # Lecture par lots, sans transporter les historiques vers le navigateur.
    end = completed(instant)
    stamp = instant.timestamp()
    series, ratios = {}, {}
    cutoff = us_session.bounds(end)[1].timestamp()
    # Les anciens historiques ne servent qu'au rattrapage de sélections déjà figées.
    tracked_keys = {'history:' + s for s in tracked}
    keys = sorted({'history:' + s for s in symbols} | {'metrics:' + s for s in symbols} | tracked_keys)
    cache = db.cache.c
    with db.engine.connect() as conn:
        for i in range(0, len(keys), 100):
            group = keys[i:i+100]
            eligible = ((cache.fetched_at >= cutoff) |
                        (cache.key.like('metrics:%') & (cache.fetched_at > stamp - 86400)) |
                        cache.key.in_(tracked_keys.intersection(group)))
            for key, raw, fetched in conn.execute(select(db.cache).where(cache.key.in_(group), eligible)):
                if not 0 < fetched <= stamp:
                    continue
                kind, symbol = key.split(':')
                try:
                    data = json.loads(raw)
                except (ValueError, RecursionError):
                    continue
                if kind == 'metrics':
                    if stamp - fetched < 86400:
                        ratios[symbol] = (fetched, market_overview._values(data))
                elif record := history(data, fetched, end):
                    series[symbol] = record
    return end, series, ratios


def score(symbol, window, series, metrics):
    source, prices = series
    stamp, ratios = metrics
    scores, profiles, facts = {}, {}, {}
    for key in ('per', 'pb', 'peg', 'roe'):
        value = ratios.get(key)
        if market_overview.finite(value) and 0 < value <= 1e6:
            facts[key] = value
    if 'per' in facts and 'pb' in facts:
        scores['valuation'] = scale(100 - 1.25 * facts['per'] - 25 * facts['pb'] / 3)
    if 'peg' in facts and 'roe' in facts:
        scores['growth'] = scale(50 - 12.5 * facts['peg'] + min(50, facts['roe'] * 125))
    if 'valuation' in scores and 'growth' in scores:
        profiles['value'] = scale((scores['valuation'] + scores['growth']) / 2)

    # Une fenêtre exige toutes les séances prévues, même pour les volumes.
    tail = []
    for day in reversed(window):
        if day not in prices:
            break
        tail.append(prices[day])
    closes = [p for p, _ in reversed(tail)]
    if len(closes) >= 22:
        changes = [b / a - 1 for a, b in zip(closes, closes[1:])]
        momentum = closes[-1] / closes[-22] - 1
        vol = stdev(changes[-20:]) * math.sqrt(252)
        facts.update(return21=momentum, volatility20=vol)
        scores.update(momentum=scale(50 + 250 * momentum), risk=scale(100 * vol))
        prior = mean(closes[-21:-1])
        current = mean(closes[-20:])
        facts.update(mm20=current, previous20=prior)
        if current > prior and closes[-1] > current:
            profiles['trend'] = scale(50 + 500 * (closes[-1] / current - 1))
        draw = closes[-2] / max(closes[-21:-1]) - 1
        if draw <= -.05 and changes[-1] > 0:
            facts.update(draw=draw, bounce=changes[-1])
            profiles['rebound'] = scale(-500 * draw + 500 * changes[-1])
        if len(changes) >= 40:
            old = stdev(changes[-40:-20]) * math.sqrt(252)
            facts['previousVol'] = old
            if old > 1e-10 and vol < old:
                profiles['compression'] = scale(100 * (1 - vol / old))
        if all(v is not None for _, v in tail[:21]):
            turnover = mean(p * v for p, v in tail[:20])
            scores['liquidity'] = scale(20 * math.log10(1 + turnover / 10000))
            facts['turnover'] = turnover
            baseline = mean(v for _, v in tail[1:21])
            if baseline > 0:
                ratio = tail[0][1] / baseline
                facts['volumeRatio'] = ratio
                if ratio >= 1.5:
                    profiles['volume'] = scale(25 * ratio)
    if not scores:
        return None
    scores['quality'] = len(scores) * 20
    item = catalog.ITEMS[symbol]
    return dict(symbol=symbol, name=item['name'], sector=item['catalog_sector'], scores=scores,
                profiles=profiles, facts=facts, ratios_at=stamp, source=source if tail else None,
                date=window[-1] if tail else None, price=closes[-1] if tail else None)


def ranking(symbols, end, series, ratios):
    window = dates(end, 41)
    rows = []
    for symbol in sorted(symbols):
        row = score(symbol, window, series.get(symbol, (None, {})), ratios.get(symbol, (None, {})))
        if row:
            rows.append(row)
    return rows


def picks(rows, favorites):
    excluded = {CLASSES.get(s, s) for s in favorites}
    sectors, selected = set(), []
    eligible = [r for r in rows if 'trend' in r['profiles'] and r['sector']]
    for row in sorted(eligible, key=lambda r: (-r['profiles']['trend'], r['symbol'])):
        issuer = CLASSES.get(row['symbol'], row['symbol'])
        if issuer in excluded or row['sector'] in sectors:
            continue
        selected.append(row)
        excluded.add(issuer)
        sectors.add(row['sector'])
        if len(selected) == 3:
            break
    return selected


def schedule(day):
    targets = [day.isoformat()]
    while len(targets) <= max(HORIZONS):
        day += DAY
        if closing.session('SPY', day) == day:
            targets.append(day.isoformat())
    return targets


def evaluate(batch, series, end):
    """Référence à la clôture suivant le classement en séance. Aucun décalage des trous."""
    targets = schedule(validation.day(batch['day']))
    for row in batch['items']:
        symbol = row['symbol']
        for n in HORIZONS:
            key = str(n)
            if key in row['results'] or targets[n] > end.isoformat():
                continue
            if symbol not in series or 'SPY' not in series:
                continue
            result = {'date': targets[n]}
            for ticker, name in ((symbol, 'stock'), ('SPY', 'index')):
                source, prices = series[ticker]
                if not all(d in prices for d in targets[:n+1]):
                    break
                start = prices[targets[0]][0]
                finish = prices[targets[n]][0]
                result[name] = dict(source=source, start=start, finish=finish, change=finish / start - 1)
            else:
                result['relative'] = result['stock']['change'] - result['index']['change']
                row['results'][key] = result


def batches():
    table = db.cache
    with db.engine.connect() as conn:
        return list(conn.execute(select(table.c.key, table.c.payload)
                    .where(table.c.key.like(PREFIX + '%')).order_by(table.c.key.desc()).limit(90)))


def record(symbols):
    instant = us_session.now()
    day = instant.astimezone(us_session.NEW_YORK).date()
    if not us_session.is_open(instant) or day.year not in us_session.HOLIDAYS:
        return
    key = PREFIX + day.isoformat()
    stored = batches()
    tracked = {row['symbol'] for _, raw in stored for row in json.loads(raw)['items']
               if len(row['results']) < len(HORIZONS)}
    if tracked:
        tracked.add('SPY')
    already_selected = any(k == key for k, _ in stored)
    if already_selected and not tracked:
        return
    end, series, ratios = inputs(instant, set() if already_selected else set(symbols), tracked)
    new = None
    if not already_selected:
        chosen = picks(ranking(symbols, end, series, ratios), db.list_favorites())
        if chosen:
            new = dict(day=day.isoformat(), method=METHOD, at=instant.timestamp(),
                       items=[dict(row, results={}) for row in chosen])
    with db.engine.begin() as conn:
        if new:
            conn.execute(db.upsert(db.cache).values(key=key, payload=json.dumps(new, allow_nan=False),
                         fetched_at=instant.timestamp()).on_conflict_do_nothing(index_elements=['key']))
        for ident, raw in stored:
            batch = json.loads(raw)
            evaluate(batch, series, end)
            encoded = json.dumps(batch, allow_nan=False)
            if encoded != raw:
                # Ne jamais écraser une évaluation concurrente. Le prochain passage reprend les manques.
                conn.execute(db.cache.update().where(db.cache.c.key == ident, db.cache.c.payload == raw)
                             .values(payload=encoded))


def report(symbols):
    instant = us_session.now()
    end, series, ratios = inputs(instant, set(symbols))
    past = [json.loads(raw) for _, raw in batches()]
    for batch in past:
        targets = schedule(validation.day(batch['day']))
        batch['due'] = [n for n in HORIZONS if targets[n] <= end.isoformat()]
    return dict(method=METHOD, as_of=end.isoformat(), universe=len(symbols),
                items=ranking(symbols, end, series, ratios), past=past)
