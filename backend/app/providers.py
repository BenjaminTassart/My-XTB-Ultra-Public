"""Appels aux API de donnees (Financial Modeling Prep + Alpha Vantage en secours pour le prix)."""
import re

import requests
from . import network

from . import runtime

from . import config, quota, validation
from .errors import ProviderError

TIMEOUT = 15
FMP_BASE = "https://financialmodelingprep.com/stable"
AV_BASE = "https://www.alphavantage.co/query"

# Suffixe Yahoo/FMP -> suffixe Alpha Vantage (teste : .PA -> .PAR ; les autres sont a confirmer)
AV_SUFFIX = {".PA": ".PAR", ".L": ".LON", ".DE": ".DEX", ".TO": ".TRT"}
# Bourses hors Etats-Unis (non couvertes par l'offre gratuite FMP d'apres le test de l'etape 0)
FOREIGN_SUFFIX = set(AV_SUFFIX) | {".T", ".HK", ".AS", ".MI", ".MC", ".SW", ".ST", ".OL", ".CO",
                                   ".HE", ".VI", ".BR", ".LS", ".AX", ".KS", ".SS", ".SZ",
                                   ".NS", ".BO", ".SA", ".MX", ".TW"}


# Devise de cotation deduite du suffixe (pour les bourses ou seul le prix est disponible)
CURRENCY_BY_SUFFIX = {".PA": "EUR", ".DE": "EUR", ".AS": "EUR", ".MI": "EUR", ".MC": "EUR", ".BR": "EUR",
                      ".LS": "EUR", ".HE": "EUR", ".VI": "EUR", ".TO": "CAD", ".SW": "CHF", ".ST": "SEK",
                      ".CO": "DKK", ".OL": "NOK", ".T": "JPY", ".HK": "HKD", ".AX": "AUD"}
# (.L absent expres : la Bourse de Londres cote en pence, la devise serait trompeuse)
FX_URL = "https://api.frankfurter.dev/v1/latest"  # taux de la BCE, gratuit, sans cle


def suffix(symbol):
    m = re.search(r"\.[A-Z]+$", symbol)
    return m.group(0) if m else ""


def guess_currency(symbol):
    return CURRENCY_BY_SUFFIX.get(suffix(symbol))


def is_foreign(symbol):
    return suffix(symbol) in FOREIGN_SUFFIX and not config.FMP_COVERS_WORLD


def _norm(k):
    return re.sub(r"[^a-z0-9]", "", str(k).lower())


def _flat(*dicts):
    out = {}
    for d in dicts:
        if isinstance(d, dict):
            for k, v in d.items():
                if v is not None:
                    out.setdefault(_norm(k), v)
    return out


def _pick(flat, *names):
    for n in names:
        v = flat.get(_norm(n))
        if isinstance(v, (int, float)) and validation.number(v) is not None:
            return v
    return None


def _text(flat, *names):
    for n in names:
        v = flat.get(_norm(n))
        if isinstance(v, str) and v.strip():
            return v.strip()
    return None


# ------------------------------------------------------------------ appel HTTP commun
def _get(provider, url, params):
    key = config.FMP_API_KEY if provider == "fmp" else config.ALPHAVANTAGE_API_KEY
    if not key:
        raise ProviderError("config", provider,
                            f"Clé d'API « {provider} » absente : ajoute-la dans les variables d'environnement.")
    quota.check(provider)
    quota.hit(provider)
    try:
        r = runtime.request(provider, network.get, url, metered=True, params={**params, "apikey": key}, timeout=TIMEOUT)
    except requests.RequestException as e:
        raise ProviderError("reseau", provider, "Le fournisseur de données ne répond pas.") from e

    if r.status_code == 429:
        quota.exhaust(provider, 'HTTP 429 : limite de requêtes, durée non précisée.', retry_seconds=300)
        raise ProviderError("quota", provider, quota.message(provider))
    if r.status_code == 401:
        raise ProviderError("config", provider, "Clé d'API refusée par le fournisseur.")
    if r.status_code in (402, 403):
        raise ProviderError("payant", provider,
                            "Cette donnée n'est pas incluse dans l'offre gratuite pour ce titre.")
    if r.status_code == 404:
        raise ProviderError("inconnu", provider, "Titre introuvable.")
    if r.status_code >= 400:
        raise ProviderError("reseau", provider, f"Erreur du fournisseur (HTTP {r.status_code}).")
    try:
        data = r.json()
    except ValueError as e:
        raise ProviderError("reseau", provider, "Réponse illisible du fournisseur.") from e

    if isinstance(data, dict):
        msg = data.get("Error Message") or data.get("Information") or data.get("Note")
        if isinstance(msg, str):
            safe = msg
            for secret in (config.FMP_API_KEY, config.ALPHAVANTAGE_API_KEY):
                if secret:
                    safe = safe.replace(secret, '[clé masquée]')
            safe = re.sub(r'https?://\S+', '[lien masqué]', safe)
            safe = safe[:1000]
            low = msg.lower()
            if any(w in low for w in ("rate limit", "per day", "per minute", "credits", "too many", "per second", "request per second", "requests per second")):
                short_limit = any(w in low for w in ('per minute', 'per second', 'frequency'))
                quota.exhaust(provider, safe, retry_seconds=300 if short_limit else None)
                raise ProviderError("quota", provider, quota.message(provider))
            if any(w in low for w in ("premium", "subscription", "upgrade", "plan")):
                raise ProviderError("payant", provider,
                                    "Cette donnée n'est pas incluse dans l'offre gratuite pour ce titre.")
            if "invalid" in low:
                raise ProviderError("inconnu", provider, "Titre introuvable.")
            raise ProviderError("reseau", provider, "Le fournisseur a renvoyé une erreur.")
    return data


def _first(data, provider="fmp"):
    if isinstance(data, list) and data and isinstance(data[0], dict):
        return data[0]
    raise ProviderError("inconnu", provider, "Titre introuvable.")


def _fmp(path, **params):
    return _get("fmp", FMP_BASE + path, params)


# ------------------------------------------------------------------ FMP
def _instrument(data, symbol):
    row = _first(data)
    if row.get('symbol', symbol) != symbol:
        raise ProviderError('reseau', 'fmp', 'Symbole incorrect dans la réponse du fournisseur.')
    return row


def fmp_quote(symbol):
    f = _flat(_first(_fmp("/quote", symbol=symbol)))
    price = _pick(f, "price")
    if price is None:
        raise ProviderError("inconnu", "fmp", "Titre introuvable.")
    return validation.check_quote({
        "symbol": f.get("symbol"), "currency": f.get("currency"),
        "market_time": validation.market_time(f.get("timestamp")),
        "source": "fmp", "price": price,
        "change": _pick(f, "change"),
        "changePercent": _pick(f, "changePercentage", "changesPercentage"),
        "dayLow": _pick(f, "dayLow"), "dayHigh": _pick(f, "dayHigh"),
        "yearLow": _pick(f, "yearLow"), "yearHigh": _pick(f, "yearHigh"),
        "volume": _pick(f, "volume"), "marketCap": _pick(f, "marketCap"),
        "name": _text(f, "name"), "exchange": _text(f, "exchange"),
    }, symbol)


def fmp_profile(symbol):
    f = _flat(_instrument(_fmp("/profile", symbol=symbol), symbol))
    currency = _text(f, "currency")
    if currency and not re.fullmatch('[A-Z]{3}', currency):
        raise ProviderError('reseau', 'fmp', 'Devise du profil incorrecte.')
    return {
        "cik": f.get("cik") if f.get("symbol") == symbol else None,
        "name": _text(f, "companyName"), "logo": _text(f, "image"),
        "sector": _text(f, "sector"), "industry": _text(f, "industry"),
        "country": _text(f, "country"), "currency": _text(f, "currency"),
        "exchange": _text(f, "exchangeFullName", "exchange"),
        "website": _text(f, "website"), "description": _text(f, "description"),
    }


# Indicateurs affiches sur la fiche : (cle, libelle, type d'affichage, noms possibles chez FMP)
INDICATORS = [
    ("per", "PER", "ratio", ["priceToEarningsRatioTTM", "peRatioTTM", "priceEarningsRatioTTM"]),
    ("peg", "PEG", "ratio", ["priceToEarningsGrowthRatioTTM", "priceEarningsToGrowthRatioTTM",
                             "pegRatioTTM", "forwardPriceToEarningsGrowthRatioTTM"]),
    ("pb", "P/B", "ratio", ["priceToBookRatioTTM", "pbRatioTTM", "priceBookValueRatioTTM"]),
    ("dividendYield", "Dividende", "percent", ["dividendYieldTTM", "dividendYieldPercentageTTM"]),
    ("netMargin", "Marge nette", "percent", ["netProfitMarginTTM", "netIncomeMarginTTM"]),
    ("debtToEbitda", "Dette nette / EBITDA", "ratio", ["netDebtToEBITDATTM", "debtToEbitdaTTM"]),
    ("roic", "ROIC", "percent", ["returnOnInvestedCapitalTTM"]),
    ("operatingMargin", "Marge opérationnelle", "percent", ["operatingProfitMarginTTM"]),
    ("payout", "Taux de distribution", "percent", ["dividendPayoutRatioTTM"]),
    ("fcfYield", "Rendement du flux de trésorerie disponible", "percent", ["freeCashFlowYieldTTM"]),
    ("evEbitda", "EV / EBITDA", "ratio", ["evToEBITDATTM", "enterpriseValueMultipleTTM"]),
    ("liquidity", "Liquidité générale", "ratio", ["currentRatioTTM"]),
    ("roe", "ROE", "percent", ["returnOnEquityTTM", "roeTTM"]),
]


def fmp_metrics(symbol):
    available, errors = [], []
    for path in ('/key-metrics-ttm', '/ratios-ttm'):
        try:
            available.append(_instrument(_fmp(path, symbol=symbol), symbol))
        except ProviderError as e:
            errors.append(e)
    if not available:
        raise errors[0]
    f = _flat(*available)
    return [{"key": k, "label": label, "kind": kind, "value": _pick(f, *names)}
            for k, label, kind, names in INDICATORS]


# ------------------------------------------------------------------ Alpha Vantage
def av_ticker(symbol):
    sfx = suffix(symbol)
    return symbol[:-len(sfx)] + AV_SUFFIX[sfx] if sfx in AV_SUFFIX else symbol


def av_history(symbol):
    ticker = av_ticker(symbol)
    data = _get("alphavantage", AV_BASE, {
        "function": "TIME_SERIES_DAILY", "symbol": ticker, "outputsize": "compact",
    })
    meta = data.get("Meta Data") if isinstance(data, dict) else None
    if not isinstance(meta, dict) or meta.get("2. Symbol") != ticker:
        raise ProviderError("reseau", "alphavantage", "Historique absent ou symbole incorrect.")
    series = data.get("Time Series (Daily)")
    if not isinstance(series, dict):
        raise ProviderError("reseau", "alphavantage", "Séances quotidiennes indisponibles.")
    fields = ("1. open", "2. high", "3. low", "4. close", "5. volume")
    points = [[date, *(row.get(field) for field in fields)]
              for date, row in series.items() if isinstance(row, dict)]
    result = validation.history(points, "alphavantage")[-100:]
    if len(result) < 2:
        raise ProviderError("reseau", "alphavantage", "Historique insuffisant pour tracer le graphique.")
    return result


def av_quote(symbol):
    av_symbol = av_ticker(symbol)
    data = _get("alphavantage", AV_BASE, {"function": "GLOBAL_QUOTE", "symbol": av_symbol})
    g = data.get("Global Quote") if isinstance(data, dict) else None
    if not isinstance(g, dict) or not g.get("05. price"):
        raise ProviderError("inconnu", "alphavantage", "Titre introuvable.")

    if g.get("01. symbol") not in (av_symbol, symbol):
        raise ProviderError("reseau", "alphavantage", "Symbole de cotation incorrect.")

    def num(k):
        try:
            return float(str(g.get(k)).removesuffix("%") if k == "10. change percent" else g.get(k))
        except (TypeError, ValueError):
            return None

    return validation.check_quote({
        "symbol": symbol, "currency": guess_currency(symbol),
        "market_time": validation.market_time(trading_day=g.get("07. latest trading day")),
        "source": "alphavantage", "price": num("05. price"), "change": num("09. change"),
        "changePercent": num("10. change percent"), "dayLow": num("04. low"),
        "dayHigh": num("03. high"), "yearLow": None, "yearHigh": None,
        "volume": num("06. volume"), "marketCap": None, "name": None, "exchange": None,
    }, symbol)


# ------------------------------------------------------------------ historique des prix (FMP)
def fmp_history(symbol):
    """Bougies journalieres, ordre croissant : [date, ouverture, haut, bas, cloture, volume]."""
    data = _fmp("/historical-price-eod/full", symbol=symbol)
    rows = data if isinstance(data, list) else (data.get("historical") if isinstance(data, dict) else None)
    if not rows:
        raise ProviderError("inconnu", "fmp", "Historique introuvable pour ce titre.")
    pts = []
    for r in rows:
        if not isinstance(r, dict) or r.get("symbol", symbol) != symbol:
            continue
        pts.append([r.get(k) for k in ("date", "open", "high", "low", "close", "volume")])
    if not pts:
        raise ProviderError("inconnu", "fmp", "Historique introuvable pour ce titre.")
    return validation.history(pts, "fmp")[-1300:]  # environ 5 ans


# ------------------------------------------------------------------ taux de change (Frankfurter / BCE)
def fx_rate(frm, to, day=None):
    url = FX_URL if day is None else FX_URL.rsplit('/', 1)[0] + '/' + day.isoformat()
    try:
        r = runtime.request('fx', network.get, url, params={"base": frm, "symbols": to}, timeout=TIMEOUT)
    except requests.RequestException as e:
        raise ProviderError("reseau", "fx", "Taux de change indisponible pour le moment.") from e
    if r.status_code in (404, 422):
        raise ProviderError("inconnu", "fx", "Devise non prise en charge.")
    if r.status_code >= 400:
        raise ProviderError("reseau", "fx", "Taux de change indisponible pour le moment.")
    try:
        d = r.json()
        return validation.check_fx({"from": d["base"], "to": to, "rate": d["rates"][to],
                                    "date": d.get("date")}, frm, to)
    except (ValueError, KeyError, TypeError) as e:
        raise ProviderError("inconnu", "fx", "Devise non prise en charge.") from e


def fx_series(frm, to, start, end):
    """Un appel Frankfurter par paire, sans montant ni détail du journal."""
    url = FX_URL.rsplit('/', 1)[0] + f'/{start}..{end}'
    try:
        r = runtime.request('fx', network.get, url, params={'base': frm, 'symbols': to}, timeout=TIMEOUT)
        if r.status_code != 200:
            raise ValueError
        data = r.json()
        if data['base'] != frm or not isinstance(data['rates'], dict):
            raise ValueError
        rates = {}
        for label, row in data['rates'].items():
            day = validation.day(label)
            rate = validation.number(row.get(to)) if isinstance(row, dict) else None
            if day and start <= day <= end and rate and rate > 0:
                rates[day.isoformat()] = rate
        if not rates:
            raise ValueError
        return rates
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        raise ProviderError('reseau', 'fx', 'Série de taux historiques indisponible.') from exc
