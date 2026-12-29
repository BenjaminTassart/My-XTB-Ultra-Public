"""Extraction hors ligne des résultats consolidés IFRS des rapports ESEF de la DILA."""
from collections import defaultdict
import csv
from datetime import date
from decimal import Decimal
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from app import annual_facts as af

EXTRA = af.columns(True)
INSTANCE = '{http://www.xbrl.org/2003/instance}'
IX = '{http://www.xbrl.org/2013/inlineXBRL}'
SALES = ('Revenue', 'RevenueFromContractsWithCustomers')
INCOME = ('ProfitLossAttributableToOwnersOfParent', 'ProfitLossAttributableToOrdinaryEquityHoldersOfParentEntity',
          'ProfitLoss')
EPS = 'DilutedEarningsLossPerShare'
MAX_EXPANDED = 240_000_000


def number(node):
    """Les séparateurs, le signe et la puissance dépendent de la transformation iXBRL."""
    if node.find('.//' + IX + 'exclude') is not None or node.get('continuedAt'):
        return None
    text = ''.join(''.join(node.itertext()).split())
    fmt = node.get('format', '').split(':')[-1].lower().replace('-', '')
    # Un montant par action publié en milliers ne permet pas de déduire
    # de manière fiable si le facteur de la colonne concerne aussi le BPA.
    if node.get('name', '').endswith(':' + EPS) and node.get('scale', '0') != '0':
        return None
    if fmt == 'fixedzero':
        return Decimal(0)
    if fmt in ('numcommadecimal', 'numdotdecimal'):
        group, point = ('.', ',') if fmt == 'numcommadecimal' else (',', '.')
        text = text.replace(group, '').replace(point, '.')
    elif fmt:
        return None
    scale = node.get('scale', '0')
    if not re.fullmatch(r'-?[0-9]{1,2}', scale) or abs(int(scale)) > 12:
        return None
    if not re.fullmatch(r'[0-9]{1,20}(?:[.][0-9]{1,8})?', text) or node.get('sign') not in (None, '-'):
        return None
    return Decimal(text).scaleb(int(scale)) * (-1 if node.get('sign') == '-' else 1)


def unit(node):
    measure = node.findtext(INSTANCE + 'measure', '').strip()
    if measure and len(node) == 1 and re.fullmatch(r'iso4217:[A-Z]{3}', measure):
        return measure[-3:]
    divide = node.find(INSTANCE + 'divide')
    if divide is not None and len(divide) == 2:
        num = divide.findtext(f'{INSTANCE}unitNumerator/{INSTANCE}measure', '')
        den = divide.findtext(f'{INSTANCE}unitDenominator/{INSTANCE}measure', '')
        if (len(divide[0]) == len(divide[1]) == 1 and re.fullmatch(r'iso4217:[A-Z]{3}', num.strip())
                and den.strip() == 'xbrli:shares'):
            return num.strip()[-3:] + '/shares'


def period(node, lei):
    if node.find('.//' + INSTANCE + 'segment') is not None or node.find(INSTANCE + 'scenario') is not None:
        return None
    if node.findtext(f'{INSTANCE}entity/{INSTANCE}identifier', '').strip() != lei:
        return None
    instant = node.findtext(f'{INSTANCE}period/{INSTANCE}instant', '').strip()
    if instant:
        return '', date.fromisoformat(instant).isoformat()
    start, end = [node.findtext(f'{INSTANCE}period/{INSTANCE}{k}', '').strip() for k in ('startDate', 'endDate')]
    if start and end and 345 <= (date.fromisoformat(end) - date.fromisoformat(start)).days <= 385:
        return start, end


class Reader:
    """Lire le XML en flux. Ne conserver ni pages, ni images, ni texte du rapport."""
    def __init__(self, lei):
        self.lei = lei
        self.units, self.periods, self.facts = {}, {}, []
        self.builder = None
        self.depth = 0
        self.namespaces = defaultdict(list)

    def start_ns(self, prefix, uri):
        self.namespaces[prefix].append(uri)

    def end_ns(self, prefix):
        self.namespaces[prefix].pop()

    def doctype(self, *args):
        raise ValueError('DTD non admise')

    def start(self, tag, attrs):
        if self.builder is None:
            if tag not in (INSTANCE + 'context', INSTANCE + 'unit', IX + 'nonFraction'):
                return
            if tag == IX + 'nonFraction' and attrs.get('name', '').partition(':')[2] not in (*SALES, *INCOME, EPS, *EXTRA):
                return
            self.builder = ET.TreeBuilder()
        self.depth += 1
        self.builder.start(tag, attrs)

    def data(self, data):
        if self.builder is not None:
            self.builder.data(data)

    def end(self, tag):
        if self.builder is None:
            return
        self.builder.end(tag)
        self.depth -= 1
        if self.depth:
            return
        node = self.builder.close()
        self.builder = None
        if tag == IX + 'nonFraction':
            prefix, _, name = node.get('name').partition(':')
            uri = self.namespaces.get(prefix) or ['']
            if re.fullmatch(r'https?://xbrl.ifrs.org/taxonomy/[0-9-]+/ifrs-full', uri[-1]):
                self.facts.append((name, node.get('contextRef'), node.get('unitRef'), number(node)))
            return
        mapping = self.units if tag == INSTANCE + 'unit' else self.periods
        ref = node.get('id')
        if not ref or ref in mapping:
            raise ValueError('Référence XBRL ambiguë')
        if tag == INSTANCE + 'unit':
            iso = self.namespaces.get('iso4217')
            mapping[ref] = unit(node) if iso and iso[-1] == 'http://www.xbrl.org/2003/iso4217' else None
        else:
            mapping[ref] = period(node, self.lei)


def extract(path, lei):
    if not re.fullmatch(r'[A-Z0-9]{20}', lei or ''):
        raise ValueError('LEI manquant')
    reader = Reader(lei)
    with zipfile.ZipFile(path) as archive:
        reports = [f for f in archive.infolist() if f.filename.lower().endswith(('.xhtml', '.html'))]
        if len(reports) != 1 or reports[0].file_size > MAX_EXPANDED:
            raise ValueError('Rapport multiple, absent ou trop volumineux')
        parser = ET.XMLParser(target=reader)
        with archive.open(reports[0]) as source:
            while chunk := source.read(65536):
                parser.feed(chunk)
        parser.close()
    return [(tag, *reader.periods[context], reader.units[ref], amount)
            for tag, context, ref, amount in reader.facts
            if reader.periods.get(context) and reader.units.get(ref)]


def statements(facts, meta):
    values = defaultdict(set)
    for tag, start, end, currency, amount in facts:
        values[tag, start, end, currency].add(amount)
    def unique(key):
        candidates = values.get(key, set())
        return next(iter(candidates)) if len(candidates) == 1 else None
    ends = [e for tag, start, e, _, _ in facts if start and tag in (*SALES, *INCOME, EPS)]
    if not ends:
        return []
    anchor = max(ends)
    dates = sorted({(s, e, c) for t, s, e, c, _ in facts if t in SALES and s and e == anchor})
    if len(dates) != 1 or not 0 <= (date.fromisoformat(meta['filed']) - date.fromisoformat(anchor)).days <= 365:
        return []
    start, end, currency = dates[0]
    sales, income = (next((t for t in tags if (t, start, end, currency) in values), None) for tags in (SALES, INCOME))
    if not sales or not income:
        return []
    rows = []
    for _ in range(3):
        revenue = unique((sales, start, end, currency))
        net = unique((income, start, end, currency))
        eps = unique((EPS, start, end, currency + '/shares'))
        if not revenue or revenue <= 0 or net is None or revenue != int(revenue) or net != int(net):
            break
        rows.append(dict(**meta, currency=currency, revenue_tag=sales, income_tag=income, period=end,
                         revenue=int(revenue), net_income=int(net), eps=float(eps) if eps is not None else ''))
        # Les colonnes exclusivement américaines restent vides dans un dépôt IFRS.
        rows[-1].update(dict.fromkeys(af.FIELDS, ''))
        for tag, key in EXTRA.items():
            value = unique((tag, '' if key in af.BALANCE else start, end, currency))
            rows[-1][key] = af.amount(key, value)
        prior = [(s, e) for t, s, e, c in values if t == sales and c == currency
                 and (date.fromisoformat(start) - date.fromisoformat(e)).days == 1]
        if len(prior) != 1:
            break
        start, end = prior[0]
    return rows if len(rows) >= 2 else []


def build(index, folder):
    """Relire les documents téléchargés, sans deviner le LEI ni la référence du dépôt."""
    meta_fields = ('symbol', 'isin', 'lei', 'filed', 'path')
    columns = meta_fields + ('currency', 'revenue_tag', 'income_tag', 'period', 'revenue', 'net_income', 'eps')
    writer = csv.DictWriter(sys.stdout, columns + af.FIELDS, delimiter=';', lineterminator='\n')
    writer.writeheader()
    documents = {}
    with Path(index).open(encoding='utf-8', newline='') as source:
        for record in csv.DictReader(source, delimiter=';'):
            meta = {key: record[key] for key in meta_fields}
            symbol = meta['symbol']
            if not re.fullmatch(r'[A-Z0-9-]+[.]PA', symbol) or documents.setdefault(symbol, meta) != meta:
                raise ValueError(f'Identité AMF ambiguë pour {symbol}')
    for symbol, meta in sorted(documents.items()):
        facts = extract(Path(folder) / (symbol + '.zip'), meta['lei'])
        rows = statements(facts, meta)
        if not rows:
            raise ValueError(f'Exercices AMF absents ou ambigus pour {symbol}')
        writer.writerows(rows)


if __name__ == '__main__':
    build(sys.argv[1], sys.argv[2])
