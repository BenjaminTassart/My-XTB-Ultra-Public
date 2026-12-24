"""Les contrôles utilisent uniquement des bases de test."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
from sqlalchemy import create_engine, inspect

from test_api import client, fake_http
from app import db
import backup_database
from restore_database import restore, verify_backup


def test_private_copy_and_isolated_check(client, tmp_path, monkeypatch):
    db.add_favorite('ABC')
    path = backup_database.backup(tmp_path / 'copy.json')
    if os.name == 'posix':
        assert path.stat().st_mode & 0o077 == 0
    assert list(tmp_path.iterdir()) == [path]
    monkeypatch.setattr(db.engine, 'connect', lambda: pytest.fail('Accès à la base source'))
    verify_backup(path)


def test_failed_rehearsal_never_publishes_or_leaves_temp(client, tmp_path, monkeypatch):
    def fail(source, *, expected):
        assert Path(source).is_file()
        raise ValueError('Restauration impossible')

    monkeypatch.setattr(backup_database, 'verify_backup', fail)
    with pytest.raises(ValueError, match='impossible'):
        backup_database.backup(tmp_path / 'copy.json')
    assert not list(tmp_path.iterdir())


def test_no_overwrite_even_if_another_process_wins(client, tmp_path, monkeypatch):
    target = tmp_path / 'copy.json'

    def another_writer(source, *, expected):
        target.write_bytes(b'original')

    monkeypatch.setattr(backup_database, 'verify_backup', another_writer)
    with pytest.raises(FileExistsError):
        backup_database.backup(target)
    assert target.read_bytes() == b'original'
    assert list(tmp_path.iterdir()) == [target]


def test_refuse_nonempty_legacy_target_before_migration(client, tmp_path, monkeypatch):
    path = backup_database.backup(tmp_path / 'source.json')
    target = create_engine('sqlite://')
    monkeypatch.setattr(db, 'engine', target)
    with target.begin() as c:
        c.exec_driver_sql('CREATE TABLE positions (id TEXT PRIMARY KEY)')
        c.exec_driver_sql("INSERT INTO positions VALUES ('existant')")
    with pytest.raises(ValueError, match='vide'):
        restore(path)
    assert inspect(target).get_table_names() == ['positions']
    assert [col['name'] for col in inspect(target).get_columns('positions')] == ['id']


def test_backup_v6_upgrade_keeps_lot_and_verifies_without_writing(client, tmp_path, monkeypatch):
    path = backup_database.backup(tmp_path / 'source.json')
    data = json.loads(path.read_text('utf-8'))
    data['version'] = 6
    row = dict(id='test', symbol='RUI.PA', quantity=1, entry_price=11.5, currency='EUR')
    data['tables']['positions'] = [row]
    path.write_text(json.dumps(data), encoding='utf-8')
    verify_backup(path)
    assert not db.records(db.positions)
    monkeypatch.setattr(db, 'engine', create_engine('sqlite://'))
    restore(path)
    assert db.records(db.positions) == [dict(row, portfolio_name='Principal')]


def test_cli_checks_copy_without_db_and_rejects_malformed_file(client, tmp_path):
    root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env.pop('DATABASE_URL', None)

    def cli(*args):
        return subprocess.run([sys.executable, *args], env=env, cwd=tmp_path,
                              capture_output=True, text=True, timeout=30)

    assert cli(root / 'backup_database.py', tmp_path).returncode != 0
    assert not list(tmp_path.iterdir())
    env['DATABASE_URL'] = str(db.engine.url)
    for _ in range(2):
        assert cli(root / 'backup_database.py', tmp_path).returncode == 0
    copies = list(tmp_path.glob('xtb-backup-*.json'))
    assert len(copies) == 2
    env.pop('DATABASE_URL')
    cmd = (root / 'restore_database.py', copies[0], '--verify-only')
    assert cli(*cmd).returncode == 0
    copies[0].write_text('{"private-example":', encoding='utf-8')
    error = cli(*cmd)
    assert error.returncode != 0 and 'private-example' not in error.stderr
    assert not (tmp_path / 'local.db').exists()


@pytest.mark.parametrize('bad_version', [True, 8.0, 0, 9])
def test_reject_invalid_version_before_creation(client, tmp_path, bad_version):
    path = backup_database.backup(tmp_path / 'test.json')
    data = json.loads(path.read_text('utf-8'))
    data['version'] = bad_version
    path.write_text(json.dumps(data), encoding='utf-8')
    with pytest.raises(ValueError, match='version'):
        verify_backup(path)
