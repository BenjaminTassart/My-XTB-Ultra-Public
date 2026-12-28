"""Contrôles du générateur hors ligne sur des dépôts synthétiques."""
from pathlib import Path
import runpy

import pytest

builder = runpy.run_path(str(Path(__file__).resolve().parents[2] / 'scripts/build_sec_archive.py'))
STOCK = {'symbol': 'TEST', 'isin': 'US0000000000'}


def test_cik_uses_full_symbol_or_verified_mapping():
    directory = dict(fields=['cik', 'name', 'ticker', 'exchange'], data=[
        [9, 'Autre', 'SAN', 'NYSE'], [1121404, 'Sanofi', 'SNY', 'Nasdaq'],
        [23, 'Un', 'T', 'NYSE'], [66, 'A', 'DUPE', 'NYSE'], [67, 'B', 'DUPE', 'Nasdaq'],
    ])
    ids = builder['issuers'](directory, ['SAN.PA', 'SAN', 'T.TO', 'T', 'DUPE'])
    assert ids == {'1121404': ['SAN.PA'], '9': ['SAN'], '23': ['T']}
    directory['data'][1][0] = 123
    with pytest.raises(ValueError):
        builder['issuers'](directory, ['SAN.PA'])


def submission():
    tags = ('Revenues', 'NetIncomeLoss', 'EarningsPerShareDiluted')
    return dict(period='20251231', filed='20260201', name='Test', cik='1', form='10-K', adsh='test',
                pre=[['1', str(i), tag, 'us-gaap/2025', tag] for i, tag in enumerate(tags)],
                num=[[tag, 'us-gaap/2025', end, 'USD', value] for end in ('20251231', '20241231')
                     for tag, value in zip(tags, ('100', '-5', '-0.01'))])


def test_common_period_currency_report_and_unique_facts():
    sub = submission()
    parse = builder['statements']
    assert [row['net_income'] for row in parse(sub, STOCK)] == [-5, -5]
    sub['num'].append(['EarningsPerShareDiluted', 'us-gaap/2025', '20251231', 'USD', '-0.02'])
    assert parse(sub, STOCK)[0]['eps'] == ''
    sub['num'].append(['Revenues', 'us-gaap/2025', '20251231', 'USD', '150'])
    assert not parse(sub, STOCK)
    sub = submission()
    sub['num'][1][3] = 'EUR'
    assert not parse(sub, STOCK)
    sub = submission()
    sub['pre'][1][0] = '2'
    assert not parse(sub, STOCK)
    sub = submission()
    for fact in sub['num'][3:]:
        fact[2] = '20231231'
    assert not parse(sub, STOCK)
