"""Restaurer une sauvegarde complète dans une base vide uniquement."""
import argparse
import json
import os
from pathlib import Path
from sqlalchemy import create_engine, inspect, select, insert
from app import db


def _load(source):
    data = json.loads(source if isinstance(source, bytes) else Path(source).read_text(encoding='utf-8'))
    if (not isinstance(data, dict) or data.get('format') != 'my-xtb-ultra-full-backup'
            or type(data.get('version')) is not int or not 1 <= data['version'] <= 8
            or not isinstance(data.get('tables'), dict)):
        raise ValueError('Format ou version de sauvegarde incompatible.')
    tables = {t.name: t for t in db.metadata.sorted_tables}
    if data['version'] < 8:
        data['tables'].setdefault('portfolio_values', [])
    if data.get('version') in (1, 2, 3, 4):
        data['tables'].setdefault('alert_events', [])
    if data.get('version') in (1, 2):
        data['tables'].setdefault('cash', [])
        data['tables'].setdefault('cash_values', [])
    if data.get('version') == 1 and set(data.get('tables', {})) == set(tables) - {'ledger', 'valuations'}:
        data['tables'].update(ledger=[], valuations=[])
    if set(data['tables']) != set(tables):
        raise ValueError('Format ou version de sauvegarde incompatible.')
    for name, table in tables.items():
        rows = data['tables'][name]
        if name == 'cash' and data['version'] < 8 and isinstance(rows, list):
            for row in rows:
                if isinstance(row, dict):
                    row['portfolio_name'] = None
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
    return data['tables']


def _insert_and_compare(engine, rows):
    tables = {t.name: t for t in db.metadata.sorted_tables}
    with engine.begin() as c:
        for table in tables.values():
            if c.execute(select(table).limit(1)).first() is not None:
                raise ValueError('Restauration refusée : la base cible doit être vide.')
        for name, table in tables.items():
            if rows[name]:
                c.execute(insert(table), rows[name])
        # Vérifier avant validation de la transaction, indépendamment de l'ordre SQL.
        for name, table in tables.items():
            keys = tuple(table.primary_key.columns.keys())

            def identity(row):
                return tuple(row[k] for k in keys)

            expected = {identity(row): row for row in rows[name]}
            actual = {identity(row): dict(row) for row in c.execute(select(table)).mappings()}
            if len(expected) != len(rows[name]) or actual != expected:
                raise ValueError('Contenu restauré différent pour la table ' + name)


def verify_backup(source, *, expected=None):
    """Vérifier un chemin ou des octets déchiffrés en mémoire, sans toucher à la source."""
    rows = _load(source)
    if expected is not None and rows != expected:
        raise ValueError('La copie ne correspond pas à la lecture initiale.')
    isolated = create_engine('sqlite://')
    try:
        db.metadata.create_all(isolated)
        _insert_and_compare(isolated, rows)
    finally:
        isolated.dispose()


def restore(source):
    rows = _load(source)
    # Refuser une cible occupée avant db.init(), qui peut migrer d'anciennes tables.
    with db.engine.connect() as conn:
        existing = set(inspect(conn).get_table_names())
        for table in db.metadata.sorted_tables:
            if table.name in existing and conn.execute(select(1).select_from(table).limit(1)).first():
                raise ValueError('Restauration refusée : la base cible doit être vide.')
    db.init()
    _insert_and_compare(db.engine, rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Tester une copie ou restaurer vers une base vide.')
    parser.add_argument('source')
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--verify-only', action='store_true', help='Vérifier en mémoire sans toucher à la base.')
    mode.add_argument('--confirm', choices=['RESTAURER'])
    args = parser.parse_args()
    if not args.verify_only and not os.environ.get('DATABASE_URL', '').strip():
        parser.error('Définir explicitement DATABASE_URL pour la base cible vide.')
    try:
        if args.verify_only:
            verify_backup(args.source)
            print('Restauration de contrôle réussie en mémoire.')
        else:
            restore(args.source)
            print('Restauration terminée.')
    except Exception as exc:
        parser.exit(1, f'Échec du contrôle ou de la restauration ({type(exc).__name__}).\n')
