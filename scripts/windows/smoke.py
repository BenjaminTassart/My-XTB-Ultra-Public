"""Contrôle du paquet installé sur Windows avec un profil et des données jetables."""
from datetime import datetime
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile


def main():
    if sys.platform != 'win32' or os.environ.get('GITHUB_ACTIONS') != 'true':
        raise SystemExit('Test réservé à la machine Windows éphémère de la CI.')
    home = Path(os.environ['LOCALAPPDATA']) / 'MyXtbUltra' / 'Sauvegarde'
    sys.path.insert(0, str(home / 'outil'))
    os.environ['DATABASE_URL'] = 'sqlite://'
    import windows_backup as win
    from app import db

    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        settings = {'phrase': secrets.token_urlsafe(24)}
        win.remember(root, settings)
        blob = (root / win.CONFIG).read_bytes()
        assert settings['phrase'].encode() not in blob
        assert win.unlock(blob) == settings
        db.init()
        db.add_favorite('EXEMPLE')
        path = win.save(db.engine, root, settings['phrase'], datetime.now())
        data = json.loads(win.checked_copy(path, settings['phrase']))
        assert data['tables']['favorites'][0]['symbol'] == 'EXEMPLE'
        assert win.already_saved(root, settings['phrase'], datetime.now())

    # La tâche ne peut accéder à aucune base réelle. Elle est retirée immédiatement.
    win.TASK = 'Test My XTB Ultra ' + secrets.token_hex(8) + ' '
    try:
        win.schedule()
        win.schedule()
    finally:
        win.schedule(remove=True)
    print('Paquet Windows, protection du profil, tâche et restauration vérifiés.')


if __name__ == '__main__':
    main()
