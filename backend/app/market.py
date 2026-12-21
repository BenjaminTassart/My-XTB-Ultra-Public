"""Choix des fournisseurs par place de cotation et capacité."""
from dataclasses import dataclass
from typing import Callable

from . import config, providers, twelvedata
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


def load(symbol, operation):
    source = primary(symbol)
    try:
        return getattr(source, operation)(symbol), source.name
    except ProviderError as error:
        # Le secours Twelve Data impose le marché américain et la devise USD.
        if (error.kind not in ("payant", "inconnu") or source.name != "fmp"
                or providers.suffix(symbol) in providers.FOREIGN_SUFFIX
                or not config.TWELVEDATA_API_KEY):
            raise
        fallback = MarketData("twelvedata", twelvedata.quote, twelvedata.history)
        return getattr(fallback, operation)(symbol), fallback.name
