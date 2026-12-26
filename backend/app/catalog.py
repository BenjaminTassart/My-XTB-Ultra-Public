"""Répertoire local de recherche, indépendant de la rotation des appels de marché."""
import csv
from pathlib import Path

from . import annual_reports, universe

_PLACES = {'': 'États-Unis', 'PA': 'Paris', 'DE': 'XETRA', 'L': 'Londres', 'TO': 'Toronto'}


def _load_items(extra):
    items = {}
    with Path(__file__).with_suffix('.csv').open(encoding='utf-8', newline='') as source:
        for row in csv.DictReader(source, delimiter=';'):
            symbol = row['symbol']
            if symbol in items:
                raise ValueError(f'Symbole en double dans le catalogue : {symbol}')
            items[symbol] = {
                **row, 'catalog_sector': row['catalog_sector'] or None,
                'place': _PLACES[symbol.partition('.')[2]],
                'annual_archive': annual_reports.available(symbol),
            }
    # Les ajouts US configurés localement ne remplacent jamais une fiche du catalogue.
    for symbol in extra:
        if symbol not in items:
            items[symbol] = dict(symbol=symbol, name=symbol, isin=None, catalog_sector=None,
                                 kind='Action', place=_PLACES[''], annual_archive=annual_reports.available(symbol))
    return items


ITEMS = _load_items(universe.SYMBOLS)


def is_etf(symbol):
    return ITEMS.get(symbol, {}).get('kind') == 'ETF'
