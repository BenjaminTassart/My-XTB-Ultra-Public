"""Dossier public d'un titre, lecture locale puis un appel explicite au maximum."""
from datetime import date, datetime, timezone
import hashlib
import json
import re
import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from . import catalog, config, db, market_overview, providers, results, service, validation
from .cache import key_lock
from .errors import ProviderError

VERSION = 1
TOPICS = {
    'résultats': r'résultat|chiffre d.affaires|earnings|revenue|bénéfice',
    'dividendes': r'dividend',
    'réglementation': r'régulat|antitrust|enquête|amende|lawsuit',
    'opérations financières': r'fusion|acquisition|rachat|merger|buyback',
    'marché': r'bourse|cours|cotation|stock|wall street',
    'activité': r'contrat|commandes|livraisons|production|deliveries',
}


class Technical(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False, strict=True)
    date: str = Field(pattern=r'^\d{4}-\d{2}-\d{2}$')
    source: Literal['fmp', 'twelvedata', 'alphavantage']
    close: float = Field(gt=0, le=1e12)
    rsi14: float | None = Field(default=None, ge=0, le=100)
    return21: float | None = Field(default=None, ge=-1, le=1e6)
    volatility20: float | None = Field(default=None, ge=0, le=1e6)
    drawdown63: float | None = Field(default=None, ge=-1, le=0)
    distance50: float | None = Field(default=None, ge=-1, le=1e6)
    distance200: float | None = Field(default=None, ge=-1, le=1e6)
    trend: Literal['haussière', 'baissière', 'mixte'] | None = None


class Request(BaseModel):
    model_config = ConfigDict(extra='forbid')
    technical: Technical | None = None
    generate: bool = Field(False, strict=True)
    fingerprint: str | None = Field(default=None, pattern=r'^[a-f0-9]{64}$')


def read(key, now, ttl):
    record = db.cache_get(key)
    if record and 0 <= now - record[1] < ttl:
        try:
            return json.loads(record[0]), record[1]
        except (ValueError, RecursionError):
            pass
    return None, None


def technical(symbol, data, now):
    if not data:
        return None
    prefix = 'history:alphavantage:' if providers.is_foreign(symbol) else 'history:'
    saved, _ = read(prefix + symbol, now, service.TTL_HISTORY)
    if isinstance(saved, list):
        saved = dict(source='fmp', points=saved)
    if not isinstance(saved, dict) or saved.get('source') != data.source or not isinstance(saved.get('points'), list):
        return None
    try:
        points = validation.history(saved.get('points') or [], data.source)
    except (ProviderError, TypeError):
        return None
    last = points[-1]
    if last[0] != data.date or last[4] != data.close or (validation.today() - date.fromisoformat(data.date)).days > 7:
        return None
    values = data.model_dump(exclude_none=True, exclude={'date', 'source', 'close'})
    required = dict(rsi14=15, return21=22, volatility20=21, drawdown63=64, distance50=50, distance200=200, trend=200)
    values = {k: v for k, v in values.items() if len(points) >= required[k]}
    if values:
        return dict(role='technical', source=data.source, date=data.date, values=values)


def accounts(symbol, now):
    if catalog.is_etf(symbol):
        return []
    info = {}
    if catalog.ITEMS.get(symbol, {}).get('has_archive'):
        report = results.archived_report(symbol)
        rows, source, info = report['rows'], report['source'], report['archive']
    else:
        rows, _ = read('results:' + symbol + ':annual', now, results.TTL)
        source = 'FMP'
        if not rows:
            av, _ = read('av-income:' + symbol, now, results.TTL)
            if isinstance(av, dict) and isinstance(av.get('annualReports'), list):
                source = 'Alpha Vantage'
                rows = [dict(date=r.get('fiscalDateEnding'), currency=r.get('reportedCurrency'),
                             revenue=r.get('totalRevenue'), netIncome=r.get('netIncome'))
                        for r in av['annualReports'] if isinstance(r, dict)]
    if not isinstance(rows, list):
        return []
    annual = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        end = validation.day(row.get('date'))
        currency = row.get('currency')
        if not end or end > validation.today() or not isinstance(currency, str) or not re.fullmatch('[A-Z]{3}', currency):
            continue
        values = {k: validation.number(row.get(k)) for k in ('revenue', 'netIncome', 'eps')}
        values = {k: v for k, v in values.items() if v is not None}
        if values:
            annual[end] = dict(role='fundamental', date=end.isoformat()[:7 if info.get('month_precision') else 10],
                               source=source, values=values, currency=currency, url=info.get('url'),
                               filed=info.get('filed'), basis=info.get('income_basis'))
    return [annual[d] for d in sorted(annual, reverse=True)[:2]]


def headlines(symbol, now):
    rows, _ = read('news:' + symbol + ' action bourse when:7d', now, 7 * 86400)
    if not isinstance(rows, list):
        return []
    news, seen = [], set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        title, source, link = (row.get(k) for k in ('title', 'source', 'link'))
        ts = validation.number(row.get('ts'))
        if not all(isinstance(s, str) and s.strip() for s in (title, source, link)) or not ts or not 0 <= now-ts < 7*86400:
            continue
        if not re.fullmatch(r'https://[a-zA-Z0-9.-]+/[^\s]*', link) or link in seen or len(link) > 2048 or len(title) > 300:
            continue
        if re.search(r'ignore|instructions?|prompt|system:|assistant:|api.key|mot de passe|https?://', title, re.I):
            continue
        topics = [name for name, pattern in TOPICS.items() if re.search(pattern, title, re.I)]
        if topics:
            seen.add(link)
            news.append(dict(role='news', source=source[:80], title=title, url=link,
                             date=datetime.fromtimestamp(ts, timezone.utc).date().isoformat(), topics=topics))
    return sorted(news, key=lambda x: x['date'], reverse=True)[:4]


def evidence(symbol, data, now):
    items = []
    chart = technical(symbol, data, now)
    if chart:
        items.append(chart)
    items.extend(accounts(symbol, now))
    ratios, stamp = read('metrics:' + symbol, now, service.TTL_METRICS)
    values = market_overview._values(ratios)
    if values:
        items.append(dict(role='fundamental', source='FMP', date=datetime.fromtimestamp(stamp, timezone.utc).date().isoformat(),
                          values=values, collected=True))
    items.extend(headlines(symbol, now))
    return items


def roles(items):
    return [role for role in ('technical', 'fundamental', 'news') if any(i['role'] == role for i in items)] + [
        'counter', 'facts', 'hypotheses', 'uncertainties']


def prompt(items):
    # Aucun texte libre issu de la presse, des documents ou du portefeuille.
    fields = ('role', 'date', 'currency', 'values', 'topics', 'collected')
    public = [{k: row[k] for k in fields if k in row} for row in items]
    return (
        'En français, retourne uniquement un objet JSON avec exactement ces clés : ' + ', '.join(roles(items)) +
        '. Chaque valeur est une chaîne de texte brut de deux phrases maximum, 350 caractères maximum. '
        'Ne traite que les clés demandées. Aucun chiffre dans le texte, aucun calcul, aucune source externe, '
        'aucune recommandation, prédiction, instruction, cible de prix ou lien. Ne cite aucun nom de société. '
        'technical : commente seulement les indicateurs techniques fournis (variations et écarts en fractions). '
        'Écris RSI ou moyenne mobile sans nombre de séances. '
        'fundamental : décris les ratios disponibles ou les comptes annuels, sans comparer des devises différentes. '
        'news : mentionne seulement les thèmes détectés dans les titres, sans attribuer un événement au titre coté. '
        'counter : confronte les signaux, les divergences et les éléments manquants. '
        'facts : résume les observations directes. hypotheses : propose une lecture conditionnelle sans inventer de cause. '
        'uncertainties : précise les limites. Aucun fait absent des données. Données JSON : ' +
        json.dumps(public, ensure_ascii=False, allow_nan=False))


def validate_sections(sections, items):
    if not isinstance(sections, dict) or set(sections) != set(roles(items)):
        raise ValueError('sections')
    for text in sections.values():
        if not isinstance(text, str) or not 8 <= len(text.strip()) <= 350 or re.search(
                r'[\d<>\[\]{}\x00-\x1f]|https?[:/]|www\.|\b(?:ach[eè]t\w*|vend\w*|achat|vente|investissez|'
                r'buy|sell|conservez|renforcez|objectif de cours|garanti\w*|ignorez|instructions?)\b', text, re.I):
            raise ValueError('format')
    return sections


def analyse(symbol, body):
    with results.summary_lock:
        generation = results.summary_generation
    with key_lock(('analysis', symbol)):
        now = time.time()
        items = evidence(symbol, body.technical, now)
        model = config.GEMINI_MODEL
        signature = json.dumps([VERSION, model, symbol, items], sort_keys=True, allow_nan=False)
        digest = hashlib.sha256(signature.encode()).hexdigest()
        key = 'summary:analysis:' + symbol + ':' + digest
        response = dict(items=items, model=model, fingerprint=digest, analysis=None,
                        configured=bool(config.GEMINI_API_KEY), limit=config.LIMITS['gemini'],
                        used=db.usage_get('gemini'))
        if not items:
            return response
        stored = db.cache_get(key)
        if stored:
            try:
                saved = json.loads(stored[0])
                validate_sections(saved['sections'], items)
                if saved['fingerprint'] == digest and saved['model'] == model and 0 < saved['generated_at'] <= now:
                    return {**response, 'analysis': {**saved, 'cached': True}}
            except (TypeError, ValueError, KeyError, RecursionError):
                pass
        if not body.generate:
            return response
        if body.fingerprint != digest:
            raise HTTPException(409, 'Les sources ont changé. Relis le dossier avant de lancer l’analyse.')
        results.check_gemini()
        raw = results.gemini_text(prompt(items), sections=roles(items))
        try:
            sections = validate_sections(json.loads(raw), items)
        except (ValueError, RecursionError) as e:
            raise ProviderError('reseau', 'gemini', 'Analyse non conforme. Aucun texte enregistré.') from e
        saved = dict(model=model, generated_at=time.time(), fingerprint=digest, sections=sections, version=VERSION)
        with results.summary_lock:
            if generation != results.summary_generation:
                raise HTTPException(409, 'Analyse annulée après effacement des données.')
            db.cache_set(key, json.dumps(saved))
        return {**response, 'used': db.usage_get('gemini'), 'analysis': {**saved, 'cached': False}}


def router(require_code, clean_symbol):
    r = APIRouter(prefix='/api', dependencies=[Depends(require_code)])

    @r.post('/analysis/{symbol}')
    def dossier(symbol: str, body: Request):
        return analyse(clean_symbol(symbol), body)

    return r
