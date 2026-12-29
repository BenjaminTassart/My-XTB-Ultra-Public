"""Lecture des comptes publiés. Aucun appel de marché, conversion ou estimation."""
from collections import defaultdict
from statistics import median

from . import annual_reports, catalog, fundamental_score, universe

# Compléments des quatre rapports relus manuellement, en millions dans la devise
# publiée. Les postes de flux sont signés, les achats corporels sont des décaissements.
# Les deux formulaires 20-F sont ceux déjà liés dans annual_reports.py.
_MANUAL = {
    # TotalEnergies, 20-F 0001104659-26-035876. Ventes hors droits d'accise.
    'TTE.PA': ('USD', {
        2025: dict(assets=291055, parent_equity=114883, total_equity=117523, cash=26202,
                   long_debt=48995, current_debt=12038, operating=27343, investing=-18131, financing=-9934),
        2024: dict(assets=285487, parent_equity=117858, total_equity=120255, cash=25844,
                   long_debt=43533, current_debt=10024, operating=30854, investing=-17332, financing=-14425),
    }),
    # SAP, 20-F 0001104659-26-020058. Les autres passifs financiers ne sont pas des emprunts.
    'SAP.DE': ('EUR', {
        2025: dict(assets=70362, liabilities=25288, parent_equity=44586, total_equity=45073, cash=8220,
                   operating=9156, investing=-965, financing=-8745),
        2024: dict(assets=74237, liabilities=28431, parent_equity=45438, total_equity=45806, cash=9609,
                   operating=5207, investing=-93, financing=-3961),
    }),
    'ADS.DE': ('EUR', {
        2025: dict(assets=20262, parent_equity=5776, total_equity=6125, cash=1617,
                   long_debt=1996, current_debt=645, operating=751, investing=-404, financing=-1103, capex=363),
        2024: dict(assets=20655, parent_equity=5476, total_equity=5867, cash=2455,
                   long_debt=1915, current_debt=570, operating=2910, investing=-356, financing=-1559, capex=419),
    }),
    'BAS.DE': ('EUR', {
        2025: dict(assets=76174, parent_equity=33194, total_equity=34338, cash=2670,
                   long_debt=18481, current_debt=2608, operating=5610, investing=-3208, financing=-2416),
        2024: dict(assets=80415, parent_equity=35599, total_equity=36884, cash=2914,
                   long_debt=19122, current_debt=2639, operating=6946, investing=-5081, financing=-1547),
    }),
}
_ADIDAS = 'https://report.adidas-group.com/2025/en/consolidated-financial-statements/'
_BASF = 'https://report.basf.com/2025/en/financial-statements/'
_LINKS = {
    'ADS.DE': {'Bilan': _ADIDAS + 'consolidated-statement-of-financial-position.html',
               'Flux': _ADIDAS + 'consolidated-statement-of-cash-flows.html'},
    'BAS.DE': {'Bilan': _BASF + 'balance-sheet.html', 'Flux': _BASF + 'statement-of-cash-flows.html'},
}
MIN_PEERS = 3
RATIOS = ('netMargin', 'revenueGrowth', 'roe', 'operatingRate', 'liabilitiesRate', 'longDebtRate', 'freeCashRate')


def _amounts(symbol, filing, rows):
    if isinstance(filing, annual_reports.PublicFiling):
        # Ne jamais reprendre les postes d'une ancienne publication après une mise à jour.
        return filing.facts
    if symbol in _MANUAL:
        currency, amounts = _MANUAL[symbol]
        return [{k: v * 1_000_000 for k, v in amounts.get(int(r['date'][:4]), {}).items()}
                if currency == r['currency'] and r['date'].endswith('-12-31') else {} for r in rows]
    # Les communiqués déjà relus peuvent arrondir les montants au million.
    filing_amf = annual_reports.SOURCES.get(symbol)
    if not filing_amf or filing_amf.currency != filing.currency or filing_amf.income_basis != filing.income_basis:
        return [{} for _ in rows]
    by_date = {r['date']: (r, values) for r, values in zip(filing_amf.rows(), filing_amf.facts)}
    amounts = []
    for row in rows:
        other, values = by_date.get(row['date'], (None, {}))
        matched = other and all(abs(row[k] - other[k]) <= 500_000 for k in ('revenue', 'netIncome'))
        amounts.append(values if matched else {})
    return amounts


def _period(row, current, previous, basis, ifrs):
    amounts = dict(current)
    revenue = row['revenue']
    ratios = {'netMargin': row['netIncome'] / revenue}
    # Ne pas associer un résultat part du groupe aux capitaux incluant les minoritaires.
    equity = {'part du groupe': 'parent_equity',
              'consolidé, intérêts minoritaires inclus': 'total_equity'}.get(basis)
    if equity and previous.get(equity, 0) > 0 and current.get(equity, 0) > 0:
        amounts['averageEquity'] = (previous[equity] + current[equity]) / 2
        ratios['roe'] = row['netIncome'] / amounts['averageEquity']
    if 'operating' in amounts:
        ratios['operatingRate'] = amounts['operating'] / revenue
        if 'capex' in amounts:
            amounts['freeCash'] = amounts['operating'] - amounts['capex']
            ratios['freeCashRate'] = amounts['freeCash'] / revenue
    # En normes américaines, des titres rachetables peuvent être présentés entre
    # dettes et capitaux propres. Ne pas déduire le passif par différence dans ce cas.
    if amounts.get('assets', 0) > 0:
        if ifrs and 'total_equity' in amounts and amounts['assets'] >= amounts['total_equity']:
            amounts.setdefault('liabilities', amounts['assets'] - amounts['total_equity'])
        if 'liabilities' in amounts:
            ratios['liabilitiesRate'] = amounts['liabilities'] / amounts['assets']
        if 'long_debt' in amounts:
            ratios['longDebtRate'] = amounts['long_debt'] / amounts['assets']
    if {'long_debt', 'current_debt', 'cash'} <= amounts.keys():
        amounts['netBorrowings'] = amounts['long_debt'] + amounts['current_debt'] - amounts['cash']
    return {'date': row['date'], 'amounts': amounts, 'ratios': ratios}


def periods(symbol, filing):
    rows = filing.rows()
    values = _amounts(symbol, filing, rows)
    ifrs = filing.provider != 'sec' or filing.income_tag.startswith('ProfitLossAttributable')
    history = [_period(r, values[i], values[i+1] if i+1 < len(values) else {}, filing.income_basis, ifrs)
               for i, r in enumerate(rows)]
    # Une même publication contient des exercices consécutifs dans la même devise.
    for period, row, prior in zip(history, rows, rows[1:]):
        period['ratios']['revenueGrowth'] = (row['revenue'] - prior['revenue']) / prior['revenue']
    return history


def issuer(symbol):
    source = annual_reports.SOURCES.get(symbol)
    return (source.provider, source.entity) if source else ('issuer', symbol)


def _comparisons(filings, target=None):
    """Indexer chaque exercice une fois pour la recherche ou le secteur demandé."""
    histories, groups = {}, defaultdict(dict)
    for symbol, filing in filings.items():
        item = catalog.ITEMS.get(symbol)
        if not item or (target and item['catalog_sector'] != catalog.ITEMS[target]['catalog_sector']):
            continue
        history = histories[symbol] = periods(symbol, filing)
        sector = item['catalog_sector']
        if sector:
            for period in history:
                group = groups[sector, period['date'][:4]]
                group.setdefault(issuer(symbol), (symbol, period, fundamental_score.points(period['ratios'])))

    for symbol in [target] if target else histories:
        history = histories[symbol]
        latest = history[0]
        sector = catalog.ITEMS[symbol]['catalog_sector']
        own = issuer(symbol)
        peers, samples = [], []
        for identity, (ticker, period, points) in groups[sector, latest['date'][:4]].items():
            if identity == own:
                continue
            ratios = period['ratios']
            if filings[ticker].income_basis != filings[symbol].income_basis:
                points = {k: v for k, v in points.items() if k != 'netMargin'}
                ratios = {k: v for k, v in ratios.items() if k not in ('netMargin', 'roe')}
            samples.append(points)
            if target and ratios:
                peers.append(dict(symbol=ticker, name=catalog.ITEMS[ticker]['name'],
                                  date=period['date'][:7], ratios=ratios))
        rating = fundamental_score.grade(fundamental_score.points(latest['ratios']), samples)
        yield symbol, history, peers, rating


def summaries(filings):
    for symbol, history, _, rating in _comparisons(filings):
        latest = history[0]
        yield symbol, latest, dict(year=latest['date'][:4], total=rating['total'], coverage=rating['coverage'])


def compare(symbol, filings):
    filing = filings[symbol]
    sector = catalog.ITEMS[symbol]['catalog_sector']
    _, history, peers, rating = next(_comparisons(filings, symbol))
    medians, counts = {}, {}
    for key in RATIOS:
        sample = [p['ratios'][key] for p in peers if key in p['ratios']]
        counts[key] = len(sample)
        if len(sample) >= MIN_PEERS:
            medians[key] = median(sample)
    links = _LINKS.get(symbol, {})
    if filing.provider == 'issuer' and symbol in annual_reports.SOURCES:
        links = {'Rapport AMF': annual_reports.SOURCES[symbol].url}
    return dict(periods=history, sector=universe.SECTORS[sector][0] if sector in universe.SECTORS else sector,
                peers=sorted(peers, key=lambda p: p['name'].casefold()), counts=counts, medians=medians,
                minPeers=MIN_PEERS, links=links, rating=rating)
