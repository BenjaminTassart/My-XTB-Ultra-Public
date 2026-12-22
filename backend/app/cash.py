"""Soldes par devise à partir du début d'une journée UTC."""
from datetime import date
from decimal import Decimal
from typing import Literal
import uuid

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete

from . import db, ledger


class Entry(BaseModel):
    day: date
    currency: Literal['EUR', 'USD', 'GBP', 'CAD', 'CHF', 'JPY']
    kind: Literal['OPEN', 'DEPOSIT', 'WITHDRAW']
    amount: Decimal = Field(ge=0, max_digits=16, decimal_places=4, allow_inf_nan=False)


def record(body):
    day = body.day.isoformat()
    if day > db.today() or (body.kind != 'OPEN' and not body.amount):
        raise HTTPException(422, 'Date future ou montant nul.')
    with ledger.lock:
        opening = next((e for e in db.records(db.cash)
                        if e['currency'] == body.currency and e['kind'] == 'OPEN'), None)
        if body.kind == 'OPEN':
            if opening:
                raise HTTPException(409, 'Solde initial déjà renseigné.')
        elif not opening or day < opening['day']:
            raise HTTPException(409, 'Renseigne un solde initial à cette date ou avant.')
        row = dict(body.model_dump(mode='json'), id=str(uuid.uuid4()),
                   amount=format(body.amount.quantize(Decimal('0.0001')), 'f'))
        with db.engine.begin() as c:
            c.execute(db.cash.insert().values(**row))
        return row


def remove(ident):
    with ledger.lock:
        rows = db.records(db.cash)
        row = next((e for e in rows if e['id'] == ident), None)
        if not row:
            raise HTTPException(404, 'Mouvement introuvable.')
        if row['kind'] == 'OPEN' and any(e['currency'] == row['currency'] and
                                         e['id'] != ident for e in rows):
            raise HTTPException(409, 'Retire d’abord les dépôts et retraits de cette devise.')
        with db.engine.begin() as c:
            c.execute(delete(db.cash).where(db.cash.c.id == ident))
        return {'ok': True}


def balances(entries, lots):
    starts = {e['currency']: e['day'] for e in entries if e['kind'] == 'OPEN'}
    totals = dict.fromkeys(starts, Decimal(0))
    for e in entries:
        totals[e['currency']] += Decimal(e['amount']) * (-1 if e['kind'] == 'WITHDRAW' else 1)
    d = ledger.decimal
    for p in lots:
        unit = p['currency']
        currency = 'GBP' if unit == 'GBX' else unit
        if currency not in starts:
            continue
        start = starts[currency]
        net = Decimal(0)
        if p['purchase_date'] and p['purchase_date'] >= start:
            net -= d(p['initial_quantity']) * d(p['entry_price']) + d(p['fees'])
        for m in p['movements']:
            if m['day'] >= start:
                qty = d(m['quantity']) if m['kind'] == 'SELL' else 1
                net += qty * d(m['price']) - d(m['fees'])
        totals[currency] += net / (100 if unit == 'GBX' else 1)
    return {code: float(value) for code, value in totals.items()}
