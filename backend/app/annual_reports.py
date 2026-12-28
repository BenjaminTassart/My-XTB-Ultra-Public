"""Comptes annuels historiques des émetteurs et des dépôts publics de la SEC."""
import csv
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path

from . import config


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
class SecFiling:
    source: str
    url: str
    currency: str
    isin: str
    filed: str
    income_basis: str
    note: str
    # Fin de mois normalisée par la SEC, montants en unités de la devise publiée.
    years: tuple[tuple[str, int, int, float | None], ...]

    def rows(self):
        return [dict(date=end, period='FY', currency=self.currency,
                     revenue=revenue, netIncome=net, eps=eps)
                for end, revenue, net, eps in self.years]


def _load_sec():
    basis = {
        'NetIncomeLoss': 'part du groupe',
        'ProfitLossAttributableToOwnersOfParent': 'part du groupe',
        'ProfitLoss': 'consolidé, intérêts minoritaires inclus',
        'NetIncomeLossAvailableToCommonStockholdersBasic': 'part des actionnaires ordinaires',
        'ProfitLossAttributableToOrdinaryEquityHoldersOfParentEntity': 'part des actionnaires ordinaires',
    }
    notes = {'DGE.L': 'Les ventes sont nettes des droits d’accise.',
             'SAN.PA': 'Le chiffre d’affaires correspond aux ventes nettes, hors autres produits.'}
    with Path(__file__).with_name('sec_annual.csv').open(encoding='utf-8', newline='') as source:
        for symbol, group in groupby(csv.DictReader(source, delimiter=';'), key=lambda r: r['symbol']):
            rows = list(group)
            first = rows[0]
            if symbol in FILINGS or any(len({r[key] for r in rows}) != 1 for key in
                                        ('cik', 'isin', 'accession', 'currency', 'filed', 'form', 'revenue_tag', 'income_tag')):
                raise ValueError(f'Archive annuelle incohérente pour {symbol}')
            accession = first['accession']
            folder = accession.replace('-', '')
            FILINGS[symbol] = SecFiling(
                source=f"{first['issuer']} · SEC {first['form']}",
                url=f"https://www.sec.gov/Archives/edgar/data/{first['cik']}/{folder}/{accession}-index.html",
                income_basis=basis[first['income_tag']],
                currency=first['currency'], isin=first['isin'], filed=first['filed'], note=notes.get(symbol, ''),
                years=tuple((r['period'], int(r['revenue']), int(r['net_income']),
                             float(r['eps']) if r['eps'] else None) for r in rows))


_load_sec()


def available(symbol):
    # Le mode annuel exclusif concerne les places hors US non couvertes par FMP.
    return symbol in FILINGS and '.' in symbol and not config.FMP_COVERS_WORLD
