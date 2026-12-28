"""Valorisation de fin de journée, indépendante des cours en direct et des alertes."""
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
import math

from . import cash, ledger, providers, runtime, service, us_session, validation
from .cache import cached
from .errors import ProviderError

DAY = timedelta(days=1)


# Fermetures complètes publiées par les places (liens dans le README).
# Garder les anciennes années distinctes du calendrier du screener.
US = {
    2022: {'01-17', '02-21', '04-15', '05-30', '06-20', '07-04', '09-05', '11-24', '12-26'},
    2023: {'01-02', '01-16', '02-20', '04-07', '05-29', '06-19', '07-04', '09-04', '11-23', '12-25'},
    2024: {'01-01', '01-15', '02-19', '03-29', '05-27', '06-19', '07-04', '09-02', '11-28', '12-25'},
    2025: {'01-01', '01-09', '01-20', '02-17', '04-18', '05-26', '06-19', '07-04', '09-01', '11-27', '12-25'},
    **us_session.HOLIDAYS,
}
PARIS = {2026: {'01-01', '04-03', '04-06', '05-01', '12-25'},
         2027: {'01-01', '03-26', '03-29'}}
XETRA = {year: days | {'12-24', '12-31'} for year, days in PARIS.items()}
TORONTO = {
    2026: {'01-01', '02-16', '04-03', '05-18', '07-01', '08-03', '09-07', '10-12', '12-25', '12-28'},
    2027: {'01-01', '02-15', '03-26', '05-24', '07-01', '08-02', '09-06', '10-11', '12-27', '12-28'},
}
MARKETS = {'.PA': PARIS, '.DE': XETRA, '.TO': TORONTO}


def session(symbol, day):
    """Ne pas confondre un trou en semaine avec une fermeture de marché."""
    suffix = providers.suffix(symbol)
    holidays = MARKETS.get(suffix, {}) if suffix in providers.FOREIGN_SUFFIX else US
    while day.weekday() >= 5 or day.isoformat()[5:] in holidays.get(day.year, ()):
        day -= DAY
    return day


def closes(symbol, end, *, daily_quote=False):
    last = session(symbol, end)
    # Une bougie chargée en séance peut porter la bonne date tout en étant provisoire.
    cutoff = datetime.combine(last, time(22), timezone.utc).timestamp()
    try:
        data = service.get_history(symbol, closed_after=cutoff, expected=last.isoformat())
        prices = {} if data['stale'] or data['symbol'] != symbol else {
            row[0]: row[4] for row in data['points'] if row[0] <= last.isoformat()}
    except ProviderError:
        prices = {}
    # Si la série de la place étrangère tarde à paraître, sa cotation
    # quotidienne datée est utilisable seulement une fois la séance terminée.
    if daily_quote and last == end == validation.today() and end.isoformat() not in prices:
        try:
            q, stale = service.get_quote(symbol)
            if (not stale and q.get('symbol') == symbol and q.get('market_time') == end.isoformat()
                    and q.get('fetched_at', 0) >= cutoff and q.get('source') == 'alphavantage'
                    and q.get('currency') == providers.guess_currency(symbol)):
                prices[end.isoformat()] = q['price']
        except ProviderError:
            pass
    return prices


def exchange(frm, to, start, end):
    try:
        if start == end:
            fx = service.historical_fx(frm, to, end)
            return {} if fx['stale'] else {fx['date']: fx['rate']}
        start -= DAY * 7
        key = f'fx:range:{frm}:{to}:{start}:{end}'
        prices, stale = cached(key, 86400, lambda: providers.fx_series(frm, to, start, end))
        return {} if stale else prices
    except ProviderError:
        return {}


def amounts_on(lots, entries, day):
    """Rejouer les ventes et les frais jusqu'au soir inclus, même pour les lots clôturés."""
    held = []
    for p in lots:
        if p['purchase_date'] and p['purchase_date'] > day:
            continue
        moves = [m for m in p['movements'] if m['day'] <= day]
        sold = sum(ledger.decimal(m['quantity']) for m in moves if m['kind'] == 'SELL')
        held.append(dict(p, quantity=ledger.decimal(p['initial_quantity']) - sold, movements=moves))
    balances = cash.by_account([e for e in entries if e['day'] <= day], held)
    return held, balances


class Prices:
    def __init__(self, lots, entries, start, end, currencies):
        # Un historique par symbole détenu au moins un soir de la période.
        symbols = sorted({p['symbol'] for p in lots
                          if (not p['purchase_date'] or p['purchase_date'] <= end.isoformat())
                          and (p['quantity'] or any(m['kind'] == 'SELL' and m['day'] > start.isoformat()
                                                    for m in p['movements']))})
        def load(symbol):
            fallback = start == end and providers.is_foreign(symbol) and providers.guess_currency(symbol)
            return closes(symbol, end, daily_quote=bool(fallback))

        self.prices = dict(zip(symbols, runtime.batch(load, symbols)))
        units = {'GBP' if p['currency'] == 'GBX' else p['currency'] for p in lots}
        units.update(e['currency'] for e in entries)
        pairs = sorted((unit, target) for unit in units for target in currencies if unit != target)
        self.rates = dict(zip(pairs, runtime.batch(lambda pair: exchange(*pair, start, end), pairs)))

    def rate(self, unit, currency, day):
        if unit == currency:
            return Decimal(1)
        series = self.rates.get((unit, currency), {})
        for offset in range(8):
            value = validation.number(series.get((day - offset * DAY).isoformat()))
            if value is not None and value > 0:
                return ledger.decimal(value)
        raise ValueError('change')

    def value(self, held, balances, day, currency):
        shares, money = Decimal(0), Decimal(0)
        for p in held:
            if not p['quantity']:
                continue
            symbol, unit = p['symbol'], p['currency']
            expected = providers.guess_currency(symbol)
            if expected and unit != expected:
                raise ValueError('devise')
            close = self.prices.get(symbol, {}).get(session(symbol, day).isoformat())
            if validation.number(close) is None or close <= 0:
                raise ValueError('cours')
            if unit == 'GBX':
                close, unit = ledger.decimal(close) / 100, 'GBP'
            shares += p['quantity'] * ledger.decimal(close) * self.rate(unit, currency, day)
        for (_, unit), amount in balances.items():
            if amount:
                money += amount * self.rate(unit, currency, day)
        if not all(math.isfinite(float(v)) for v in (shares, money, shares + money)):
            raise ValueError('montant')
        return float(shares), float(money) if balances else None
