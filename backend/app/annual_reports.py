"""Comptes annuels historiques saisis à partir des états consolidés des émetteurs."""
from dataclasses import dataclass

from . import config


@dataclass(frozen=True)
class Filing:
    source: str
    url: str
    currency: str
    # Année, chiffre d’affaires et résultat net part du groupe en millions, BPA dilué.
    years: tuple[tuple[int, float, float, float], ...]
    note: str = ''

    def rows(self):
        return [dict(date=f'{year}-12-31', period='FY', currency=self.currency,
                     revenue=round(revenue * 1_000_000), netIncome=round(net * 1_000_000), eps=eps)
                for year, revenue, net, eps in self.years]


FILINGS = {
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


def available(symbol):
    # Préserver les données du fournisseur si la couverture mondiale est activée.
    return symbol in FILINGS and not config.FMP_COVERS_WORLD
