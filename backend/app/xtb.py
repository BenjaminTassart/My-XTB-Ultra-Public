"""Import de lots XTB sans conserver le classeur ni les références brutes."""
from datetime import date
import uuid

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select

from . import db, ledger


class Lot(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    reference: str = Field(pattern=r'^[0-9]{1,24}$')
    symbol: str = Field(pattern=r'^[A-Z0-9-]{1,10}(\.(PA|DE|AS|MI|MC))?$')
    quantity: float = Field(gt=0, le=1e12)
    purchase_date: date
    entry_price: float = Field(gt=0, le=1e12)
    fees: float = Field(ge=0, le=1e12)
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
        return self


class Batch(BaseModel):
    model_config = ConfigDict(extra='forbid')
    rows: list[Lot] = Field(min_length=1, max_length=50)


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
                buy = openings.get(ident)
                if (not buy or buy['day'] != day or buy['fees'] != lot.fees
                        or any(current[k] != v for k, v in values.items())):
                    raise HTTPException(409, f'Ligne {i} : lot déjà importé avec des valeurs différentes.')
            else:
                if any(all(p[k] == v for k, v in values.items())
                       and openings.get(key, {}).get('day') in (None, day)
                       for key, p in existing.items()):
                    raise HTTPException(409, f'Ligne {i} : achat similaire déjà présent. Vérifie le lot.')
                c.execute(db.positions.insert().values(id=ident, **values))
                ledger.opening(c, ident, values, lot.purchase_date, lot.fees)
                created += 1
            sales = [e for e in events if e['kind'] == 'SELL']
            if lot.close_date and not sales:
                sale = dict(id=str(uuid.uuid5(uuid.UUID(ident), 'sale')), position_id=ident,
                            kind='SELL', day=lot.close_date.isoformat(), price=lot.close_price,
                            quantity=lot.quantity, fees=0)
                c.execute(db.ledger.insert().values(**sale))
                sold += 1
            elif sales and (not lot.close_date or len(sales) != 1
                            or sales[0]['quantity'] != lot.quantity or sales[0]['fees'] != 0
                            or sales[0]['day'] != lot.close_date.isoformat()
                            or sales[0]['price'] != lot.close_price):
                raise HTTPException(409, f'Ligne {i} : vente incompatible avec le journal.')
            elif current:
                skipped += 1
    return dict(created=created, sold=sold, skipped=skipped)
