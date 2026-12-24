"""Historique par lot d'achat. Les quantités d'origine restent immuables après une vente."""
from datetime import date
from decimal import Decimal
import threading
import uuid
from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import AfterValidator, BaseModel, Field, model_validator
from sqlalchemy import select

from . import db

lock = threading.RLock()


def _portfolio_name(value):
    name = ' '.join(value.split())
    if not name or not name.isprintable():
        raise ValueError('Nom de portefeuille invalide.')
    return name


PortfolioName = Annotated[str, Field(max_length=48), AfterValidator(_portfolio_name)]


def decimal(value):
    return Decimal(str(value))


class Movement(BaseModel):
    kind: Literal['SELL', 'DIVIDEND']
    day: date
    quantity: float | None = Field(default=None, gt=0, le=1e12, allow_inf_nan=False)
    price: float = Field(gt=0, le=1e12, allow_inf_nan=False)
    fees: float = Field(default=0, ge=0, le=1e12, allow_inf_nan=False)

    @model_validator(mode='after')
    def validate_fields(self):
        if self.day.isoformat() > db.today():
            raise ValueError('Date future.')
        if (self.kind == 'SELL') != (self.quantity is not None):
            raise ValueError('La quantité est obligatoire uniquement pour une vente.')
        if self.kind == 'DIVIDEND' and self.fees > self.price:
            raise ValueError('Frais supérieurs au dividende.')
        return self


def events(c, ident):
    return [dict(row) for row in c.execute(select(db.ledger).where(
        db.ledger.c.position_id == ident).order_by(db.ledger.c.day, db.ledger.c.id)).mappings()]


def summarize(position, entries):
    initial = decimal(position['quantity'])
    opening = next((e for e in entries if e['kind'] == 'BUY'), {})
    fees = decimal(opening.get('fees', 0))
    cost = initial * decimal(position['entry_price']) + fees
    remaining, proceeds, dividends = initial, Decimal(0), Decimal(0)
    for e in entries:
        if e['kind'] == 'SELL':
            count = decimal(e['quantity'])
            remaining -= count
            proceeds += count * decimal(e['price']) - decimal(e['fees'])
        elif e['kind'] == 'DIVIDEND':
            dividends += decimal(e['price']) - decimal(e['fees'])
    if remaining < 0:
        raise HTTPException(409, 'La vente dépasse la quantité détenue.')
    basis = cost * remaining / initial
    return {**position, 'initial_quantity': float(initial), 'quantity': float(remaining),
            'purchase_date': opening.get('day'), 'fees': float(fees),
            'remaining_cost': float(basis), 'realized': float(proceeds - (cost - basis)),
            'dividends': float(dividends), 'movements': [e for e in entries if e['kind'] != 'BUY']}


def imported_purchases(c, symbols):
    p, e = db.positions, db.ledger
    query = select(p.c.id, p.c.symbol, p.c.quantity, p.c.entry_price, p.c.currency,
                   e.c.day, e.c.fees).join(e, e.c.position_id == p.c.id).where(
                       e.c.kind == 'BUY', p.c.symbol.in_(symbols))
    return {tuple(row[1:]) for row in c.execute(query) if uuid.UUID(row.id).version == 5}


def lots(symbol=None):
    positions = select(db.positions)
    entries = select(db.ledger).order_by(db.ledger.c.day, db.ledger.c.id)
    if symbol is not None:
        positions = positions.where(db.positions.c.symbol == symbol)
        entries = entries.where(db.ledger.c.position_id.in_(
            select(db.positions.c.id).where(db.positions.c.symbol == symbol)))
    with lock, db.engine.begin() as c:
        grouped = {}
        for e in c.execute(entries).mappings():
            grouped.setdefault(e['position_id'], []).append(dict(e))
        return [summarize(p, grouped.get(p['id'], [])) for p in c.execute(positions).mappings()]


def opening(c, ident, position, day, fees):
    if any(e['kind'] != 'BUY' for e in events(c, ident)):
        raise HTTPException(409, 'Retire les opérations avant de modifier cet achat.')
    c.execute(db.ledger.delete().where(db.ledger.c.position_id == ident))
    c.execute(db.ledger.insert().values(id=ident, position_id=ident, kind='BUY',
              day=day.isoformat() if day else None, fees=fees,
              price=position['entry_price'], quantity=position['quantity']))


def record(ident, body):
    with lock, db.engine.begin() as c:
        pos = c.execute(select(db.positions).where(db.positions.c.id == ident).with_for_update()).mappings().first()
        if not pos:
            raise HTTPException(404, 'Position introuvable.')
        entries = events(c, ident)
        row = dict(body.model_dump(mode='json'), id=str(uuid.uuid4()), position_id=ident)
        purchased = summarize(pos, entries)['purchase_date']
        if purchased and row['day'] < purchased:
            raise HTTPException(409, 'Cette opération précède l’achat.')
        summarize(pos, entries + [row])
        c.execute(db.ledger.insert().values(**row))
        return row
