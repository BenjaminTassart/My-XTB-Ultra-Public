"""Reconstituer les comparatifs annuels à partir des ZIP Financial Statement Data Sets de la SEC.

Utilisation hors ligne depuis la racine du dépôt
    python scripts/build_sec_archive.py company_tickers_exchange.json 2025q4.zip 2026q*.zip > annual.csv
Le CSV est à relire avant remplacement de backend/app/sec_annual.csv.
"""
import csv
import json
import sys
import zipfile
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / 'backend'
sys.path.insert(0, str(BACKEND))
from app import annual_facts as af

CATALOG = BACKEND / 'app/catalog.csv'
COLUMNS = 'symbol isin cik accession form filed issuer currency revenue_tag income_tag period revenue net_income eps'.split() + list(af.FIELDS)

# Cotations européennes vérifiées séparément. Ne jamais retirer un suffixe pour déduire le CIK.
EUROPE = {
    'AZN.L': ('AZN', 901832), 'BATS.L': ('BTI', 1303523), 'BP.L': ('BP', 313807),
    'DGE.L': ('DEO', 835403), 'FME.DE': ('FMS', 1333141), 'GSK.L': ('GSK', 1131399),
    'RIO.L': ('RIO', 863064), 'SAN.PA': ('SNY', 1121404), 'SHEL.L': ('SHEL', 1306965),
    'STLAP.PA': ('STLA', 1605484), 'STMPA.PA': ('STM', 932787), 'ULVR.L': ('UL', 217410),
    'VOD.L': ('VOD', 839923),
}
REVENUE = ('Revenues', 'RevenueFromContractWithCustomerExcludingAssessedTax',
           'RevenueFromContractWithCustomerIncludingAssessedTax', 'Revenue',
           'RegulatedAndUnregulatedOperatingRevenue', 'RegulatedOperatingRevenue')
INCOME = ('NetIncomeLoss', 'ProfitLossAttributableToOwnersOfParent',
          'NetIncomeLossAvailableToCommonStockholdersBasic', 'ProfitLoss')
EPS = ('EarningsPerShareDiluted', 'DilutedEarningsLossPerShare')


def issuers(directory, stocks):
    if directory['fields'] != ['cik', 'name', 'ticker', 'exchange']:
        raise ValueError('Colonnes SEC inattendues')
    tickers = defaultdict(set)
    for cik, _, ticker, exchange in directory['data']:
        if exchange in ('NYSE', 'Nasdaq', 'NYSE American'):
            tickers[ticker].add(cik)
    result = defaultdict(list)
    for symbol in stocks:
        if symbol in EUROPE:
            ticker, cik = EUROPE[symbol]
            if tickers[ticker] != {cik}:
                raise ValueError(f'Correspondance à vérifier pour {symbol}')
        elif '.' not in symbol and len(tickers[symbol]) == 1:
            cik, = tickers[symbol]
        else:
            continue
        result[str(cik)].append(symbol)
    return result


def records(archive, table, selected=None):
    with archive.open(table + '.txt') as rows:
        names = next(rows).decode().strip().split('\t')
        # Filtrer sur la référence du dépôt avant de décoder les millions de lignes.
        for row in rows:
            if selected is None or row[:20] in selected:
                yield dict(zip(names, row.decode().rstrip('\r\n').split('\t'), strict=True))


def submissions(path, ids):
    with zipfile.ZipFile(path) as archive:
        selected = {r['adsh'].encode(): r for r in records(archive, 'sub')
                    if r['cik'] in ids and r['fp'] == 'FY'
                    and r['form'] in ('10-K', '10-K/A', '20-F', '20-F/A')}
        extra = {}
        tags = {prefix: af.columns(prefix == 'ifrs') for prefix in ('us-gaap', 'ifrs')}
        for row in records(archive, 'pre', selected):
            if row['stmt'] in ('BS', 'CF') and row['inpth'] == '0':
                taxonomy = row['version'].partition('/')[0]
                key = tags.get(taxonomy, {}).get(row['tag'])
                if key and (key in af.BALANCE) == (row['stmt'] == 'BS'):
                    extra[row['adsh'], row['tag'], row['version']] = key
            if row['stmt'] == 'IS' and row['inpth'] == '0':
                selected[row['adsh'].encode()].setdefault('pre', []).append(
                    [row[k] for k in ('report', 'line', 'tag', 'version', 'plabel')])
        for row in records(archive, 'num', selected):
            if row['segments'] or row['coreg'] or not row['value']:
                continue
            key = extra.get((row['adsh'], row['tag'], row['version']))
            if key and row['qtrs'] == ('0' if key in af.BALANCE else '4'):
                fields = selected[row['adsh'].encode()].setdefault('financials', defaultdict(set))
                fields[key, row['ddate'], row['uom']].add(Decimal(row['value']))
            if row['qtrs'] == '4':
                selected[row['adsh'].encode()].setdefault('num', []).append(
                    [row[k] for k in ('tag', 'version', 'ddate', 'uom', 'value')])
    return selected.values()


def statements(sub, stock):
    """Retenir un même compte de résultat, une devise et des exercices consécutifs."""
    symbol = stock['symbol']
    # Les frais de gestion seuls, les commissions et un libellé de charges ne
    # permettent pas de calculer une marge nette sur le chiffre d’affaires.
    if symbol in ('CPT', 'NTRS', 'WFC', 'JOBY'):
        return []
    targets = {
        'SAN.PA': ('RevenueFromSaleOfGoods',), 'GSK.L': ('RevenueFromSaleOfGoods',),
        'DGE.L': ('NetSales',), 'BP.L': ('RevenueAndOperatingIncome',),
        'CVX': ('RevenueFromContractWithCustomerExcludingAssessedTax',),
        'DTE': ('RegulatedAndUnregulatedOperatingRevenue',), 'NI': ('RegulatedOperatingRevenue',),
    }.get(symbol, REVENUE)
    incomes = INCOME
    if symbol in ('STLAP.PA', 'DGE.L'):
        incomes = ('ProfitLossAttributableToOrdinaryEquityHoldersOfParentEntity',)
    reports = defaultdict(dict)
    for report, _, tag, version, _ in sub.get('pre', []):
        if version.startswith(('us-gaap/', 'ifrs/')) or (symbol == 'DGE.L' and tag == 'NetSales'):
            reports[report][tag] = version
    choices = set()
    for tags in reports.values():
        revenue, income, eps = (next((t for t in options if t in tags), None)
                                for options in (targets, incomes, EPS))
        if not revenue or not income:
            continue
        choices.add(tuple((t, tags.get(t)) for t in (revenue, income, eps)))
    if len(choices) != 1:
        return []
    rev, net, per_share = choices.pop()
    facts = defaultdict(set)
    for tag, version, period, unit, value in sub.get('num', []):
        key = tag, version
        if key in (rev, net, per_share):
            facts[key, period, unit].add(Decimal(value))
    end = sub['period']
    units = {unit for key, period, unit in facts if key == rev and period == end}
    if units == {'CNY', 'USD'}:
        units = {'CNY'}  # dollars fournis uniquement à titre de conversion
    if len(units) != 1:
        return []
    unit = units.pop()
    if unit not in ('EUR', 'GBP', 'USD', 'DKK', 'JPY', 'CNY'):
        return []
    rows = []
    for period in sorted({p for k, p, u in facts if k == rev and u == unit and p <= end}, reverse=True):
        if not rows and period != end:
            break
        if rows and not 345 <= (date.fromisoformat(rows[-1]['period']) - date.fromisoformat(period)).days <= 385:
            break
        def unique(key):
            values = facts[key, period, unit]
            return next(iter(values)) if len(values) == 1 else None
        sales, profit, eps = map(unique, (rev, net, per_share))
        if any(v is None or not v.is_finite() or v != int(v) for v in (sales, profit)) or sales <= 0:
            break
        if eps is not None and not eps.is_finite():
            eps = None
        rows.append(dict(symbol=symbol, isin=stock['isin'], cik=sub['cik'], accession=sub['adsh'],
                         form=sub['form'], filed=date.fromisoformat(sub['filed']).isoformat(),
                         issuer=sub['name'], currency=unit, revenue_tag=rev[0], income_tag=net[0],
                         period=date.fromisoformat(period).isoformat(), revenue=int(sales),
                         net_income=int(profit), eps=float(eps) if eps is not None else ''))
        for key in af.FIELDS:
            candidates = sub.get('financials', {}).get((key, period, unit), set())
            rows[-1][key] = af.amount(key, next(iter(candidates)) if len(candidates) == 1 else None)
        if len(rows) == 3:
            break
    return rows if len(rows) >= 2 else []


def build(directory, paths):
    with CATALOG.open(encoding='utf-8') as source:
        stocks = {r['symbol']: r for r in csv.DictReader(source, delimiter=';') if r['kind'] == 'Action'}
    ids = issuers(json.loads(Path(directory).read_text()), stocks)
    latest = {}
    for path in sorted(paths):
        for sub in submissions(path, ids):
            for symbol in ids[sub['cik']]:
                rank = (sub['period'], sub['filed'], sub['adsh'])
                if rank > latest.get(symbol, ((),))[0]:
                    latest[symbol] = rank, statements(sub, stocks[symbol])
    output = csv.DictWriter(sys.stdout, COLUMNS, delimiter=';', lineterminator='\n')
    output.writeheader()
    for symbol in sorted(latest):
        output.writerows(latest[symbol][1])


if __name__ == '__main__':
    build(sys.argv[1], sys.argv[2:])
