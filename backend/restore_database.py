"""Restaurer une sauvegarde complète dans une base vide uniquement."""
import argparse
import json
import os
from pathlib import Path
from sqlalchemy import select, insert
from app import db


def restore(source):
    data = json.loads(Path(source).read_text(encoding='utf-8'))
    tables = {t.name: t for t in db.metadata.sorted_tables}
    if data.get('version') in (1, 2, 3, 4) and isinstance(data.get('tables'), dict):
        data['tables'].setdefault('alert_events', [])
    if data.get('version') in (1, 2) and isinstance(data.get('tables'), dict):
        data['tables'].setdefault('cash', [])
        data['tables'].setdefault('cash_values', [])
    if data.get('version') == 1 and set(data.get('tables', {})) == set(tables) - {'ledger', 'valuations'}:
        data['tables'].update(ledger=[], valuations=[])
    if data.get('format') != 'my-xtb-ultra-full-backup' or data.get('version') not in (1, 2, 3, 4, 5, 6, 7) or set(data.get('tables', {})) != set(tables):
        raise ValueError('Format ou version de sauvegarde incompatible.')
    for name, table in tables.items():
        rows = data['tables'][name]
        if name == 'positions' and data['version'] < 7 and isinstance(rows, list):
            for row in rows:
                if isinstance(row, dict):
                    row['portfolio_name'] = 'Principal'
        if name in ('alerts', 'alert_events') and data['version'] < 6 and isinstance(rows, list):
            for row in rows:
                if isinstance(row, dict):
                    row.update(daily=False, daily_change=None)
        if name == 'alerts' and data['version'] < 4 and isinstance(rows, list):
            for row in rows:
                if isinstance(row, dict):
                    row.update(recurring=False, observed_at=None)
        if not isinstance(rows, list) or any(not isinstance(row, dict) or set(row) != set(table.c.keys()) for row in rows):
            raise ValueError('Structure de table incompatible : ' + name)
    db.init()
    with db.engine.begin() as c:
        for table in tables.values():
            if c.execute(select(table).limit(1)).first() is not None:
                raise ValueError('Restauration refusée : la base cible doit être vide.')
        for name, table in tables.items():
            if data['tables'][name]:
                c.execute(insert(table), data['tables'][name])
        # Vérifier avant validation de la transaction, indépendamment de l'ordre SQL.
        for name, table in tables.items():
            keys = tuple(table.primary_key.columns.keys())

            def identity(row):
                return tuple(row[k] for k in keys)

            expected = {identity(row): row for row in data['tables'][name]}
            actual = {identity(row): dict(row) for row in c.execute(select(table)).mappings()}
            if actual != expected:
                raise ValueError('Contenu restauré différent pour la table ' + name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Restaurer vers une base vide, serveur arrêté.')
    parser.add_argument('source')
    parser.add_argument('--confirm', required=True, choices=['RESTAURER'])
    args = parser.parse_args()
    if not os.environ.get('DATABASE_URL'):
        parser.error('Définir explicitement DATABASE_URL pour la base cible vide.')
    restore(args.source)
    print('Restauration terminée.')
