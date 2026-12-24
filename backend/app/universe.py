"""Sélection de départ, pas une composition d’indice ni un classement actuel."""
import re

from . import config

SECTORS = {
    'Technology': ('Technologie', 'AAPL MSFT NVDA ORCL ADBE AMD IBM'),
    'Communication Services': ('Communication', 'GOOGL META NFLX DIS CMCSA T VZ'),
    'Consumer Cyclical': ('Consommation discrétionnaire', 'AMZN TSLA HD MCD NKE BKNG SBUX'),
    'Consumer Defensive': ('Consommation courante', 'WMT COST PG KO PEP MDLZ CL'),
    'Healthcare': ('Santé', 'LLY JNJ ABBV MRK UNH PFE ABT'),
    'Financial Services': ('Finance', 'JPM BAC WFC GS V C MA'),
    'Industrials': ('Industrie', 'CAT GE HON UPS RTX BA LMT'),
    'Energy': ('Énergie', 'XOM CVX COP SLB EOG OXY VLO'),
    'Basic Materials': ('Matériaux', 'LIN APD SHW FCX NEM NUE DOW'),
    'Real Estate': ('Immobilier', 'PLD AMT EQIX O PSA SPG DLR'),
    'Utilities': ('Services aux collectivités', 'NEE SO DUK AEP EXC XEL ED'),
}
SYMBOLS = sorted({symbol for _, symbols in SECTORS.values() for symbol in symbols.split()})

# Extension facultative de la sélection, sans augmenter le budget quotidien.
def extend(symbols, extra):
    additions = {s.strip().upper() for s in extra.split(",") if s.strip()}
    if any(not re.fullmatch(r"[A-Z][A-Z0-9-]{0,14}", s) for s in additions):
        raise ValueError("SCREENER_EXTRA_SYMBOLS doit contenir des symboles US séparés par des virgules.")
    return sorted(set(symbols) | additions)


SYMBOLS = extend(SYMBOLS, config.SCREENER_EXTRA_SYMBOLS)
