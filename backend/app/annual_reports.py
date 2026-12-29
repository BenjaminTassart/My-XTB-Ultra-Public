"""Comptes annuels historiques des émetteurs et des dépôts publics AMF et SEC."""
import csv
import math
import re
from dataclasses import dataclass
from datetime import date
from itertools import groupby
from pathlib import Path

from . import annual_facts, config


@dataclass(frozen=True)
class Filing:
    source: str
    url: str
    currency: str
    # Année, chiffre d’affaires et résultat net part du groupe en millions, BPA dilué.
    years: tuple[tuple[int, float, float, float], ...]
    note: str = ''
    filed: str | None = None
    isin: str | None = None
    income_basis: str = 'part du groupe'
    provider: str = 'issuer'

    def rows(self):
        return [dict(date=f'{year}-12-31', period='FY', currency=self.currency,
                     revenue=round(revenue * 1_000_000), netIncome=round(net * 1_000_000), eps=eps)
                for year, revenue, net, eps in self.years]


FILINGS = {
    'ADS.DE': Filing(
        'adidas · Rapport annuel 2025, compte de résultat consolidé',
        'https://www.report.adidas-group.com/2025/en/consolidated-financial-statements/'
        'consolidated-income-statement.html',
        'EUR', ((2025, 24811, 1340, 7.51), (2024, 23683, 764, 4.28)),
        'Les chiffres incluent le résultat des activités abandonnées.'),
    'BAS.DE': Filing(
        'BASF · Rapport annuel 2025, compte de résultat consolidé',
        'https://report.basf.com/2025/en/financial-statements/statement-of-income.html',
        'EUR', ((2025, 59657, 1619, 1.81), (2024, 61444, 1298, 1.45)),
        'Le comparatif tient compte du reclassement des activités abandonnées.'),
    'BN.PA': Filing(
        'Danone · Résultats annuels 2025, p. 15',
        'https://www.danone.com/content/dam/corp/global/danonecom/investors/en-all-publications/'
        '2026/pressreleases/danonepr200226.pdf#page=15',
        'EUR', ((2025, 27283, 1825, 2.82), (2024, 27376, 2021, 3.13)),
        'Compte de résultat non audité dans le communiqué annuel.'),
    'OR.PA': Filing(
        'L’Oréal · Résultats annuels 2025, annexe 2',
        'https://www.loreal-finance.com/sites/default/files/2026-02/CPFY25ENv12.02%2017.00.pdf#page=14',
        'EUR', ((2025, 44052.0, 6127.2, 11.44), (2024, 43486.8, 6408.7, 11.95), (2023, 41182.5, 6184.0, 11.52))),
    'SU.PA': Filing(
        'Schneider Electric · Comptes consolidés 2025, p. 4',
        'https://www.se.com/ww/en/assets/564/document/528238/accounts-fy-results-2025.pdf#page=4',
        'EUR', ((2025, 40152, 4163, 7.33), (2024, 38153, 4269, 7.53))),
    'AI.PA': Filing(
        'Air Liquide · Document d’enregistrement universel 2025',
        'https://www.airliquide.com/sites/airliquide.com/files/2026-04/'
        'air-liquide-2025-universal-registration-document-eaccessible.pdf',
        'EUR', ((2025, 26940.2, 3517.9, 6.08), (2024, 27057.8, 3306.1, 5.72))),
    'MC.PA': Filing(
        'LVMH · Document d’enregistrement universel 2025',
        'https://urd.lvmh.com/en/2025',
        'EUR', ((2025, 80807, 10878, 21.85), (2024, 84683, 12550, 25.12), (2023, 86153, 15174, 30.33))),
    'ORA.PA': Filing(
        'Orange · Document d’enregistrement universel 2025, p. 164',
        'https://assets.orange.com/medias/domain12751/media101746/523989-ffp7njes6v.pdf#page=164',
        'EUR', ((2025, 40396, 538, 0.14), (2024, 40260, 2350, 0.82)),
        'Les chiffres comparatifs de 2024 tiennent compte du changement de périmètre en Espagne.'),
    'RUI.PA': Filing(
        'Rubis · Résultats annuels 2025',
        'https://www.rubis.fr/communique/rubis-resultats-annuels-2025-nouvelle-annee-record-'
        'resultat-net-part-du-groupe-en-hausse-de-19/',
        'EUR', ((2025, 6534, 309, 2.98), (2024, 6644, 342, 3.30)),
        'Le résultat publié en 2024 inclut la plus-value de cession de Rubis Terminal.'),
    'SAP.DE': Filing(
        'SAP · Formulaire 20-F 2025, F-5',
        'https://www.sap.com/docs/download/investors/2025/sap-2025-annual-report-form-20f.pdf',
        'EUR', ((2025, 36800, 7161, 6.10), (2024, 34176, 3124, 2.65), (2023, 31207, 6139, 5.20)),
        'Le résultat de 2023 inclut les activités abandonnées.'),
    'TTE.PA': Filing(
        'TotalEnergies · Formulaire 20-F 2025, F-9',
        'https://totalenergies.com/system/files/documents/totalenergies_form-20-f-2025_2026_en.pdf',
        'USD', ((2025, 182344, 13127, 5.78), (2024, 195610, 15758, 6.69), (2023, 218945, 21384, 8.67)),
        'Le chiffre d’affaires est net des droits d’accise. Les comptes sont publiés en dollars.'),
}


@dataclass(frozen=True)
class PublicFiling:
    source: str
    url: str
    currency: str
    isin: str
    filed: str
    income_basis: str
    note: str
    provider: str
    entity: str
    revenue_tag: str
    income_tag: str
    # Fin de mois normalisée pour la SEC, date de clôture pour l’AMF.
    years: tuple[tuple[str, int, int, float | None], ...]
    facts: tuple[dict[str, int], ...]
    form: str | None = None

    def rows(self):
        return [dict(date=end, period='FY', currency=self.currency,
                     revenue=revenue, netIncome=net, eps=eps)
                for end, revenue, net, eps in self.years]


BASIS = {
    'NetIncomeLoss': 'part du groupe',
    'ProfitLossAttributableToOwnersOfParent': 'part du groupe',
    'ProfitLoss': 'consolidé, intérêts minoritaires inclus',
    'NetIncomeLossAvailableToCommonStockholdersBasic': 'part des actionnaires ordinaires',
    'ProfitLossAttributableToOrdinaryEquityHoldersOfParentEntity': 'part des actionnaires ordinaires',
}
NOTES = {'DGE.L': 'Les ventes sont nettes des droits d’accise.',
         'SAN.PA': 'Le chiffre d’affaires correspond aux ventes nettes, hors autres produits.'}
AMF_ROOT = 'https://fr.ftp.opendatasoft.com/datadila/INFOFI/'
AMF_PATH = re.compile(r'[A-Za-z0-9]+/[0-9]{4}/[0-9]{2}/[A-Za-z0-9_-]+[.](?:zip|xbri)')
SOURCES = {}


def decode(symbol, rows):
    """Valider une publication entière sans accepter d’URL fournie par le collecteur."""
    if not isinstance(rows, list) or not 2 <= len(rows) <= 3 or not all(isinstance(r, dict) for r in rows):
        raise ValueError('Deux ou trois exercices nécessaires')
    first = rows[0]
    amf = 'lei' in first
    fields = {'symbol', 'isin', 'currency', 'filed', 'revenue_tag', 'income_tag'}
    fields.update(('lei', 'path') if amf else ('cik', 'accession', 'form', 'issuer'))
    required = fields | {'period', 'revenue', 'net_income', 'eps'}
    # Les dépôts déjà en cache peuvent ne contenir que le compte de résultat.
    expected = required | (set(annual_facts.FIELDS) if 'assets' in first else set())
    for row in rows:
        if set(row) != expected or any(
                not isinstance(row[k], str) or not row[k] or row[k] != first[k] for k in fields):
            raise ValueError('Données de publication incohérentes')
    if first['symbol'] != symbol or not re.fullmatch('[A-Z]{3}', first['currency']):
        raise ValueError('Titre ou devise invalide')
    filed = date.fromisoformat(first['filed'])
    if filed.isoformat() != first['filed']:
        raise ValueError('Date de dépôt invalide')
    if amf:
        entity = first['lei']
        if not re.fullmatch('[A-Z0-9]{20}', entity) or not AMF_PATH.fullmatch(first['path']):
            raise ValueError('Référence AMF invalide')
        url = AMF_ROOT + first['path']
        source = 'Rapport annuel · AMF / DILA (' + first['path'].split('.')[-1].upper() + ')'
    else:
        entity, accession, form = first['cik'], first['accession'], first['form']
        if not (re.fullmatch(r'[0-9]{1,10}', entity) and re.fullmatch(r'[0-9]{10}-[0-9]{2}-[0-9]{6}', accession)
                and form in ('10-K', '10-K/A', '20-F', '20-F/A') and len(first['issuer']) <= 160):
            raise ValueError('Référence SEC invalide')
        url = f"https://www.sec.gov/Archives/edgar/data/{entity}/{accession.replace('-', '')}/{accession}-index.html"
        source = f"{first['issuer']} · SEC {form}"
    years = []
    for row in rows:
        end = date.fromisoformat(row['period'])
        if end.isoformat() != row['period'] or end > filed or (not years and (filed-end).days > 365):
            raise ValueError('Clôture invalide')
        if years and not 345 <= (date.fromisoformat(years[-1][0]) - end).days <= 385:
            raise ValueError('Exercices non consécutifs')
        amounts = []
        for field in ('revenue', 'net_income'):
            value = row[field]
            if type(value) not in (str, int) or not re.fullmatch(r'-?[0-9]{1,15}', str(value)):
                raise ValueError('Montant invalide')
            amounts.append(int(value))
        eps = None if row['eps'] == '' else float(row['eps'])
        if amounts[0] <= 0 or isinstance(row['eps'], bool) or (eps is not None and (not math.isfinite(eps) or abs(eps) > 1e6)):
            raise ValueError('Montant hors limites')
        years.append((row['period'], *amounts, eps))
    return PublicFiling(source, url, first['currency'], first['isin'], first['filed'],
                        BASIS[first['income_tag']], NOTES.get(symbol, ''), 'amf' if amf else 'sec',
                        entity, first['revenue_tag'], first['income_tag'], tuple(years),
                        tuple(annual_facts.validate(r) for r in rows), first.get('form'))


def _load(filename):
    with Path(__file__).with_name(filename).open(encoding='utf-8', newline='') as source:
        for symbol, group in groupby(csv.DictReader(source, delimiter=';'), key=lambda r: r['symbol']):
            if symbol in SOURCES:
                raise ValueError(f'Archive annuelle en double pour {symbol}')
            filing = decode(symbol, list(group))
            SOURCES[symbol] = filing
            # Conserver les liens directs et les notes des publications déjà relues.
            FILINGS.setdefault(symbol, filing)


_load('sec_annual.csv')
_load('amf_annual.csv')


def available(symbol):
    # Le mode annuel exclusif concerne les places hors US non couvertes par FMP.
    return symbol in FILINGS and '.' in symbol and not config.FMP_COVERS_WORLD
