"""Note sectorielle F1 sur les comptes annuels. Tous les critères ont le même poids."""
from decimal import Decimal, ROUND_HALF_UP
from math import isfinite

MIN_PEERS = 5
CRITERIA = ('netMargin', 'revenueGrowth', 'liabilitiesRate', 'operatingRate')


def points(ratios):
    """Comparer au centième de point de pourcentage affiché, y compris pour les pertes."""
    result = {}
    for key in CRITERIA:
        value = ratios.get(key)
        if type(value) in (float, int) and isfinite(value):
            result[key] = int((Decimal(str(value * 100)) * 100).to_integral_value(rounding=ROUND_HALF_UP))
    return result


def grade(target, peers):
    """Les pairs sont déjà dédoublonnés et filtrés par année, secteur et périmètre."""
    parts, scores = {}, []
    for key in CRITERIA:
        lower = key == 'liabilitiesRate'
        value = target.get(key)
        sample = [p[key] for p in peers if key in p]
        n = len(sample)
        part = dict(score=None, count=n, lower=lower)
        parts[key] = part
        if value is None or n < MIN_PEERS:
            part['reason'] = 'missing' if value is None else 'sample'
            continue
        below = sum(x < value for x in sample)
        tied = sample.count(value)
        beaten = n - below - tied if lower else below
        # Un demi-point par égalité. Arrondi à l'entier le plus proche, 0,5 vers le haut.
        score = (100 * (2 * beaten + tied) + n) // (2 * n)
        part.update(score=score, beaten=beaten, tied=tied)
        scores.append(score)
    total = None
    if len(scores) == len(CRITERIA):
        total = (sum(scores) + len(scores) // 2) // len(scores)
    return dict(version='F1', minimum=MIN_PEERS, total=total, coverage=len(scores), parts=parts)
