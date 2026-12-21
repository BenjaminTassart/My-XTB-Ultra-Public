"""Choix de la source des cotations et historiques, avant mise en cache."""
import time

from . import config, db, providers, twelvedata
from .errors import ProviderError


def _us_or_primary(symbol, kind, primary, backup):
    # Le secours Twelve Data est limité aux titres américains en USD.
    if not config.TWELVEDATA_API_KEY or providers.suffix(symbol) in providers.FOREIGN_SUFFIX:
        return primary(symbol)
    key = f'denied:fmp:{kind}:{symbol}'
    denied = db.cache_get(key)
    if denied and 0 <= time.time() - denied[1] < 6 * 3600:
        return backup(symbol)
    try:
        return primary(symbol)
    except ProviderError as first:
        if first.kind not in ('payant', 'inconnu', 'quota', 'reseau'):
            raise
        if first.kind == 'payant':
            db.cache_set(key, 'true')
        try:
            return backup(symbol)
        except ProviderError as second:
            # Préserver le cache de secours si la première panne est temporaire.
            if first.kind in ('quota', 'reseau') and second.kind not in ('quota', 'reseau'):
                raise first from second
            raise


def quote(symbol):
    if providers.is_foreign(symbol):
        if providers.suffix(symbol) in providers.AV_SUFFIX:
            return providers.av_quote(symbol)
        raise ProviderError('payant', 'fmp', "Cette bourse n’est pas couverte par l’offre gratuite.")
    return _us_or_primary(symbol, 'quote', providers.fmp_quote, twelvedata.quote)


def history(symbol):
    if providers.is_foreign(symbol):
        raise ProviderError('payant', 'fmp', "Historique indisponible sur cette bourse.")
    return _us_or_primary(symbol, 'history',
                          lambda s: {'points': providers.fmp_history(s), 'source': 'fmp'},
                          lambda s: {'points': twelvedata.history(s), 'source': 'twelvedata'})
