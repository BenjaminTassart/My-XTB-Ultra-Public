"""Répertoire local de recherche. L'inclusion ne garantit pas la disponibilité du cours."""
from . import universe

# Libellés indépendants de l'ordre des secteurs et des réponses des fournisseurs.
_NAMES = {
    'AAPL': 'Apple', 'MSFT': 'Microsoft', 'NVDA': 'NVIDIA', 'ORCL': 'Oracle', 'ADBE': 'Adobe',
    'GOOGL': 'Alphabet A (Google)', 'GOOG': 'Alphabet C (Google)', 'META': 'Meta Platforms (Facebook)',
    'NFLX': 'Netflix', 'DIS': 'Walt Disney', 'CMCSA': 'Comcast', 'AMZN': 'Amazon', 'TSLA': 'Tesla',
    'HD': 'Home Depot', 'MCD': 'McDonald’s', 'NKE': 'Nike', 'WMT': 'Walmart', 'COST': 'Costco',
    'PG': 'Procter & Gamble', 'KO': 'Coca-Cola', 'PEP': 'PepsiCo', 'LLY': 'Eli Lilly',
    'JNJ': 'Johnson & Johnson', 'ABBV': 'AbbVie', 'MRK': 'Merck & Co', 'UNH': 'UnitedHealth Group',
    'JPM': 'JPMorgan Chase', 'BAC': 'Bank of America', 'WFC': 'Wells Fargo', 'GS': 'Goldman Sachs',
    'V': 'Visa', 'CAT': 'Caterpillar', 'GE': 'GE Aerospace', 'HON': 'Honeywell', 'UPS': 'United Parcel Service',
    'RTX': 'RTX', 'XOM': 'Exxon Mobil', 'CVX': 'Chevron', 'COP': 'ConocoPhillips', 'SLB': 'SLB',
    'EOG': 'EOG Resources', 'LIN': 'Linde', 'APD': 'Air Products and Chemicals', 'SHW': 'Sherwin-Williams',
    'FCX': 'Freeport-McMoRan', 'NEM': 'Newmont', 'PLD': 'Prologis', 'AMT': 'American Tower',
    'EQIX': 'Equinix', 'O': 'Realty Income', 'PSA': 'Public Storage', 'NEE': 'NextEra Energy',
    'SO': 'Southern Company', 'DUK': 'Duke Energy', 'AEP': 'American Electric Power', 'EXC': 'Exelon',
    'SNDK': 'SanDisk', 'AMD': 'Advanced Micro Devices', 'IBM': 'IBM',
    'TTE.PA': 'TotalEnergies', 'RUI.PA': 'Rubis', 'ORA.PA': 'Orange', 'MC.PA': 'LVMH',
    'AI.PA': 'Air Liquide', 'BNP.PA': 'BNP Paribas', 'SAN.PA': 'Sanofi', 'AIR.PA': 'Airbus',
    'SU.PA': 'Schneider Electric', 'OR.PA': 'L’Oréal', 'RMS.PA': 'Hermès International',
    'CS.PA': 'AXA', 'BN.PA': 'Danone', 'DG.PA': 'Vinci', 'GLE.PA': 'Société Générale',
    'ACA.PA': 'Crédit Agricole', 'VIE.PA': 'Veolia Environnement', 'SAF.PA': 'Safran',
    'SAP.DE': 'SAP', 'SIE.DE': 'Siemens', 'ALV.DE': 'Allianz', 'BMW.DE': 'BMW',
    'DTE.DE': 'Deutsche Telekom', 'ADS.DE': 'Adidas', 'BAS.DE': 'BASF', 'MBG.DE': 'Mercedes-Benz',
    'SHEL.L': 'Shell', 'AZN.L': 'AstraZeneca', 'HSBA.L': 'HSBC Holdings', 'BP.L': 'BP',
}
_ETFS = {
    'WPEA.PA': 'iShares MSCI World Swap PEA', 'CW8.PA': 'Amundi MSCI World Swap',
    'DCAM.PA': 'Amundi PEA Monde MSCI World', 'ESE.PA': 'BNP Paribas Easy S&P 500',
    'CAC.PA': 'Amundi CAC 40 Dist', 'SPY': 'SPDR S&P 500', 'VOO': 'Vanguard S&P 500',
    'QQQ': 'Invesco QQQ Nasdaq 100', 'VTI': 'Vanguard Total Stock Market',
}
_ISINS = {
    'WPEA.PA': 'IE0002XZSHO1', 'CW8.PA': 'LU1681043599', 'DCAM.PA': 'FR001400U5Q4',
    'ESE.PA': 'FR0011550185', 'CAC.PA': 'FR0007052782', 'RUI.PA': 'FR0013269123',
    'ORA.PA': 'FR0000133308', 'TTE.PA': 'FR0000120271', 'MC.PA': 'FR0000121014',
    'AI.PA': 'FR0000120073', 'AAPL': 'US0378331005', 'MSFT': 'US5949181045',
}
_PLACES = {'PA': 'Paris', 'DE': 'XETRA', 'L': 'Londres'}
ITEMS = {
    symbol: dict(symbol=symbol, name=name, isin=_ISINS.get(symbol),
                 kind='ETF' if symbol in _ETFS else 'Action',
                 place=_PLACES.get(symbol.partition('.')[2], 'États-Unis'))
    for symbol, name in ({s: s for s in universe.SYMBOLS} | _NAMES | _ETFS).items()
}


def is_etf(symbol):
    return symbol in _ETFS
