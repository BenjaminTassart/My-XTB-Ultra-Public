"""Import de lots XTB sans conserver le classeur ni les références brutes."""
from datetime import date
import uuid
from decimal import Decimal
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select

from . import db, ledger


class Sale(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    day: date
    quantity: float = Field(gt=0, le=1e12)
    price: float = Field(gt=0, le=1e12)


class Lot(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    reference: str = Field(pattern=r'^[0-9]{1,24}$')
    symbol: str = Field(pattern=r'^[A-Z0-9-]{1,10}(\.(PA|DE|AS|MI|MC))?$')
    quantity: float = Field(gt=0, le=1e12)
    purchase_date: date
    entry_price: float = Field(gt=0, le=1e12)
    fees: float = Field(ge=0, le=1e12)
    sales: list[Sale] = Field(default_factory=list, max_length=50)
    close_date: date | None = None
    close_price: float | None = Field(default=None, gt=0, le=1e12)

    @model_validator(mode='after')
    def dates(self):
        if (self.close_date is None) != (self.close_price is None):
            raise ValueError('Clôture incomplète.')
        if (self.close_date or self.purchase_date).isoformat() > db.today():
            raise ValueError('Date future.')
        if self.close_date and self.close_date < self.purchase_date:
            raise ValueError('Vente antérieure à l’achat.')
        if self.close_date and self.sales:
            raise ValueError('Clôture déclarée deux fois.')
        if any(s.day < self.purchase_date or s.day.isoformat() > db.today() for s in self.sales):
            raise ValueError('Date de vente invalide.')
        if sum(ledger.decimal(s.quantity) for s in self.sales) > ledger.decimal(self.quantity):
            raise ValueError('Quantité vendue supérieure au lot.')
        return self


class Flow(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    reference: str = Field(pattern=r'^[0-9]{1,24}$')
    day: date
    currency: Literal['EUR', 'USD']
    kind: Literal['DEPOSIT', 'WITHDRAW', 'DIVIDEND']
    amount: Decimal = Field(gt=0, max_digits=16, decimal_places=4)
    symbol: str | None = Field(default=None, max_length=15)
    tax: Decimal = Field(default=Decimal(0), ge=0, max_digits=16, decimal_places=4)

    @model_validator(mode='after')
    def check(self):
        if self.day.isoformat() > db.today() or self.tax > self.amount:
            raise ValueError('Date ou retenue invalide.')
        if self.kind == 'DIVIDEND':
            if not self.symbol:
                raise ValueError('Symbole manquant.')
        elif self.symbol is not None or self.tax:
            raise ValueError('Dépôt ou retrait invalide.')
        return self


class Batch(BaseModel):
    portfolio_name: ledger.PortfolioName | None = None
    model_config = ConfigDict(extra='forbid')
    rows: list[Lot] = Field(default_factory=list, max_length=50)
    flows: list[Flow] = Field(default_factory=list, max_length=50)

    @model_validator(mode='after')
    def check(self):
        if not 1 <= len(self.rows) + len(self.flows) <= 50:
            raise ValueError('Sélection de 1 à 50 éléments.')
        if len({f.reference for f in self.flows}) != len(self.flows):
            raise ValueError('Référence de trésorerie répétée.')
        return self


def save_sales(c, lot, ident, events):
    sales = list(lot.sales)
    if lot.close_date:
        sales.append(Sale(day=lot.close_date, price=lot.close_price, quantity=lot.quantity))
    wanted = {(s.day.isoformat(), s.quantity, s.price) for s in sales}
    if len(wanted) != len(sales):
        raise HTTPException(409, 'Ventes identiques ambiguës.')
    for e in events:
        if e['kind'] != 'SELL':
            continue
        key = (e['day'], e['quantity'], e['price'])
        if e['fees'] or key not in wanted:
            raise HTTPException(409, 'Les ventes ne correspondent pas au journal. Importe la période complète.')
        wanted.remove(key)
    for day, qty, price in sorted(wanted):
        key = str(uuid.uuid5(uuid.UUID(ident), f'sale:{day}:{qty}:{price}'))
        c.execute(db.ledger.insert().values(id=key, position_id=ident, kind='SELL',
                  day=day, price=price, quantity=qty, fees=0))
    return len(wanted)


def save_flow(c, flow, portfolio_name):
    key = str(uuid.uuid5(uuid.NAMESPACE_URL, 'xtb-flow:' + flow.reference))
    day = flow.day.isoformat()
    cash = c.execute(select(db.cash).where(db.cash.c.id == key)).mappings().first()
    event = c.execute(select(db.ledger).where(db.ledger.c.id == key)).mappings().first()
    conflict = HTTPException(409, 'Écriture déjà présente avec des valeurs différentes ou doublon possible.')
    if flow.kind != 'DIVIDEND':
        target = portfolio_name or 'Principal'
        row = dict(id=key, day=day, portfolio_name=target, currency=flow.currency,
                   kind=flow.kind, amount=format(flow.amount, '.4f'))
        if event or (cash and dict(cash) != row):
            raise conflict
        if cash:
            return False
        entries = c.execute(select(db.cash).where(db.cash.c.currency == flow.currency,
                                                   db.cash.c.portfolio_name == target)).mappings().all()
        if not any(e['kind'] == 'OPEN' and e['day'] <= day for e in entries):
            raise HTTPException(409, f'Initialise le solde {flow.currency} de {target} au plus tard le {day} avant cet import.')
        if any(e['day'] == day and e['kind'] == flow.kind and Decimal(e['amount']) == flow.amount
               and uuid.UUID(e['id']).version != 5 for e in entries):
            raise conflict
        c.execute(db.cash.insert().values(**row))
        return True

    candidates = []
    query = select(db.positions).where(db.positions.c.symbol == flow.symbol,
                                       db.positions.c.currency == flow.currency)
    if portfolio_name is not None:
        query = query.where(db.positions.c.portfolio_name == portfolio_name)
    for pos in c.execute(query).mappings():
        history = ledger.events(c, pos['id'])
        if not any(e['kind'] == 'BUY' and e['day'] and e['day'] <= day for e in history):
            continue
        sold = sum(ledger.decimal(e['quantity']) for e in history if e['kind'] == 'SELL' and e['day'] < day)
        if sold < ledger.decimal(pos['quantity']):
            candidates.append((pos['id'], history))
    if len(candidates) != 1:
        raise HTTPException(409, f'{flow.symbol} : le dividende exige un seul lot détenu dans cette devise à la date indiquée.')
    ident, history = candidates[0]
    row = dict(id=key, position_id=ident, kind='DIVIDEND', day=day, quantity=None,
               price=float(flow.amount), fees=float(flow.tax))
    if cash or (event and dict(event) != row):
        raise conflict
    if event:
        return False
    if any(e['kind'] == 'DIVIDEND' and e['day'] == day for e in history):
        raise conflict
    c.execute(db.ledger.insert().values(**row))
    return True


def save(batch, native_currency):
    seen = set()
    prepared = []
    units = {}
    for i, lot in enumerate(batch.rows, 1):
        if lot.reference in seen:
            raise HTTPException(409, f'Ligne {i} : référence répétée ou vente partielle.')
        seen.add(lot.reference)
        if lot.symbol not in units:
            units[lot.symbol] = native_currency(lot.symbol)
        unit = 'EUR' if '.' in lot.symbol else 'USD'
        if units[lot.symbol] != unit:
            raise HTTPException(409, f'Ligne {i} : devise de cotation incompatible.')
        ident = str(uuid.uuid5(uuid.NAMESPACE_URL, 'xtb-position:' + lot.reference))
        prepared.append((ident, lot, unit))

    created = sold = skipped = 0
    with ledger.lock, db.engine.begin() as c:
        existing = {p['id']: p for p in c.execute(select(db.positions)).mappings()}
        openings = {e['position_id']: e for e in c.execute(
            select(db.ledger).where(db.ledger.c.kind == 'BUY')).mappings()}
        for i, (ident, lot, unit) in enumerate(prepared, 1):
            values = dict(symbol=lot.symbol, quantity=lot.quantity, entry_price=lot.entry_price, currency=unit)
            day = lot.purchase_date.isoformat()
            current = existing.get(ident)
            events = ledger.events(c, ident) if current else []
            if current:
                if batch.portfolio_name is not None and current['portfolio_name'] != batch.portfolio_name:
                    raise HTTPException(409, f'Ligne {i} : lot déjà présent dans un autre portefeuille. Vérifie la destination.')
                buy = openings.get(ident)
                if (not buy or buy['day'] != day or buy['fees'] != lot.fees
                        or any(current[k] != v for k, v in values.items())):
                    raise HTTPException(409, f'Ligne {i} : lot déjà importé avec des valeurs différentes.')
            else:
                if any(all(p[k] == v for k, v in values.items())
                       and openings.get(key, {}).get('day') in (None, day)
                       for key, p in existing.items()):
                    raise HTTPException(409, f'Ligne {i} : achat similaire déjà présent. Vérifie le lot.')
                c.execute(db.positions.insert().values(id=ident, **values,
                          portfolio_name=batch.portfolio_name or 'Principal'))
                ledger.opening(c, ident, values, lot.purchase_date, lot.fees)
                created += 1
            added = save_sales(c, lot, ident, events)
            sold += added
            if current and not added:
                skipped += 1
        imported = sum(save_flow(c, flow, batch.portfolio_name) for flow in batch.flows)
        skipped += len(batch.flows) - imported
    result = dict(created=created, sold=sold, skipped=skipped)
    if batch.flows:
        result['flows'] = imported
    return result
