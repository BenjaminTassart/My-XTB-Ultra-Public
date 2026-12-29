"""Champs annuels communs aux collecteurs et au contrôle des dépôts."""
import re

# Les postes du bilan sont des montants à la clôture. Les flux couvrent l’exercice.
# Les échéances de la dette longue ne suffisent pas à établir toute la dette courante.
BALANCE = {
    'assets': ('Assets', 'Assets'),
    'liabilities': ('Liabilities', 'Liabilities'),
    'parent_equity': ('StockholdersEquity', 'EquityAttributableToOwnersOfParent'),
    'total_equity': ('StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest', 'Equity'),
    'cash': ('CashAndCashEquivalentsAtCarryingValue', 'CashAndCashEquivalents'),
    'long_debt': ('LongTermDebtNoncurrent', 'LongtermBorrowings'),
    'debt_with_leases': ('LongTermDebtAndCapitalLeaseObligations', None),
    'current_maturities': ('LongTermDebtCurrent', 'CurrentPortionOfLongtermBorrowings'),
    'current_debt': ('DebtCurrent', 'CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings'),
}
FLOWS = {
    'operating': ('NetCashProvidedByUsedInOperatingActivities', 'CashFlowsFromUsedInOperatingActivities'),
    'investing': ('NetCashProvidedByUsedInInvestingActivities', 'CashFlowsFromUsedInInvestingActivities'),
    'financing': ('NetCashProvidedByUsedInFinancingActivities', 'CashFlowsFromUsedInFinancingActivities'),
    'capex': ('PaymentsToAcquirePropertyPlantAndEquipment',
              'PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities'),
}
FIELDS = tuple(BALANCE) + tuple(FLOWS)
NONNEGATIVE = (set(BALANCE) - {'parent_equity', 'total_equity'}) | {'capex'}


def columns(ifrs):
    index = 1 if ifrs else 0
    return {pair[index]: key for key, pair in (BALANCE | FLOWS).items() if pair[index]}


def amount(key, value):
    """Ne pas arrondir un fait, inverser son signe ou remplacer une absence par zéro."""
    if value is None or not value.is_finite() or abs(value) >= 10**15 or value != int(value):
        return ''
    if key in NONNEGATIVE and value < 0:
        return ''
    return int(value)


def validate(row):
    facts = {}
    for key in FIELDS:
        value = row.get(key, '')
        if value == '':
            continue
        if type(value) not in (str, int) or not re.fullmatch(r'-?[0-9]{1,15}', str(value)):
            raise ValueError('Montant du bilan ou des flux invalide')
        if key in NONNEGATIVE and int(value) < 0:
            raise ValueError('Signe incohérent pour le bilan ou les investissements')
        facts[key] = int(value)
    if 'assets' in facts and facts.get('cash', 0) > facts['assets']:
        raise ValueError('Trésorerie supérieure au total de l’actif')
    if 'liabilities' in facts and facts.get('current_debt', 0) + facts.get('long_debt', 0) > facts['liabilities']:
        raise ValueError('Emprunts supérieurs au total des passifs')
    return facts
