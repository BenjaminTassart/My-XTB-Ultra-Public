"""Choix des fournisseurs par place de cotation et capacité."""
import time
from dataclasses import dataclass
from typing import Callable

from . import config, db, providers, quota, twelvedata
from .errors import ProviderError


@dataclass(frozen=True)
class MarketData:
    name: str
    quote: Callable[[str], dict]
    history: Callable[[str], list]
    profile: Callable[[str], dict] | None = None
    metrics: Callable[[str], list] | None = None


def primary(symbol):
    if providers.is_foreign(symbol):
        if providers.suffix(symbol) not in providers.AV_SUFFIX:
            raise ProviderError("payant", "fmp", "Cette bourse n’est pas couverte par les fournisseurs configurés.")
        return MarketData("alphavantage", providers.av_quote, providers.av_history)
    return MarketData("fmp", providers.fmp_quote, providers.fmp_history,
                      providers.fmp_profile, providers.fmp_metrics)


def _us_or_primary(symbol, kind, primary, backup):
    # Le secours Twelve Data est limité aux titres américains en USD.
    if not config.TWELVEDATA_API_KEY or providers.suffix(symbol) in providers.FOREIGN_SUFFIX:
        return primary(symbol)
    key = f'denied:fmp:{kind}:{symbol}'
    denied = db.cache_get(key)
    if denied and 0 <= time.time() - denied[1] < 6 * 3600:
        if quota.screening():
            raise ProviderError('payant', 'fmp', 'Cotation FMP indisponible pour la recherche.')
        return backup(symbol)
    try:
        return primary(symbol)
    except ProviderError as first:
        if first.kind not in ('payant', 'inconnu', 'quota', 'reseau'):
            raise
        if first.kind == 'payant':
            db.cache_set(key, 'true')
        if quota.screening():
            raise
        try:
            return backup(symbol)
        except ProviderError as second:
            # Préserver le cache de secours si la première panne est temporaire.
            if first.kind in ('quota', 'reseau') and second.kind not in ('quota', 'reseau'):
                raise first from second
            raise


def load(symbol, operation):
    source = primary(symbol)
    fetch = getattr(source, operation)
    if source.name != 'fmp' or operation not in ('quote', 'history'):
        return fetch(symbol), source.name
    backup = getattr(twelvedata, operation)
    return _us_or_primary(symbol, operation, lambda s: (fetch(s), 'fmp'),
                          lambda s: (backup(s), 'twelvedata'))
