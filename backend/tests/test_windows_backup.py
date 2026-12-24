"""Données synthétiques uniquement, aucune connexion à Supabase."""
from datetime import datetime, timedelta
import json
from pathlib import PureWindowsPath
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine

from app import db
import windows_backup as win


NOW = datetime(2026, 12, 24, 21, 2)
PHRASE = 'Phrase fictive pour les tests'
URI = 'postgresql://postgres.exemple:[YOUR-PASSWORD]@aws-0-test.pooler.supabase.com:5432/postgres'


@pytest.fixture
def source():
    engine = create_engine('sqlite://')
    db.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(db.favorites.insert().values(symbol='FAVORI_TEST', added_at=10))
        conn.execute(db.positions.insert().values(id='ex', symbol='FICTION', currency='EUR',
                     entry_price=100, quantity=2, portfolio_name='Épargne'))
    yield engine
    engine.dispose()


def test_encrypted_restore_overwrite_and_damage(source, tmp_path):
    path = win.save(source, tmp_path, PHRASE, NOW)
    raw = path.read_bytes()
    assert b'FAVORI_TEST' not in raw and PHRASE.encode() not in raw
    tables = json.loads(win.checked_copy(path, PHRASE))['tables']
    assert set(tables) == set(db.metadata.tables)
    assert tables['positions'][0]['portfolio_name'] == 'Épargne'
    assert tables['favorites'][0]['symbol'] == 'FAVORI_TEST'
    with pytest.raises(FileExistsError):
        win.save(source, tmp_path, PHRASE, NOW)
    assert path.read_bytes() == raw
    with pytest.raises(win.InvalidToken):
        win.checked_copy(path, 'autre phrase')
    path.write_bytes(raw[:80] + b'!' + raw[81:])
    with pytest.raises(win.InvalidToken):
        win.checked_copy(path, PHRASE)
    assert not win.already_saved(tmp_path, PHRASE, NOW)
    assert list(tmp_path.iterdir()) == [path]


def test_daily_catches_up_and_validates_existing_file(source, tmp_path):
    assert not win.already_saved(tmp_path, PHRASE, NOW)
    win.save(source, tmp_path, PHRASE, NOW)
    assert win.already_saved(tmp_path, PHRASE, NOW + timedelta(hours=12))
    assert not win.already_saved(tmp_path, PHRASE, NOW + timedelta(days=1))
    assert not win.already_saved(tmp_path, PHRASE, NOW - timedelta(seconds=1))


def test_never_publish_if_isolated_restore_fails(source, tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        raise ValueError('incompatible')

    monkeypatch.setattr(win, 'verify_backup', fail)
    with pytest.raises(ValueError):
        win.save(source, tmp_path, PHRASE, NOW)
    assert not list(tmp_path.iterdir())


def test_no_schedule_or_credentials_on_failed_setup(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(win, 'ask_settings', lambda: dict(phrase=PHRASE))
    monkeypatch.setattr(win, 'take_copy', MagicMock(side_effect=RuntimeError(PHRASE)))
    monkeypatch.setattr(win, 'schedule', lambda: pytest.fail('Aucune planification attendue'))
    assert win.run(tmp_path, 'setup') == 1
    assert PHRASE not in capsys.readouterr().out + (tmp_path / 'journal.txt').read_text('utf-8')
    assert not (tmp_path / win.CONFIG).exists()


def test_first_copy_before_activation_and_removal_preserves_it(tmp_path, monkeypatch):
    steps = []
    config = dict(phrase=PHRASE)

    def simulate(settings, folder, now):
        steps.append('copy')
        path = folder / 'test.xtb'
        path.write_bytes(b'copy')
        return path

    monkeypatch.setattr(win, 'ask_settings', lambda: config)
    monkeypatch.setattr(win, 'take_copy', simulate)
    monkeypatch.setattr(win, 'protect', lambda data: b'protected')
    monkeypatch.setattr(win, 'unlock', lambda blob: config)
    monkeypatch.setattr(win, 'schedule', lambda remove=False: steps.append('off' if remove else 'on'))
    assert win.run(tmp_path, 'setup') == 0
    assert (tmp_path / win.CONFIG).read_bytes() == b'protected'
    monkeypatch.setattr('builtins.input', lambda prompt: 'ARRET')
    assert win.run(tmp_path, 'disable') == 0
    assert not (tmp_path / win.CONFIG).exists()
    assert (tmp_path / 'copies' / 'test.xtb').read_bytes() == b'copy'
    assert steps == ['copy', 'on', 'off']


def test_restrict_uri_preserve_special_characters_and_enforce_tls(tmp_path, monkeypatch):
    password = 'é#%/[]: @+=?'
    url = win.source_url(URI + '?sslmode=disable', password)
    rendered = url.render_as_string(hide_password=False)
    assert win.source_url(rendered, None).password == password
    assert not url.query
    engine = MagicMock()
    factory = MagicMock(return_value=engine)
    monkeypatch.setattr(win, 'create_engine', factory)
    monkeypatch.setattr(win, 'save', MagicMock())
    win.take_copy(dict(uri=rendered, certificate='YQ==', phrase=PHRASE), tmp_path, NOW)
    options = factory.call_args.kwargs['connect_args']
    assert options['sslmode'] == 'verify-full' and options['sslrootcert']
    assert not list(tmp_path.iterdir())
    engine.dispose.assert_called_once()
    for bad in [URI.replace('.com', '.com.example'), URI + '?host=example', URI.replace('5432', '6543'),
                URI.replace('postgresql', 'mysql'), URI + '?service=test', URI.replace('aws-0-test', 'evil,x')]:
        with pytest.raises(ValueError):
            win.source_url(bad, password)


def test_task_uses_interactive_user_and_quoted_absolute_paths():
    service = MagicMock()
    exe = PureWindowsPath(r'C:\Mes outils\pythonw.exe')
    script = PureWindowsPath(r'C:\Mes outils\windows_backup.py')
    task = win.task_definition(service, 'test', exe, script, NOW)
    assert task.Principal.UserId == 'test' and task.Principal.LogonType == 3
    assert task.Principal.RunLevel == 0 and task.Settings.MultipleInstances == 2
    assert task.Settings.StartWhenAvailable
    assert [c.args for c in task.Triggers.Create.call_args_list] == [(2,), (9,)]
    assert task.Triggers.Create.return_value.StartBoundary.endswith('T21:00:00')
    action = task.Actions.Create.return_value
    assert action.Path == str(exe)
    assert action.Arguments == f'-E -s -B "{script}" daily'
    for err in (SimpleNamespace(excepinfo=None, hresult=-2147024894),
                SimpleNamespace(excepinfo=[0, -2147024894], hresult=-2147352567)):
        assert win.com_code(err) == 0x80070002
