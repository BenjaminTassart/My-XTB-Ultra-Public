"""Copie cohérente des données suivie d'une restauration isolée avant publication."""
import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

from sqlalchemy import select
from app import db
from restore_database import verify_backup


def read_snapshot(engine):
    """Lire toutes les tables de l'application dans une même transaction."""
    with engine.connect() as conn:
        if conn.dialect.name == 'postgresql':
            conn = conn.execution_options(isolation_level='REPEATABLE READ')
        with conn.begin():
            if conn.dialect.name == 'postgresql':
                conn.exec_driver_sql('SET TRANSACTION READ ONLY')
                # PostgreSQL refuse la lecture si une politique RLS filtrerait des lignes.
                # Cette option n'accorde aucun droit supplémentaire au compte de sauvegarde.
                conn.exec_driver_sql('SET LOCAL row_security = off')
            elif conn.dialect.name == 'sqlite':
                # Le pilote sqlite3 en mode historique ne lance pas BEGIN sur un SELECT.
                if not conn.connection.driver_connection.in_transaction:
                    conn.exec_driver_sql('BEGIN')
            tables = {table.name: [dict(r) for r in conn.execute(select(table)).mappings()]
                      for table in db.metadata.sorted_tables}
    return {'format': 'my-xtb-ultra-full-backup', 'version': 8,
            'created_at': datetime.now(timezone.utc).isoformat(), 'tables': tables}


def backup(destination):
    output = Path(destination)
    if output.exists():
        raise FileExistsError(output)
    data = read_snapshot(db.engine)
    # Même volume pour la publication atomique. Un échec ne remplace jamais une copie.
    with NamedTemporaryFile(dir=output.parent, delete_on_close=False, mode='w',
                            encoding='utf-8', prefix='.xtb-', suffix='.tmp') as tmp:
        json.dump(data, tmp, ensure_ascii=False, indent=2, allow_nan=False)
        tmp.flush()
        os.fsync(tmp.fileno())
        tmp.close()
        verify_backup(tmp.name, expected=data['tables'])
        os.link(tmp.name, output)
    return output


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Sauvegarder et vérifier une base sans la modifier.')
    parser.add_argument('destination', help='Nouveau fichier JSON hors du dépôt, ou dossier privé existant.')
    args = parser.parse_args()
    if not os.environ.get('DATABASE_URL', '').strip():
        parser.error('Définir explicitement DATABASE_URL pour la base source.')
    target = Path(args.destination)
    if target.is_dir():
        target = target / datetime.now(timezone.utc).strftime('xtb-backup-%Y%m%dT%H%M%S%fZ.json')
    try:
        backup(target)
    except FileExistsError:
        parser.exit(1, 'Une copie existe déjà. Aucun remplacement.\n')
    except Exception as exc:
        parser.exit(1, f'Échec de la sauvegarde ou du contrôle ({type(exc).__name__}).\n')
    print('Sauvegarde vérifiée par restauration. Conserver cette copie dans un emplacement privé.')
