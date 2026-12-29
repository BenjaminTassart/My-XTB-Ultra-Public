"""Assemble les donnees d'un titre (prix, profil, indicateurs) avec cache et tolerance aux pannes."""
import json
import time
from . import catalog, db, market, providers, quota, sec_metrics, validation
from .cache import cached
from .errors import ProviderError

TTL_QUOTE = 15 * 60          # durée du cache, indépendante de la cotation
TTL_PROFILE = 7 * 24 * 3600  # le profil change rarement
TTL_METRICS = 24 * 3600
TTL_HISTORY = 12 * 3600
TTL_FX = 6 * 3600


_SOURCES = {'fmp', 'alphavantage', 'twelvedata'}


def _acceptable(check):
    """Un cache invalide ne doit pas servir de secours en cas de panne."""
    def accept(data):
        try:
            check(data)
        except ProviderError:
            return False
        return True
    return accept


def get_quote(symbol):
    def checked(data):
        data = validation.check_quote(data, symbol)
        if not isinstance(data.get('source'), str) or data['source'] not in _SOURCES:
            raise ProviderError('reseau', None, 'Source de cotation inconnue.')
        expected = providers.guess_currency(symbol)
        if quota.screening() and not providers.suffix(symbol):
            expected = 'USD'
        if expected and data.get('currency') not in (None, expected):
            raise ProviderError('reseau', data['source'], 'Devise de cotation incohérente.')
        return data

    def fetch():
        data, _ = market.load(symbol, "quote")
        data = checked(data)
        if quota.screening() and validation.freshness(data.get('market_time')) == 'unknown':
            raise ProviderError('stale_quote', data['source'], 'Date du cours invérifiable.')
        return {**data, 'fetched_at': time.time()}

    q, stale = cached(f"quote:{symbol}", TTL_QUOTE, fetch, accept=_acceptable(checked))
    return q, stale or validation.freshness(q.get('market_time')) in ('unknown', 'old')


def quote_info(q):
    return {'market_time': q.get('market_time'), 'fetched_at': q.get('fetched_at'),
            'quote_source': q['source'], 'freshness': validation.freshness(q.get('market_time'))}


def get_profile(symbol):
    fetch = market.primary(symbol).profile
    if fetch is None:
        return {}, False
    return cached(f"profile:{symbol}", TTL_PROFILE, lambda: fetch(symbol))


def get_metrics(symbol):
    if catalog.is_etf(symbol):
        return [], False
    fetch = market.primary(symbol).metrics
    if fetch is None:
        return [], False
    try:
        return cached(f"metrics:{symbol}", TTL_METRICS, lambda: fetch(symbol))
    except ProviderError as e:
        previous = db.cache_get(f'metrics:{symbol}')
        if previous and e.kind in ('payant', 'inconnu'):
            return json.loads(previous[0]), True
        raise


def get_history(symbol, *, closed_after=None, expected=None):
    source = market.primary(symbol)
    key = f"history:{symbol}" if source.name == "fmp" else f"history:{source.name}:{symbol}"

    def checked(data):
        # Ancien format du cache FMP.
        if isinstance(data, list):
            data = {'points': data, 'source': 'fmp'}
        if (not isinstance(data, dict) or data.get('symbol', symbol) != symbol
                or not isinstance(data.get('source'), str) or data['source'] not in _SOURCES):
            raise ProviderError('reseau', None, 'Historique incompatible.')
        return {'points': validation.history(data.get('points'), data['source']), 'source': data['source']}

    def fetch():
        points, provider = market.load(symbol, "history")
        return checked({"points": points, "source": provider})

    def check_cache(data):
        result = checked(data)
        if expected and result['points'][-1][0] < expected:
            raise ProviderError('reseau', result['source'], 'Dernière séance manquante.')

    data, stale = cached(key, TTL_HISTORY, fetch, accept=_acceptable(check_cache),
                         fetched_after=closed_after)
    return {"symbol": symbol, **checked(data), "stale": stale}


def historical_fx(frm, to, day):
    if frm == to:
        return dict(rate=1.0, date=day.isoformat(), stale=False, to=to, **{'from': frm})

    def checked(data):
        result = validation.check_fx(data, frm, to)
        if not 0 <= (day - validation.day(result['date'])).days <= 7:
            raise ProviderError('reseau', 'fx', 'Date du taux historique incompatible.')
        return result

    key = f'fx:history:{frm}:{to}:{day.isoformat()}'
    ttl = TTL_FX if day == validation.today() else 30 * 86400
    data, stale = cached(key, ttl, lambda: checked(providers.fx_rate(frm, to, day)), accept=_acceptable(checked))
    return {**checked(data), 'stale': stale}


def get_fx(frm, to):
    if frm == to:
        return {"from": frm, "to": to, "rate": 1.0, "date": None}
    def checked(data):
        return validation.check_fx(data, frm, to)

    data, stale = cached(f"fx:{frm}:{to}", TTL_FX, lambda: checked(providers.fx_rate(frm, to)),
                         accept=_acceptable(checked))
    data = checked(data)
    return {**data, 'stale': stale or validation.fx_expired(data)}


def _warn(e):
    return {"code": e.kind, "message": e.message}


def summary(symbol):
    """Version legere pour la liste des favoris (ne leve jamais d'erreur)."""
    out = {"symbol": symbol}
    try:
        q, stale = get_quote(symbol)
    except ProviderError as e:
        out["error"] = _warn(e)
        return out
    out.update(**quote_info(q), price=q["price"], change=q["change"], changePercent=q["changePercent"],
               name=q.get("name") or catalog.ITEMS.get(symbol, {}).get("name"), stale=stale, limited=q["source"] != "fmp",
               currency=q.get("currency") or providers.guess_currency(symbol))
    try:
        p, _ = get_profile(symbol)
        out["name"] = p.get("name") or out["name"]
        out["logo"] = p.get("logo")
        out["currency"] = out.get("currency") or p.get("currency")
    except ProviderError as e:
        out["warning"] = _warn(e)
    return out


def stock(symbol, use_sec=False):
    q, stale = get_quote(symbol)
    # Le classement exige un cours FMP récent et une capitalisation en USD.
    screening = quota.screening()
    if screening and stale:
        raise ProviderError('stale_quote', 'fmp', 'Cours trop ancien ou sans date vérifiable.')
    if screening and (q['source'] != 'fmp' or not q.get('marketCap')
                      or q.get('currency') not in (None, 'USD')):
        raise ProviderError('inconnu', 'fmp', 'Source ou capitalisation en USD indisponible.')
    quote_stale = stale
    warnings = []
    profile, indicators = {}, []
    indicators_stale = False
    try:
        profile, s = get_profile(symbol)
        stale = stale or s
    except ProviderError as e:
        if screening:
            raise
        warnings.append({**_warn(e), 'section': 'profile'})
    if screening and (stale or profile.get('currency') not in (None, 'USD')):
        raise ProviderError('inconnu', 'fmp', 'Profil périmé ou devise incompatible.')
    try:
        indicators, s = get_metrics(symbol)
        indicators_stale = s
        stale = stale or s
    except ProviderError as e:
        if screening:
            raise
        warnings.append({**_warn(e), 'section': 'indicators'})
    limited = q["source"] != "fmp"
    if not indicators and not catalog.is_etf(symbol):
        indicators = [{'key': k, 'label': label, 'kind': kind, 'value': None}
                      for k, label, kind, _ in providers.INDICATORS]
    metrics_source, metrics_note, metrics_url = 'FMP', None, None
    market_cap, cap_label = q['marketCap'], 'Capitalisation'
    currency = q.get('currency') or profile.get('currency') or providers.guess_currency(symbol)
    cik = sec_metrics.CIKS.get(symbol)
    if not cik and profile.get('country') == 'US':
        cik = sec_metrics.normalized_cik(profile.get('cik'))
    sec_keys = {'per', 'netMargin', 'roe', 'pb', 'dividendYield'}
    if (use_sec and not catalog.is_etf(symbol) and cik and currency == 'USD' and q['price'] > 0
            and (market_cap is None or any(i['key'] in sec_keys and i['value'] is None for i in indicators))):
        try:
            backup = sec_metrics.calculate(symbol, q['price'], cik)
            original = any(i['value'] is not None for i in indicators)
            labels = {'per': 'PER (bénéfice annuel)', 'netMargin': 'Marge nette annuelle', 'roe': 'ROE annuel',
                      'pb': 'P/B estimé', 'dividendYield': 'Dividende annuel / cours'}
            for item in indicators:
                if item['key'] not in sec_keys:
                    continue
                if item['value'] is None:
                    item['value'] = backup['values'].get(item['key'])
                    item['source'] = 'SEC (calcul annuel)'
                    item['reason'] = backup['reasons'].get(item['key']) if item['value'] is None else None
                    item['label'] = labels.get(item['key'], item['label'])
                else:
                    item['source'] = 'FMP'
            if market_cap is None and backup['marketCap'] is not None:
                market_cap = backup['marketCap']
                cap_label = 'Capitalisation estimée'
            metrics_source = 'FMP + SEC' if original else 'SEC (calculs annuels)'
            snapshot = backup['snapshot']
            metrics_note = (f"Comptes du {snapshot['start']} au {snapshot['end']}, déposés le {snapshot['filed']}. "
                            'Calculs annuels, pas sur les douze derniers mois glissants. '
                            'Le PER utilise le cours affiché et le bénéfice annuel publié. ')
            metrics_note += ('Capitalisation et P/B estimés avec le nombre d’actions en fin d’exercice ; '
                             'les émissions ou rachats ultérieurs ne sont pas pris en compte.' if symbol == 'SNDK'
                             else 'Capitalisation et P/B non estimés par la SEC pour ce titre (classes d’actions non vérifiées).')
            metrics_url = backup['url']
            indicators_stale = indicators_stale or backup['stale']
            stale = stale or backup['stale']
        except ProviderError as e:
            metrics_note = 'Secours des indicateurs : ' + e.message
    if limited and not any(i.get('value') is not None for i in indicators):
        indicators = []
        metrics_source = 'Ratios absents de la cotation'
    if q['source'] == 'twelvedata':
        warnings.append({'code': 'secours', 'message': 'Cours fourni par Twelve Data en secours de FMP. '
                         'Un secours est aussi prévu pour le graphique. Le profil, les indicateurs et les résultats peuvent rester indisponibles.'})
    elif limited and not warnings:
        warnings.append({"code": "limite", "message": "Historique quotidien sur demande. "
                         "Profil et indicateurs indisponibles pour cette bourse."})
    return {
        "instrument": catalog.ITEMS.get(symbol),
        "symbol": symbol, "favorite": db.is_favorite(symbol), "stale": stale, "limited": limited,
        "quote_stale": quote_stale, **quote_info(q),
        "name": profile.get("name") or q.get("name") or catalog.ITEMS.get(symbol, {}).get("name") or symbol,
        "logo": profile.get("logo"), "sector": profile.get("sector"),
        "industry": profile.get("industry"), "country": profile.get("country"),
        "currency": q.get("currency") or profile.get("currency") or providers.guess_currency(symbol), "exchange": profile.get("exchange") or q.get("exchange"),
        "website": profile.get("website"), "description": profile.get("description"),
        "price": q["price"], "change": q["change"], "changePercent": q["changePercent"],
        "dayLow": q["dayLow"], "dayHigh": q["dayHigh"], "yearLow": q["yearLow"],
        "yearHigh": q["yearHigh"], "volume": q["volume"], "marketCap": market_cap,
        "marketCapLabel": cap_label, "indicators_source": metrics_source,
        "indicators_note": metrics_note, "indicators_url": metrics_url,
        "indicators": indicators, "indicators_stale": indicators_stale, "warnings": warnings,
    }
