"""Soldes par portefeuille et devise à partir du début d'une journée UTC."""
from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
import uuid

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select, update

from . import db, ledger


Amount = Annotated[Decimal, Field(ge=0, max_digits=16, decimal_places=4, allow_inf_nan=False)]


class Entry(BaseModel):
    day: date
    currency: Literal['EUR', 'USD', 'GBP', 'CAD', 'CHF', 'JPY']
    kind: Literal['OPEN', 'DEPOSIT', 'WITHDRAW']
    amount: Amount
    portfolio_name: ledger.PortfolioName = 'Principal'


class Share(BaseModel):
    name: ledger.PortfolioName
    amount: Amount


class Allocation(BaseModel):
    shares: list[Share] = Field(min_length=1)
    flows: dict[str, ledger.PortfolioName]


def amount_text(amount):
    return format(amount.quantize(Decimal('0.0001')), 'f')


def record(body):
    day = body.day.isoformat()
    if day > db.today() or (body.kind != 'OPEN' and not body.amount):
        raise HTTPException(422, 'Date future ou montant nul.')
    with ledger.lock, db.engine.begin() as c:
        openings = c.execute(select(db.cash).where(db.cash.c.kind == 'OPEN',
                             db.cash.c.currency == body.currency)).mappings().all()
        if any(e['portfolio_name'] is None for e in openings):
            raise HTTPException(409, 'Répartis d’abord le solde commun de cette devise.')
        opening = next((e for e in openings if e['portfolio_name'] == body.portfolio_name), None)
        if body.kind == 'OPEN':
            if opening:
                raise HTTPException(409, 'Solde initial déjà renseigné pour ce portefeuille.')
        elif not opening or day < opening['day']:
            raise HTTPException(409, 'Renseigne un solde initial à cette date ou avant.')
        row = dict(body.model_dump(mode='json'), id=str(uuid.uuid4()), amount=amount_text(body.amount))
        c.execute(db.cash.insert().values(**row))
        return row


def remove(ident):
    with ledger.lock, db.engine.begin() as c:
        row = c.execute(select(db.cash).where(db.cash.c.id == ident)).mappings().first()
        if not row:
            raise HTTPException(404, 'Mouvement introuvable.')
        if row['kind'] == 'OPEN' and c.execute(select(db.cash.c.id).where(
                db.cash.c.currency == row['currency'], db.cash.c.portfolio_name == row['portfolio_name'],
                db.cash.c.id != ident)).first():
            raise HTTPException(409, 'Retire d’abord les dépôts et retraits de cette devise.')
        c.execute(delete(db.cash).where(db.cash.c.id == ident))
        return {'ok': True}


def allocate(ident, body):
    """Ventiler un solde commun sans modifier le total ni les références XTB."""
    parts = {s.name: s.amount for s in body.shares}
    if len(parts) != len(body.shares):
        raise HTTPException(422, 'Un seul montant par portefeuille.')
    with ledger.lock, db.engine.begin() as c:
        opening = c.execute(select(db.cash).where(db.cash.c.id == ident,
                            db.cash.c.portfolio_name.is_(None), db.cash.c.kind == 'OPEN')
                            .with_for_update()).mappings().first()
        if not opening:
            raise HTTPException(409, 'Solde commun introuvable ou déjà réparti. Actualise la page.')
        unit = opening['currency']
        rows = c.execute(select(db.cash).where(db.cash.c.currency == unit,
                         db.cash.c.id != ident)).mappings().all()
        if (any(e['portfolio_name'] is not None or e['kind'] == 'OPEN' for e in rows)
                or set(body.flows) != {r['id'] for r in rows} or not set(body.flows.values()) <= parts.keys()):
            raise HTTPException(409, 'Vérifie la destination de chaque dépôt et retrait puis actualise si nécessaire.')
        currencies = ['GBP', 'GBX'] if unit == 'GBP' else [unit]
        names = set(c.scalars(select(db.positions.c.portfolio_name)
                    .where(db.positions.c.currency.in_(currencies))))
        if not names <= parts.keys():
            raise HTTPException(409, 'Inclus chaque portefeuille détenant cette devise, même si sa part est nulle.')
        if sum(parts.values()) != Decimal(opening['amount']):
            raise HTTPException(422, 'La somme des parts doit correspondre exactement au solde initial.')
        for i, (name, amount) in enumerate(parts.items()):
            fields = dict(portfolio_name=name, amount=amount_text(amount))
            if i == 0:
                c.execute(update(db.cash).where(db.cash.c.id == ident).values(**fields))
            else:
                c.execute(db.cash.insert().values(id=str(uuid.uuid4()), day=opening['day'],
                          kind='OPEN', currency=unit, **fields))
        for key, name in body.flows.items():
            c.execute(update(db.cash).where(db.cash.c.id == key).values(portfolio_name=name))
    return {'ok': True}


def by_account(entries, lots):
    # Une devise non répartie conserve exactement l'ancien calcul tous lots confondus.
    starts = {(e['portfolio_name'], e['currency']): e['day'] for e in entries if e['kind'] == 'OPEN'}
    totals = defaultdict(Decimal)
    for e in entries:
        key = e['portfolio_name'], e['currency']
        totals[key] += Decimal(e['amount']) * (-1 if e['kind'] == 'WITHDRAW' else 1)
    d = ledger.decimal
    for p in lots:
        unit = p['currency']
        currency = 'GBP' if unit == 'GBX' else unit
        name = None if (None, currency) in starts else p['portfolio_name']
        key = name, currency
        if key not in starts:
            continue
        start = starts[key]
        net = Decimal(0)
        if p['purchase_date'] and p['purchase_date'] >= start:
            net -= d(p['initial_quantity']) * d(p['entry_price']) + d(p['fees'])
        for m in p['movements']:
            if m['day'] >= start:
                qty = d(m['quantity']) if m['kind'] == 'SELL' else 1
                net += qty * d(m['price']) - d(m['fees'])
        totals[key] += net / (100 if unit == 'GBX' else 1)
    return totals


def combined(totals):
    result = defaultdict(Decimal)
    for (_, currency), value in totals.items():
        result[currency] += value
    return {code: float(value) for code, value in result.items()}


def balances(entries, lots):
    return combined(by_account(entries, lots))
