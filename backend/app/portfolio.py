"""Portefeuille et alertes : prix en cache, jamais de déclenchement sur cache périmé."""
import hashlib
from datetime import date, datetime, timezone
from . import cash, channels, ledger, xtb
import json
import threading
import time
import uuid
import math
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import insert, update, delete, select

from . import config, db, operations, service, providers, validation, runtime
from .errors import ProviderError

check_lock = threading.Lock()
recovery_lock = threading.Lock()


class Assignment(BaseModel):
    name: ledger.PortfolioName


class PositionIn(BaseModel):
    symbol: str = Field(max_length=15)
    quantity: float | None = Field(default=None, gt=0, le=1e12, allow_inf_nan=False)
    amount: float | None = Field(default=None, gt=0, le=1e12, allow_inf_nan=False)
    entry_price: float = Field(ge=0, le=1e12, allow_inf_nan=False)
    currency: Literal['EUR', 'USD', 'CAD', 'GBP', 'GBX', 'CHF', 'JPY'] = 'USD'
    purchase_date: date | None = None
    fees: float = Field(default=0, ge=0, le=1e12, allow_inf_nan=False)
    exchange_rate: float | None = Field(default=None, gt=0, le=1e6, allow_inf_nan=False)

    @model_validator(mode='after')
    def purchase(self):
        if self.purchase_date and self.purchase_date.isoformat() > db.today():
            raise ValueError('Date future.')
        if (self.quantity is None) == (self.amount is None):
            raise ValueError('Saisir soit une quantité, soit un montant investi.')
        if self.amount is not None and self.entry_price <= 0:
            raise ValueError('Le prix unitaire doit être positif pour calculer la quantité.')
        return self


class NewPosition(PositionIn):
    portfolio_name: ledger.PortfolioName = 'Principal'


class PurchaseBatch(BaseModel):
    portfolio_name: ledger.PortfolioName = 'Principal'
    rows: list[PositionIn] = Field(min_length=1, max_length=50)


class AlertIn(BaseModel):
    daily: bool = Field(default=False, strict=True)

    @model_validator(mode='after')
    def validate_drop(self):
        if self.daily and self.direction == 'below' and self.threshold >= 100:
            raise ValueError('La baisse doit être inférieure à 100 %.')
        return self

    recurring: bool = Field(default=False, strict=True)
    symbol: str = Field(max_length=15)
    threshold: float = Field(gt=0, le=1e12, allow_inf_nan=False)
    direction: Literal['above', 'below']
    currency: Literal['EUR', 'USD', 'CAD', 'GBP', 'GBX', 'CHF', 'JPY'] = 'USD'


class ThresholdMove(AlertIn):
    previous: float = Field(gt=0, le=1e12, allow_inf_nan=False)
    daily: Literal[False] = False


class SubscriptionIn(BaseModel):
    endpoint: str = Field(max_length=2048)
    keys: dict[str, str]

    @field_validator('endpoint')
    @classmethod
    def safe_endpoint(cls, value):
        u = urlsplit(value)
        host = u.hostname or ''
        allowed = (host in {'fcm.googleapis.com', 'updates.push.services.mozilla.com', 'web.push.apple.com'}
                   or host.endswith('.notify.windows.com'))
        if u.scheme != 'https' or not allowed or u.port not in (None, 443) or u.username or u.password:
            raise ValueError('Service de notifications non pris en charge.')
        return value

    @field_validator('keys')
    @classmethod
    def valid_keys(cls, value):
        import base64
        for name, length in [('p256dh', 65), ('auth', 16)]:
            raw = value.get(name, '')
            if len(raw) > 100 or len(base64.urlsafe_b64decode(raw + '=' * (-len(raw) % 4))) != length:
                raise ValueError('Clé de notification invalide.')
        return {k: value[k] for k in ('p256dh', 'auth')}


class NotificationTestIn(BaseModel):
    subscription: SubscriptionIn
    test_id: uuid.UUID


def registered_device(body: SubscriptionIn):
    ident = hashlib.sha256(body.endpoint.encode()).hexdigest()
    with db.engine.connect() as c:
        row = c.execute(select(db.subscriptions).where(db.subscriptions.c.id == ident)).mappings().first()
    if row:
        saved = json.loads(row['payload'])
        if saved.get('endpoint') == body.endpoint and saved.get('keys') == body.keys:
            return dict(row)
    return None


_test_lock = threading.Lock()
_recent_tests = {}


def reserve_notification_test(ident):
    # Limite locale indépendante de la diffusion des alertes de prix.
    with _test_lock:
        now = time.monotonic()
        for key in list(_recent_tests):
            if now - _recent_tests[key] >= 60:
                del _recent_tests[key]
        if ident in _recent_tests or len(_recent_tests) >= 20:
            raise HTTPException(429, 'Attends une minute avant un nouvel essai.')
        _recent_tests[ident] = now


def push_ready():
    return bool(config.VAPID_PUBLIC_KEY and config.VAPID_PRIVATE_KEY and config.VAPID_SUBJECT)


def native_currency(symbol):
    if providers.suffix(symbol) == '.L':
        raise HTTPException(400, 'La devise des cotations de Londres reste à confirmer : titre non pris en charge ici.')
    guessed = providers.guess_currency(symbol)
    if guessed:
        return guessed
    quote, _ = service.get_quote(symbol)
    if quote.get('currency'):
        return quote['currency']
    profile, _ = service.get_profile(symbol)
    currency = profile.get('currency')
    if not currency:
        raise HTTPException(400, 'Devise de cotation indisponible pour ce titre.')
    return currency


def normalize_position(body, symbol, native):
    quantity = body.quantity if body.amount is None else body.amount / body.entry_price
    rate, info = 1.0, None
    if body.currency != native:
        if 'GBX' in (body.currency, native):
            raise HTTPException(400, 'Conversion livre/pence non prise en charge.')
        if body.exchange_rate is not None:
            rate = body.exchange_rate
            info = f'Taux saisi : 1 {body.currency} = {rate:g} {native}.'
        else:
            fx = service.get_fx(body.currency, native)
            if fx['stale']:
                raise HTTPException(400, 'Taux périmé : réessayer ou saisir le taux appliqué lors de l’achat.')
            rate = fx['rate']
            info = f"Conversion au taux du {fx.get('date') or 'jour'} : 1 {body.currency} = {rate:g} {native}. Estimation pour un achat passé."
    elif body.exchange_rate not in (None, 1):
        raise HTTPException(400, 'Le taux doit être 1 lorsque les deux devises sont identiques.')
    price = body.entry_price * rate
    if not math.isfinite(quantity) or not 0 < quantity <= 1e12 or not math.isfinite(price) or not 0 <= price <= 1e12:
        raise HTTPException(400, 'Quantité ou prix calculé hors limites.')
    return {'symbol': symbol, 'quantity': quantity, 'entry_price': price, 'currency': native}, info


def converted(price, frm, to):
    if frm == to:
        return price, False, None
    data = service.get_fx(frm, to)
    return price * data['rate'], data['stale'], data['date']


def load_quotes(symbols):
    symbols = list(dict.fromkeys(symbols))

    def load(symbol):
        try:
            return service.get_quote(symbol)
        except ProviderError as error:
            return error

    return dict(zip(symbols, runtime.batch(load, symbols)))


def totals(items, balances, convert):
    complete = all(p['value'] is not None for p in items)
    subtotal = sum(p['value'] for p in items if p['value'] is not None)
    cash_total, cash_stale = 0, False
    for unit, amount in balances.items():
        if not amount:
            continue
        try:
            value, stale, _ = convert(amount, unit)
        except ProviderError:
            cash_total = None
            break
        cash_total += value
        cash_stale |= stale
    return {'balances': balances, 'cash_total': cash_total, 'cash_stale': cash_stale,
            'net_value': subtotal + cash_total if complete and cash_total is not None else None,
            'total': subtotal if complete else None, 'subtotal': subtotal,
            'complete': complete, 'stale': any(p['stale'] for p in items)}


def portfolio(currency, portfolio_name=None):
    with ledger.lock:
        positions = ledger.lots()
        entries = sorted(db.records(db.cash), key=lambda e: e['day'], reverse=True)
    if portfolio_name is not None:
        positions = [p for p in positions if p['portfolio_name'] == portfolio_name]
        entries = [e for e in entries if e['portfolio_name'] == portfolio_name]
    amounts = cash.by_account(entries, positions)
    quotes = load_quotes(p['symbol'] for p in positions if p['quantity'])
    rates = {}

    def convert(amount, unit):
        # Un même taux pour les lots, les soldes individuels et le total.
        if unit not in rates:
            try:
                rates[unit] = converted(1, unit, currency)
            except ProviderError as exc:
                rates[unit] = exc
        if isinstance(rates[unit], ProviderError):
            raise rates[unit]
        rate, stale, day = rates[unit]
        return amount * rate, stale, day

    items, grouped = [], {}
    for p in positions:
        row = {**p, 'value': None, 'stale': False}
        items.append(row)
        grouped.setdefault(p['portfolio_name'], []).append(row)
        if not p['quantity']:
            row.update(value=0, unrealized=0, gain_pct=None)
            continue
        try:
            result = quotes[p['symbol']]
            if isinstance(result, ProviderError):
                raise result
            q, stale = result
            if q.get('currency') and q['currency'] != p['currency']:
                raise ProviderError('reseau', q['source'], 'Devise différente de celle de la position.')
            gain = float(ledger.decimal(q['price']) * ledger.decimal(p['quantity']) - ledger.decimal(p['remaining_cost']))
            row.update(unrealized=gain, gain_pct=gain / p['remaining_cost'] * 100 if p['remaining_cost'] else None)
            value, fx_stale, fx_date = convert(q['price'] * p['quantity'], p['currency'])
            row.update(**service.quote_info(q), fx_date=fx_date, fx_stale=fx_stale, quote_stale=stale,
                       value=value, price=q['price'], stale=stale or fx_stale)
        except ProviderError as e:
            row['error'] = e.message

    wallets = {}
    for (name, unit), amount in amounts.items():
        if name is not None:
            wallets.setdefault(name, {})[unit] = float(amount)
            grouped.setdefault(name, [])
    accounts = [dict(portfolio_name=name, **totals(lots, wallets.get(name, {}), convert))
                for name, lots in grouped.items()]
    return dict(items=items, cash=entries, currency=currency, today=db.today(), accounts=accounts,
                **totals(items, cash.combined(amounts), convert))


def send_notification(subscription, payload):
    from pywebpush import webpush
    info = json.loads(subscription['payload'])
    info.pop('subscribed_at', None)
    webpush(subscription_info=info, data=json.dumps(payload),
            vapid_private_key=config.VAPID_PRIVATE_KEY, vapid_claims={'sub': config.VAPID_SUBJECT},
            ttl=60 if 'testId' in payload else 3600, timeout=10)


def defer_remote_check(alert):
    """Ne reporte jamais la lecture d’un prix frais déjà en cache."""
    if alert.get('daily'):
        # La distance entre un prix et un pourcentage ne permet pas de reporter le contrôle.
        return False
    record = db.cache_get('quote:' + alert['symbol'])
    if not record:
        return False
    age = time.time() - record[1]
    if age < service.TTL_QUOTE or age >= 4 * 3600:
        return False
    try:
        quote = json.loads(record[0])
    except ValueError:
        return False
    if not isinstance(quote, dict) or quote.get('symbol') != alert['symbol']:
        return False
    price = validation.number(quote.get('price'))
    if not price or price < 0 or not quote.get('market_time'):
        return False
    distance = (alert['threshold'] - price) / alert['threshold']
    if alert['direction'] == 'below':
        distance = -distance
    interval = 240 if distance > .15 else 60 if distance > .05 else 30 if distance > .01 else 15
    return age < interval * 60


def event_query(ident):
    events = db.alert_events
    return select(events).where(events.c.alert_id == ident).order_by(
        events.c.triggered_at.desc(), events.c.id.desc())


def record_trigger(conn, alert, quote, when):
    # Même transaction que le changement d’état, indépendamment de la livraison push.
    events = db.alert_events
    conn.execute(insert(events).values(
        id=str(uuid.uuid4()), alert_id=alert['id'], triggered_at=when,
        symbol=alert['symbol'], direction=alert['direction'], threshold=alert['threshold'],
        daily=alert.get('daily', False), daily_change=quote.get('changePercent') if alert.get('daily') else None,
        currency=alert['currency'], price=quote['price'], market_time=quote['market_time']))
    older = event_query(alert['id']).with_only_columns(events.c.id).offset(50)
    conn.execute(delete(events).where(events.c.id.in_(older)))


@operations.track("alerts")
def check_alerts(automatic=False, *, recovery=False):
    if not check_lock.acquire(blocking=False):
        return {'busy': True}
    try:
        result = {'rearmed': 0, 'triggered': 0, 'sent': 0, 'warnings': []}
        pending = [a for a in db.records(db.alerts) if a['triggered_at'] is None or a['recurring']]
        if recovery and not pending:
            return {'recovery_skipped': True}
        adaptive = (automatic or recovery) and config.ADAPTIVE_ALERTS
        due = {a['symbol'] for a in pending if not adaptive or not defer_remote_check(a)}
        result['deferred'] = sum(a['symbol'] not in due for a in pending)
        quotes = load_quotes(a['symbol'] for a in pending if a['symbol'] in due)
        for a in pending:
            symbol = a['symbol']
            if symbol not in due:
                continue
            if isinstance(quotes[symbol], ProviderError):
                result['warnings'].append(symbol + ' : ' + quotes[symbol].message)
                continue
            q, stale = quotes[symbol]
            if stale or validation.freshness(q.get('market_time')) not in ('recent', 'daily'):
                result['warnings'].append(a['symbol'] + ' : cours périmé ou non daté, vérification reportée.')
                continue
            if q.get('currency') and q['currency'] != a['currency']:
                result['warnings'].append(a['symbol'] + ' : devise incohérente, vérification reportée.')
                continue
            price = q['price']
            change = None
            if a.get('daily'):
                change = validation.number(q.get('changePercent'))
                if change is None or change <= -100:
                    result['warnings'].append(symbol + ' : variation journalière indisponible.')
                    continue
                reached = change >= a['threshold'] if a['direction'] == 'above' else change <= -a['threshold']
            else:
                reached = price >= a['threshold'] if a['direction'] == 'above' else price <= a['threshold']
            if a['recurring']:
                # Un même cours ou une cotation plus ancienne ne peut pas ouvrir un nouveau cycle.
                stamp = datetime.fromisoformat(q['market_time'])
                observed = (stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)).timestamp()
                if a['observed_at'] is not None and observed <= a['observed_at']:
                    continue
                was_active = a['triggered_at'] is not None
                values = dict(observed_at=observed)
                if reached != was_active:
                    values.update(triggered_at=time.time() if reached else None, price=price if reached else None, daily_change=change if reached else None)
                with db.engine.begin() as c:
                    changed = c.execute(update(db.alerts).where(
                        db.alerts.c.id == a['id'], db.alerts.c.recurring.is_(True),
                        db.alerts.c.threshold == a['threshold'],
                        db.alerts.c.observed_at == a['observed_at']).values(**values))
                    if changed.rowcount and reached != was_active:
                        if reached:
                            record_trigger(c, a, q, values['triggered_at'])
                        else:
                            c.execute(delete(db.deliveries).where(db.deliveries.c.id.like(a['id'] + ':%')))
                        result['triggered' if reached else 'rearmed'] += 1
            elif reached:
                with db.engine.begin() as c:
                    when = time.time()
                    r = c.execute(update(db.alerts).where(db.alerts.c.id == a['id'],
                        db.alerts.c.threshold == a['threshold'],
                        db.alerts.c.triggered_at.is_(None)).values(triggered_at=when, price=price, daily_change=change))
                    if r.rowcount:
                        record_trigger(c, a, q, when)
                    result['triggered'] += r.rowcount
        if not push_ready():
            return channels.dispatch(result)
        subscriptions = db.records(db.subscriptions)
        sent = {r['id'] for r in db.records(db.deliveries)}
        for a in db.records(db.alerts):
            if a['triggered_at'] is None:
                continue
            for sub in subscriptions[:]:
                if a['triggered_at'] < json.loads(sub['payload']).get('subscribed_at', 0):
                    continue
                key = a['id'] + ':' + sub['id']
                if key in sent:
                    continue
                try:
                    body = f"Seuil atteint : {a['price']:g} {a['currency']} (seuil {a['threshold']:g})."
                    if a.get('daily'):
                        sign = '+' if a['direction'] == 'above' else '-'
                        body = f"Variation du jour {a['daily_change']:+g} % (seuil {sign}{a['threshold']:g} %)."
                    send_notification(sub, {'title': 'Alerte ' + a['symbol'], 'tag': a['id'],
                        'body': body})
                    with db.engine.begin() as c:
                        c.execute(insert(db.deliveries).values(id=key, sent_at=time.time()))
                    result['sent'] += 1
                except Exception as e:
                    response = getattr(e, 'response', None)
                    if response is not None and response.status_code in (404, 410):
                        subscriptions.remove(sub)
                        with db.engine.begin() as c:
                            c.execute(delete(db.subscriptions).where(db.subscriptions.c.id == sub['id']))
                    else:
                        result['warnings'].append('Notification non envoyée ; nouvel essai à la prochaine vérification.')
        return channels.dispatch(result)
    finally:
        check_lock.release()


def router(require_code, clean_symbol):
    r = APIRouter(prefix='/api', dependencies=[Depends(require_code)])

    @r.get('/portfolio')
    def get_portfolio(currency: Literal['EUR', 'USD'] = 'EUR', portfolio_name: ledger.PortfolioName | None = None):
        result = portfolio(currency, portfolio_name)
        if portfolio_name is None:
            # Un historique reste consultable après retrait du dernier lot ou solde.
            with db.engine.connect() as c:
                result['history_names'] = list(c.scalars(select(db.portfolio_values.c.portfolio_name).distinct()))
        return result

    @r.get('/portfolio/holding/{symbol}')
    def holding(symbol: str):
        """Contexte de la fiche sans lancer la valorisation des autres titres."""
        code = clean_symbol(symbol)
        positions = ledger.lots(code)
        lots = [{'portfolio': p.get('portfolio_name') or 'Principal', 'quantity': p['quantity']}
                for p in positions if p['quantity'] > 0]
        # Le graphique inclut aussi les lots soldés, sans montant ni identifiant.
        markers = []
        for position in positions:
            if position['purchase_date']:
                markers.append(dict(day=position['purchase_date'], kind='BUY'))
            markers.extend(dict(day=m['day'], kind=m['kind']) for m in position['movements']
                           if m['day'] and m['kind'] in ('SELL', 'DIVIDEND'))
        markers.sort(key=lambda m: (m['day'], m['kind']))
        a = db.alerts.c
        query = select(a.id, a.threshold, a.direction, a.currency, a.daily, a.recurring,
                       a.triggered_at).where(a.symbol == code).order_by(a.threshold, a.id)
        with db.engine.connect() as conn:
            alerts = [dict(row) for row in conn.execute(query).mappings()]
        return {'symbol': code, 'lots': lots, 'alerts': alerts, 'markers': markers}

    @r.post('/positions/{ident}/movements')
    def record_movement(ident: uuid.UUID, body: ledger.Movement):
        return ledger.record(str(ident), body)

    @r.delete('/positions/{ident}/movements/{event}')
    def remove_movement(ident: uuid.UUID, event: uuid.UUID):
        with ledger.lock, db.engine.begin() as c:
            result = c.execute(delete(db.ledger).where(db.ledger.c.position_id == str(ident),
                db.ledger.c.id == str(event), db.ledger.c.kind != 'BUY'))
            if not result.rowcount:
                raise HTTPException(404, 'Opération introuvable.')
        return {'ok': True}

    @r.post('/cash')
    def add_cash(body: cash.Entry):
        return cash.record(body)

    @r.delete('/cash/{ident}')
    def remove_cash(ident: uuid.UUID):
        return cash.remove(str(ident))

    @r.post('/cash/{ident}/allocate')
    def allocate_cash(ident: uuid.UUID, body: cash.Allocation):
        return cash.allocate(str(ident), body)

    from . import valuations

    @r.get('/valuations')
    def history(currency: Literal['EUR', 'USD'] = 'EUR', portfolio_name: ledger.PortfolioName | None = None):
        with ledger.lock, db.engine.begin() as c:
            if portfolio_name is not None:
                t = db.portfolio_values
                rows = [dict(v) for v in c.execute(select(t).where(
                    t.c.currency == currency, t.c.portfolio_name == portfolio_name)).mappings()]
                amounts = {v['day']: v['cash'] for v in rows if v['cash'] is not None}
                stored = {v['day']: v.pop('journal') for v in rows}
            else:
                rows = [dict(v) for v in c.execute(select(db.valuations)
                        .where(db.valuations.c.currency == currency)).mappings()]
                amounts = dict(c.execute(select(db.cash_values.c.day, db.cash_values.c.value)
                               .where(db.cash_values.c.currency == currency)).all())
                prefix = f'journal:{currency}:'
                stored = {key[len(prefix):]: payload for key, payload in c.execute(
                    select(db.cache.c.key, db.cache.c.payload).where(db.cache.c.key.like(prefix + '%')))}
            origins = valuations.sources(c, currency, portfolio_name)
            days = [r['day'] for r in rows if portfolio_name is not None or r['day'] in amounts or r['day'] in origins]
            checks = journal_checks(c, days, portfolio_name) if days else {}
        for row in rows:
            day = row['day']
            if day in origins:
                row['source'] = origins[day]
            if day in checks:
                previous = stored.get(day)
                row['verified'] = previous == checks[day] if previous else None
            if day in amounts:
                row['cash'] = amounts[day]
                row['net_value'] = row['value'] + row['cash']
        return {'items': sorted(rows, key=lambda v: v['day'], reverse=True)}

    @r.post('/valuations/rebuild')
    def rebuild_history(currency: Literal['EUR', 'USD'] = 'EUR', portfolio_name: ledger.PortfolioName | None = None,
                        days: int = Query(1826, ge=1, le=1827), end: date | None = None):
        return valuations.rebuild(currency, portfolio_name, days, end)

    @r.post('/valuations')
    def snapshot(currency: Literal['EUR', 'USD'] = 'EUR', portfolio_name: ledger.PortfolioName | None = None):
        return save_snapshot(currency, portfolio_name=portfolio_name)

    def save(table, body, ident=None):
        data = body.model_dump()
        data['symbol'] = clean_symbol(data['symbol'])
        # Prix d’entrée et seuil toujours exprimés dans la devise réelle de cotation.
        service.get_quote(data['symbol'])
        native = native_currency(data['symbol'])
        conversion = None
        if table is db.positions:
            data, conversion = normalize_position(body, data['symbol'], native)
            if ident is None:
                data['portfolio_name'] = body.portfolio_name
        elif data['currency'] != native:
            raise HTTPException(400, f"Pour {data['symbol']}, saisir les montants en {native}.")
        with (check_lock if table is db.alerts else ledger.lock), db.engine.begin() as c:
            if ident:
                values = {**data}
                if table is db.alerts:
                    values.update(triggered_at=None, price=None, observed_at=None, daily_change=None)
                    c.execute(delete(db.deliveries).where(db.deliveries.c.id.like(ident + ':%')))
                result = c.execute(update(table).where(table.c.id == ident).values(**values))
                if not result.rowcount:
                    raise HTTPException(404, 'Élément introuvable.')
            else:
                ident = str(uuid.uuid4())
                c.execute(insert(table).values(id=ident, **data))
            if table is db.positions:
                ledger.opening(c, ident, data, body.purchase_date, body.fees)
        return {'id': ident, 'conversion': conversion}

    @r.put('/positions/{ident}/portfolio')
    def assign_portfolio(ident: uuid.UUID, body: Assignment):
        with ledger.lock, db.engine.begin() as conn:
            changed = conn.execute(update(db.positions).where(db.positions.c.id == str(ident))
                                   .values(portfolio_name=body.name))
            if not changed.rowcount:
                raise HTTPException(404, 'Position introuvable.')
        return {'portfolio_name': body.name}

    @r.post('/positions/import-xtb')
    def import_xtb(body: xtb.Batch):
        return xtb.save(body, native_currency)

    @r.post('/positions/import')
    def import_positions(body: PurchaseBatch):
        prepared = []
        for index, row in enumerate(body.rows, 1):
            symbol = clean_symbol(row.symbol)
            if row.purchase_date is None or row.quantity is None or row.exchange_rate is not None:
                raise HTTPException(400, f'Achat {index} : date et quantité obligatoires, sans conversion.')
            service.get_quote(symbol)
            native = native_currency(symbol)
            if row.currency != native:
                raise HTTPException(400, f'Achat {index} : devise attendue pour {symbol} = {native}.')
            position, _ = normalize_position(row, symbol, native)
            ref = json.dumps([position, row.purchase_date.isoformat(), row.fees], sort_keys=True)
            ident = str(uuid.uuid5(uuid.NAMESPACE_URL, 'xtb-purchase:' + ref))
            prepared.append((ident, row, position))
        imported = 0
        with ledger.lock, db.engine.begin() as c:
            # Les imports ont un UUID v5 stable, les achats manuels un UUID v4.
            # Après édition, comparer aussi les valeurs actuelles de l'achat initial.
            existing = ledger.imported_purchases(c, {p['symbol'] for _, _, p in prepared})
            for ident, row, position in prepared:
                key = (position['symbol'], position['quantity'], position['entry_price'],
                       position['currency'], row.purchase_date.isoformat(), row.fees)
                if key in existing:
                    continue
                # Garder l'identité de l'achat indépendante de sa destination.
                stmt = db.upsert(db.positions).values(id=ident, portfolio_name=body.portfolio_name, **position)
                stmt = stmt.on_conflict_do_nothing(index_elements=['id']).returning(db.positions.c.id)
                if c.execute(stmt).scalar_one_or_none() is not None:
                    ledger.opening(c, ident, position, row.purchase_date, row.fees)
                    imported += 1
        return {'imported': imported, 'skipped': len(prepared) - imported}

    @r.post('/positions')
    def add_position(body: NewPosition):
        return save(db.positions, body)

    @r.put('/positions/{ident}')
    def edit_position(ident: uuid.UUID, body: PositionIn):
        return save(db.positions, body, str(ident))

    def remove(table, ident):
        with (ledger.lock if table is db.positions else check_lock), db.engine.begin() as c:
            if table is db.positions:
                c.execute(delete(db.ledger).where(db.ledger.c.position_id == str(ident)))
            c.execute(delete(table).where(table.c.id == str(ident)))
            if table is db.alerts:
                c.execute(delete(db.alert_events).where(db.alert_events.c.alert_id == str(ident)))
                c.execute(delete(db.deliveries).where(db.deliveries.c.id.like(str(ident) + ':%')))
        return {'ok': True}

    @r.delete('/positions/{ident}')
    def remove_position(ident: uuid.UUID):
        return remove(db.positions, ident)

    @r.get('/alerts')
    def get_alerts():
        return {'items': db.records(db.alerts), 'adaptive': config.ADAPTIVE_ALERTS,
                'checks': operations.alert_checks()}

    @r.get('/alerts/{ident}/history')
    def alert_history(ident: uuid.UUID):
        with db.engine.connect() as c:
            rows = c.execute(event_query(str(ident)).limit(50)).mappings()
            return {'items': [dict(row) for row in rows]}

    @r.post('/alerts')
    def add_alert(body: AlertIn):
        return save(db.alerts, body)

    @r.put('/alerts/{ident}')
    def edit_alert(ident: uuid.UUID, body: AlertIn):
        return save(db.alerts, body, str(ident))

    @r.patch('/alerts/{ident}/threshold')
    def move_threshold(ident: uuid.UUID, body: ThresholdMove):
        # La modification graphique ne réarme pas une alerte et ne lance aucun contrôle.
        symbol = clean_symbol(body.symbol)
        if symbol.endswith('.L') or body.threshold == body.previous:
            raise HTTPException(400, 'Modification de seuil indisponible.')
        a = db.alerts.c
        with check_lock, db.engine.begin() as conn:
            result = conn.execute(update(db.alerts).where(
                a.id == str(ident), a.symbol == symbol, a.currency == body.currency,
                a.threshold == body.previous, a.direction == body.direction,
                a.recurring == body.recurring, a.daily.is_(False), a.triggered_at.is_(None)
            ).values(threshold=body.threshold))
            if not result.rowcount:
                raise HTTPException(409, 'Alerte modifiée, déclenchée ou indisponible. Recharge les alertes.')
        return {'id': str(ident)}

    @r.delete('/alerts/{ident}')
    def remove_alert(ident: uuid.UUID):
        return remove(db.alerts, ident)

    @r.post('/alerts/check')
    def manual_check():
        return check_alerts()

    @r.post('/alerts/recover')
    def recover_alerts():
        # Garder le verrou jusqu’à la publication du statut par le décorateur.
        if not recovery_lock.acquire(blocking=False):
            return {'busy': True}
        try:
            if not operations.recovery_due(operations.alert_checks(), datetime.now(timezone.utc)):
                return {'recovery_skipped': True}
            return check_alerts(recovery=True)
        finally:
            recovery_lock.release()

    @r.get('/push/config')
    def push_config():
        return {'enabled': push_ready(), 'publicKey': config.VAPID_PUBLIC_KEY if push_ready() else None}

    @r.post('/push/subscribe')
    def subscribe(body: SubscriptionIn):
        if not push_ready():
            raise HTTPException(503, 'Notifications non configurées sur le serveur.')
        ident = hashlib.sha256(body.endpoint.encode()).hexdigest()
        with check_lock, db.engine.begin() as c:
            previous = c.execute(db.subscriptions.select().where(db.subscriptions.c.id == ident)).first()
            since = json.loads(previous.payload).get('subscribed_at', 0) if previous else time.time()
            payload = json.dumps({**body.model_dump(), 'subscribed_at': since})
            result = c.execute(update(db.subscriptions).where(db.subscriptions.c.id == ident).values(payload=payload))
            if not result.rowcount:
                c.execute(insert(db.subscriptions).values(id=ident, payload=payload))
        return {'ok': True}

    @r.post('/push/status')
    def subscription_status(body: SubscriptionIn):
        return {'subscribed': registered_device(body) is not None}

    @r.post('/push/test', status_code=202)
    def test_device(body: NotificationTestIn):
        if not push_ready():
            raise HTTPException(503, 'Notifications non configurées sur le serveur.')
        device = registered_device(body.subscription)
        if not device:
            raise HTTPException(404, 'Cet appareil n’est plus inscrit. Réactive les notifications.')
        reserve_notification_test(device['id'])
        try:
            send_notification(device, {
                'title': 'My XTB Ultra · Test',
                'body': 'Tu peux recevoir des notifications sur cet appareil.',
                'tag': 'xtb-notification-test',
                'testId': str(body.test_id),
            })
        except Exception as exc:
            status = getattr(getattr(exc, 'response', None), 'status_code', None)
            if status in (404, 410):
                raise HTTPException(410, 'Inscription expirée. Désactive puis réactive les notifications.') from None
            raise HTTPException(502, 'Envoi non confirmé par le service de notifications. Réessaie dans une minute.') from None
        return {'accepted': True}

    @r.post('/push/unsubscribe')
    def unsubscribe(body: SubscriptionIn):
        return remove(db.subscriptions, hashlib.sha256(body.endpoint.encode()).hexdigest())

    return r


def journal_events(c):
    # Le journal global des anciennes versions ne contenait aucun nom de portefeuille.
    groups = {None: []}
    positions = {row['id']: dict(row) for row in c.execute(select(db.positions)).mappings()}
    starts, openings = {}, {}

    def append(day, table, row, name):
        event = (day or '', table, row['id'], row)
        groups[None].append(event)
        if name is not None:
            groups.setdefault(name, []).append(event)

    for row in c.execute(select(db.cash)).mappings():
        event = dict(row)
        name = event.get('portfolio_name')
        if name is None:
            del event['portfolio_name']
        elif event['kind'] == 'OPEN':
            openings[name, event['currency']] = event['day']
        append(event['day'], 'cash', event, name)
    for row in c.execute(select(db.ledger)).mappings():
        ident = row['position_id']
        if row['kind'] == 'BUY':
            starts[ident] = row['day']
        append(row['day'], 'ledger', dict(row), positions.get(ident, {}).get('portfolio_name'))
    for ident, row in positions.items():
        name = row.pop('portfolio_name')
        day = starts.get(ident) or ''
        append(day, 'positions', row, name)
        unit = 'GBP' if row['currency'] == 'GBX' else row['currency']
        start = openings.get((name, unit))
        if start:
            # Un déplacement ne change le bilan global que si le suivi des espèces diffère.
            groups[None].append((max(day, start), 'cash_start', ident, start))
    return groups


def fingerprints(events, days):
    pending = sorted(events, reverse=True)
    digest = hashlib.sha256()
    checks = {}
    for day in sorted(days):
        while pending and pending[-1][0] <= day:
            digest.update(json.dumps(pending.pop(), sort_keys=True).encode())
        checks[day] = digest.hexdigest()
    return checks


def journal_checks(c, days, portfolio_name=None):
    return fingerprints(journal_events(c).get(portfolio_name, []), days)


def usable(data):
    return not data['stale'] and not data['cash_stale'] and data['net_value'] is not None


def save_snapshot(currency, automatic=False, portfolio_name=None):
    from . import valuations
    with ledger.lock:
        day = db.today()
        data = portfolio(currency, portfolio_name)
        empty = not data['items'] and not data['cash']
        if empty and automatic:
            return None
        valid = not empty and usable(data)
        if day != db.today() or (not valid and not automatic):
            raise HTTPException(409, 'Valorisation vide, incomplète ou périmée.')
        key = dict(day=day, currency=currency)
        with db.engine.begin() as c:
            events = journal_events(c)
            for account in data['accounts']:
                if not usable(account):
                    continue
                name = account['portfolio_name']
                valuations.clear_source(c, currency, name, day)
                values = dict(value=account['total'], cash=account['cash_total'] if account['balances'] else None,
                              journal=fingerprints(events.get(name, []), [day])[day])
                stmt = db.upsert(db.portfolio_values).values(**key, portfolio_name=name, **values)
                c.execute(stmt.on_conflict_do_update(index_elements=['portfolio_name', 'currency', 'day'],
                                                     set_=values))
            if portfolio_name is None and valid:
                valuations.clear_source(c, currency, None, day)
                marker = f'journal:{currency}:{day}'
                values = dict(payload=fingerprints(events[None], [day])[day], fetched_at=time.time())
                stmt = db.upsert(db.cache).values(key=marker, **values)
                c.execute(stmt.on_conflict_do_update(index_elements=['key'], set_=values))
                for table, value in [(db.valuations, data['total']), (db.cash_values, data['cash_total'])]:
                    if table is db.cash_values and not data['cash']:
                        c.execute(delete(table).where(table.c.day == day, table.c.currency == currency))
                        continue
                    stmt = db.upsert(table).values(**key, value=value)
                    c.execute(stmt.on_conflict_do_update(index_elements=['day', 'currency'],
                                                         set_={'value': value}))
        # Un autre portefeuille incomplet ne bloque pas les relevés individuels fiables.
        if not valid:
            raise HTTPException(409, 'Valorisation globale incomplète ou périmée.')
        return dict(key, value=data['total'])


@operations.track('valuation')
def daily_snapshot(automatic=True):
    result = {'updated': 0, 'warnings': []}
    for currency in ('EUR', 'USD'):
        try:
            if save_snapshot(currency, automatic=automatic):
                result['updated'] += 1
        except HTTPException as error:
            if error.status_code != 409:
                raise
            result['warnings'].append(currency)
    return result
