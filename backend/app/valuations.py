"""Relevés de clôture et rattrapage. Aucune transaction ouverte pendant les appels réseau."""
from collections import Counter
from datetime import date, datetime, timezone
import json
import threading
import time

from fastapi import HTTPException
from sqlalchemy import select

from . import closing, db, ledger, operations, portfolio

schedule_lock = threading.Lock()
CURRENCIES = ('EUR', 'USD')


def source_key(currency, name):
    return f'journal:sources:{currency}:{name or ""}'


def sources(conn, currency, name):
    raw = conn.scalar(select(db.cache.c.payload).where(db.cache.c.key == source_key(currency, name)))
    return json.loads(raw) if raw else {}


def set_sources(conn, currency, name, mapping):
    values = dict(payload=json.dumps(mapping), fetched_at=time.time())
    stmt = db.upsert(db.cache).values(key=source_key(currency, name), **values)
    conn.execute(stmt.on_conflict_do_update(index_elements=['key'], set_=values))


def clear_source(conn, currency, name, day):
    mapping = sources(conn, currency, name)
    if mapping.pop(day, None):
        set_sources(conn, currency, name, mapping)


def existing(conn, currency, name):
    if name is None:
        return set(conn.scalars(select(db.valuations.c.day).where(db.valuations.c.currency == currency)))
    table = db.portfolio_values
    return set(conn.scalars(select(table.c.day).where(table.c.currency == currency,
                                                      table.c.portfolio_name == name)))


def store(conn, name, currency, rows, checks, source):
    """Les écritures manuelles et les autres passages ont toujours priorité."""
    if not rows:
        return 0
    table = db.portfolio_values if name else db.valuations
    records = [dict(day=d, currency=currency, value=v) for d, (v, _) in rows.items()]
    if name:
        for record in records:
            day = record['day']
            record.update(portfolio_name=name, cash=rows[day][1], journal=checks[day])
    stmt = db.upsert(table).on_conflict_do_nothing().returning(table.c.day)
    inserted = set(conn.scalars(stmt, records))
    if inserted:
        if not name:
            cash_rows = [dict(day=d, currency=currency, value=rows[d][1])
                         for d in inserted if rows[d][1] is not None]
            if cash_rows:
                conn.execute(db.cash_values.insert(), cash_rows)
            conn.execute(db.cache.insert(), [dict(key=f'journal:{currency}:{d}', payload=checks[d],
                                                   fetched_at=time.time()) for d in inserted])
        mapping = sources(conn, currency, name)
        mapping.update(dict.fromkeys(inserted, source))
        set_sources(conn, currency, name, mapping)
    return len(inserted)


def state(name=None):
    lots = ledger.lots()
    entries = db.records(db.cash)
    if name:
        lots = [p for p in lots if p['portfolio_name'] == name]
        entries = [e for e in entries if e['portfolio_name'] == name]
    return lots, entries


def calculate(prices, lots, entries, dates, currency, *, allow_undated=False):
    rows, skipped = {}, Counter()
    if not allow_undated and any(not p['purchase_date'] for p in lots):
        return rows, Counter(date=len(dates))
    for day in dates:
        held, balances = closing.amounts_on(lots, entries, day)
        if not held and not balances:
            continue
        try:
            rows[day] = prices.value(held, balances, date.fromisoformat(day), currency)
        except ValueError as exc:
            skipped[str(exc)] += 1
    return rows, skipped


def due(now):
    # La date appartient au créneau prévu, même si le serveur se réveille après minuit.
    return now.date() if (now.hour, now.minute) >= (22, 17) else now.date() - closing.DAY


def scheduled(trigger):
    if not schedule_lock.acquire(blocking=False):
        return dict(busy=True, updated=0, warnings=[])
    try:
        now = datetime.now(timezone.utc)
        return run_close(due(now), trigger, automatic=True)
    finally:
        schedule_lock.release()


@operations.track('valuation')
def run_close(target, trigger, *, automatic):
    day = target.isoformat()
    result = dict(day=day, trigger=trigger, updated=0, warnings=[])
    with ledger.lock, db.engine.begin() as conn:
        lots, entries = state()
        lots = [p for p in lots if not p['purchase_date'] or p['purchase_date'] <= day]
        entries = [e for e in entries if e['day'] <= day]
        if not lots and not entries:
            return result
        groups = {None: (lots, entries)}
        for name in {r['portfolio_name'] for r in lots + entries if r['portfolio_name']}:
            groups[name] = ([p for p in lots if p['portfolio_name'] == name],
                            [e for e in entries if e['portfolio_name'] == name])
        events = portfolio.journal_events(conn)
        checks = {name: portfolio.fingerprints(events.get(name, []), [day]) for name in groups}
        pending = [(name, unit) for name in groups for unit in CURRENCIES
                   if day not in existing(conn, unit, name)]
        if not pending:
            return dict(result, recovery_skipped=True)
    same_day = day == db.today()
    prices = closing.Prices(lots, entries, target, target, CURRENCIES)
    with ledger.lock, db.engine.begin() as conn:
        current = portfolio.journal_events(conn)
        if set(current) != set(events) or any(
                portfolio.fingerprints(current.get(name, []), [day]) != checks[name] for name in groups):
            raise HTTPException(409, 'Journal modifié pendant le calcul. Réessaie.')
        for name, unit in pending:
            rows, errors = calculate(prices, *groups[name], [day], unit, allow_undated=same_day)
            if errors:
                if unit not in result['warnings']:
                    result['warnings'].append(unit)
            else:
                store(conn, name, unit, rows, checks[name], 'close' if same_day else 'reconstructed')
        result['updated'] = sum(day in existing(conn, unit, None) for unit in CURRENCIES)
    return result


def outdated(conn, currency, name, checks):
    """Seules les reconstructions invalidées peuvent être recalculées."""
    days = {day for day, source in sources(conn, currency, name).items()
            if source == 'reconstructed' and day in checks}
    if not days:
        return set()
    if name:
        t = db.portfolio_values
        saved = dict(conn.execute(select(t.c.day, t.c.journal).where(
            t.c.portfolio_name == name, t.c.currency == currency)).all())
    else:
        prefix = f'journal:{currency}:'
        saved = {k[len(prefix):]: v for k, v in conn.execute(
            select(db.cache.c.key, db.cache.c.payload).where(db.cache.c.key.like(prefix + '%')))}
    return {day for day in days if saved.get(day) != checks[day]}


def rebuild(currency, name, days, end):
    yesterday = date.fromisoformat(db.today()) - closing.DAY
    end = end or yesterday
    if end > yesterday or end < date(1999, 1, 4):
        raise HTTPException(422, 'Choisis une date passée depuis le 4 janvier 1999.')
    with ledger.lock, db.engine.begin() as conn:
        lots, entries = state(name)
        if any(not p['purchase_date'] for p in lots):
            raise HTTPException(409, 'Renseigne la date de chaque achat avant de reconstruire l’historique.')
        dates = [p['purchase_date'] for p in lots] + [e['day'] for e in entries]
        if not dates or min(dates) > end.isoformat():
            raise HTTPException(409, 'Aucun achat ni solde initial à cette date. Importe les opérations passées.')
        start = max(date.fromisoformat(min(dates)), end - (days - 1) * closing.DAY)
        wanted = [(start + i * closing.DAY).isoformat() for i in range((end - start).days + 1)]
        checks = portfolio.journal_checks(conn, wanted, name)
        recorded = existing(conn, currency, name)
        refresh = outdated(conn, currency, name, checks)
        missing = [d for d in wanted if d not in recorded or d in refresh]
    result = dict(start=wanted[0], end=wanted[-1], added=0, revised=0,
                  preserved=len(wanted) - len(missing), skipped={})
    if not missing:
        return result
    prices = closing.Prices(lots, entries, date.fromisoformat(missing[0]),
                            date.fromisoformat(missing[-1]), [currency])
    rows, skipped = calculate(prices, lots, entries, missing, currency)
    result['skipped'] = dict(skipped)
    with ledger.lock, db.engine.begin() as conn:
        if portfolio.journal_checks(conn, wanted, name) != checks:
            raise HTTPException(409, 'Journal modifié pendant le calcul. Relance la reconstruction.')
        # Remplacement atomique limité aux anciennes simulations invalidées dont
        # on possède toutes les nouvelles valeurs. Un prix absent ne supprime rien.
        revise = refresh.intersection(rows, outdated(conn, currency, name, checks))
        if revise:
            if name:
                t = db.portfolio_values
                conn.execute(t.delete().where(t.c.currency == currency, t.c.portfolio_name == name,
                                              t.c.day.in_(revise)))
            else:
                for t in (db.valuations, db.cash_values):
                    conn.execute(t.delete().where(t.c.currency == currency, t.c.day.in_(revise)))
                conn.execute(db.cache.delete().where(
                    db.cache.c.key.in_([f'journal:{currency}:{d}' for d in revise])))
        count = store(conn, name, currency, rows, checks, 'reconstructed')
        result.update(added=count - len(revise), revised=len(revise),
                      preserved=result['preserved'] + len(rows) - count)
    return result
