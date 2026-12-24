"""Copie locale de My XTB Ultra. Aucun secret dans les arguments ou le journal."""
import base64
from datetime import datetime, timedelta
from getpass import getpass
import json
import os
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

if __name__ == '__main__':
    # Ignorer les réglages de développement de la machine, y compris pour le contrôle.
    os.environ['DATABASE_URL'] = 'sqlite://'
    for key in list(os.environ):
        if key.startswith('PG'):
            del os.environ[key]

from backup_database import read_snapshot
from restore_database import verify_backup

FORMAT = b'MyXTB-Win-1\n'
HOUR = 21
TASK = 'My XTB Ultra - Sauvegarde '
CONFIG = 'connexion.dpapi'


def cipher(phrase, salt):
    kdf = Scrypt(salt=salt, length=32, n=2**17, r=8, p=1)
    return Fernet(base64.urlsafe_b64encode(kdf.derive(phrase.encode('utf-8'))))


def encode(data, phrase):
    salt = os.urandom(16)
    raw = json.dumps(data, ensure_ascii=False, allow_nan=False).encode('utf-8')
    return FORMAT + salt + cipher(phrase, salt).encrypt(raw)


def checked_copy(path, phrase, expected=None):
    raw = path.read_bytes()
    if not raw.startswith(FORMAT) or len(raw) <= len(FORMAT) + 16:
        raise InvalidToken
    payload = raw[len(FORMAT):]
    clear = cipher(phrase, payload[:16]).decrypt(payload[16:])
    verify_backup(clear, expected=expected)
    return clear


def publish(path, payload, check):
    # Le fichier temporaire et sa destination sont sur le même volume NTFS.
    with NamedTemporaryFile(dir=path.parent, delete_on_close=False, prefix='.xtb-') as tmp:
        tmp.write(payload)
        tmp.flush()
        os.fsync(tmp.fileno())
        tmp.close()
        check(Path(tmp.name))
        os.link(tmp.name, path)
    return path


def save(engine, folder, phrase, now):
    data = read_snapshot(engine)
    name = now.strftime('xtb-%Y%m%d-%H%M%S-%f.xtb')
    return publish(folder / name, encode(data, phrase),
                   lambda temp: checked_copy(temp, phrase, data['tables']))


def already_saved(folder, phrase, now):
    # À la connexion du matin, ne rattraper que la dernière échéance de 21 h.
    start = now.replace(hour=HOUR, minute=0, second=0, microsecond=0)
    if start > now:
        start -= timedelta(days=1)
    for path in sorted(folder.glob('xtb-*.xtb'), reverse=True):
        try:
            when = datetime.strptime(path.name, 'xtb-%Y%m%d-%H%M%S-%f.xtb')
            if start <= when <= now:
                checked_copy(path, phrase)
                return True
        except (ValueError, InvalidToken, OSError):
            continue
    return False


def source_url(uri, password):
    url = make_url(uri)
    if (url.drivername not in ('postgres', 'postgresql', 'postgresql+psycopg')
            or not re.fullmatch(r'[a-z0-9-]+\.pooler\.supabase\.com', url.host or '')
            or url.port not in (None, 5432) or url.database != 'postgres'
            or not re.fullmatch(r'[a-zA-Z0-9_-]+\.[a-z0-9]+', url.username or '')
            or set(url.query) - {'sslmode'}):
        raise ValueError('URI Session pooler invalide')
    password = password or url.password
    if not password or re.fullmatch(r'\[YOUR[-_]PASSWORD\]', password, flags=re.I):
        raise ValueError('Mot de passe manquant')
    return url.set(drivername='postgresql+psycopg', port=5432, password=password, query={})


def take_copy(settings, folder, now):
    url = source_url(settings['uri'], None)
    # Le certificat public est conservé dans la configuration pour rester disponible
    # après suppression ou déplacement du fichier téléchargé.
    with NamedTemporaryFile(dir=folder, delete_on_close=False, suffix='.crt') as cert:
        cert.write(base64.b64decode(settings['certificate'], validate=True))
        cert.close()
        engine = create_engine(url, connect_args={
            'sslmode': 'verify-full', 'sslrootcert': cert.name, 'connect_timeout': 15,
            'prepare_threshold': None, 'application_name': 'My XTB Ultra Backup',
        })
        try:
            return save(engine, folder, settings['phrase'], now)
        finally:
            engine.dispose()


def secret(prompt):
    if not sys.stdin or not sys.stdin.isatty():
        raise ValueError('Console interactive requise')
    return getpass(prompt)


def ask_settings():
    print('Supabase > Connect > Session pooler > URI (port 5432).')
    print('Colle le modèle avec [YOUR-PASSWORD] ou ton URI complète. La saisie restera masquée.')
    uri = secret('URI de connexion : ').strip()
    password = make_url(uri).password
    if not password or re.fullmatch(r'\[YOUR[-_]PASSWORD\]', password, flags=re.I):
        password = secret('Mot de passe de la base Supabase : ')
    url = source_url(uri, password)
    print('Dans Supabase, télécharge le certificat racine SSL depuis les paramètres de la base.')
    path = Path(input('Glisse le fichier .crt ici, puis valide : ').strip().strip('"'))
    if path.stat().st_size > 65536 or b'BEGIN CERTIFICATE' not in path.read_bytes():
        raise ValueError('Certificat invalide')
    print('Choisis une phrase de sauvegarde distincte. Conserve-la aussi hors du PC.')
    phrase = secret('Phrase de sauvegarde (16 caractères ou plus) : ')
    if len(phrase.strip()) < 16 or phrase == password or phrase != secret('Confirme la phrase : '):
        raise ValueError('Phrase trop courte, identique au mot de passe ou différente de la confirmation')
    return dict(uri=url.render_as_string(hide_password=False), phrase=phrase,
                certificate=base64.b64encode(path.read_bytes()).decode('ascii'))


def protect(settings):
    import win32crypt
    return win32crypt.CryptProtectData(json.dumps(settings).encode(), 'My XTB Ultra',
                                       None, None, None, 1)


def unlock(blob):
    import win32crypt
    return json.loads(win32crypt.CryptUnprotectData(blob, None, None, None, 1)[1])


def remember(root, settings):
    encrypted = protect(settings)
    with NamedTemporaryFile(dir=root, delete=False) as tmp:
        path = Path(tmp.name)
        try:
            tmp.write(encrypted)
            tmp.close()
            if unlock(path.read_bytes()) != settings:
                raise ValueError('Configuration Windows illisible')
            os.replace(path, root / CONFIG)
        finally:
            path.unlink(missing_ok=True)


def task_definition(service, sid, executable, script, now, logon=True):
    # Constantes de l’API du Planificateur de tâches Windows.
    daily, at_logon, execute, interactive, ignore_new = 2, 9, 0, 3, 2
    task = service.NewTask(0)
    task.RegistrationInfo.Description = 'My XTB Ultra | Copie locale chiffrée et vérifiée'
    task.Principal.UserId = sid
    task.Principal.LogonType = interactive
    task.Principal.RunLevel = 0
    settings = task.Settings
    settings.StartWhenAvailable = True
    settings.MultipleInstances = ignore_new
    settings.DisallowStartIfOnBatteries = False
    settings.StopIfGoingOnBatteries = False
    settings.ExecutionTimeLimit = 'PT30M'
    settings.RestartInterval = 'PT15M'
    settings.RestartCount = 3
    trigger = task.Triggers.Create(daily)
    trigger.DaysInterval = 1
    trigger.StartBoundary = now.replace(hour=HOUR, minute=0, second=0, microsecond=0).isoformat()
    if logon:
        resume = task.Triggers.Create(at_logon)
        resume.UserId = sid
        resume.Delay = 'PT1M'
    action = task.Actions.Create(execute)
    action.Path = str(executable)
    action.Arguments = f'-E -s -B "{script}" daily'
    action.WorkingDirectory = str(script.parent)
    return task


def com_code(error):
    # IDispatch peut renvoyer le code de l’opération dans EXCEPINFO.
    return (error.excepinfo[-1] if error.excepinfo and error.excepinfo[-1]
            else error.hresult) & 0xFFFFFFFF


def schedule(remove=False):
    import pywintypes
    import win32api
    import win32security
    from win32com.client import Dispatch

    token = win32security.OpenProcessToken(win32api.GetCurrentProcess(), 8)  # TOKEN_QUERY
    sid = win32security.ConvertSidToStringSid(
        win32security.GetTokenInformation(token, win32security.TokenUser)[0])
    name = TASK + sid
    service = Dispatch('Schedule.Service')
    service.Connect()
    folder = service.GetFolder('\\')
    try:
        existing = folder.GetTask(name)
    except pywintypes.com_error as error:
        if com_code(error) != 0x80070002:  # ERROR_FILE_NOT_FOUND
            raise
        existing = None
    if existing and not existing.Definition.RegistrationInfo.Description.startswith('My XTB Ultra |'):
        raise FileExistsError('Nom déjà utilisé')
    if remove:
        if existing:
            folder.DeleteTask(name, 0)
        return
    exe = Path(sys.executable).with_name('pythonw.exe')
    if not exe.is_file():
        raise FileNotFoundError('pythonw.exe')
    for logon in (True, False):
        task = task_definition(service, sid, exe, Path(__file__).resolve(), datetime.now(), logon)
        try:
            # Exclusivement sous la session interactive de ce compte, sans élévation.
            folder.RegisterTaskDefinition(name, task, 6 if existing else 2, sid, None, 3)
            return logon
        except pywintypes.com_error as error:
            if not logon or com_code(error) != 0x80070005:
                raise
            # Certaines stratégies refusent uniquement le déclencheur à la connexion.


def report(root, message):
    if sys.stdout:
        print(message)
    with (root / 'journal.txt').open('a', encoding='utf-8') as log:
        log.write(f'{datetime.now():%Y-%m-%d %H:%M:%S}  {message}\n')


def recover(root, extract):
    path = Path(input('Glisse une copie .xtb dans la fenêtre et valide : ').strip().strip('"'))
    payload = checked_copy(path, secret('Phrase de sauvegarde : '))
    print('Copie déchiffrée et restauration de contrôle réussie en mémoire.')
    if extract and input('Pour créer un JSON en clair, tape EXTRAIRE : ') == 'EXTRAIRE':
        target = root / datetime.now().strftime('restauration-%Y%m%d-%H%M%S-%f.json')
        publish(target, payload, verify_backup)
        print('Fichier privé à protéger :', target)


def run(root, command):
    folder = root / 'copies'
    folder.mkdir(exist_ok=True)
    config = root / CONFIG
    stage = 'configuration'
    try:
        if command in ('verify', 'extract'):
            stage = 'lecture de la copie ou phrase de sauvegarde'
            recover(root, command == 'extract')
            return 0
        if command == 'disable':
            if input('Tape ARRET pour retirer la tâche et les identifiants locaux : ') == 'ARRET':
                stage = 'retrait de la tâche Windows'
                schedule(remove=True)
                config.unlink(missing_ok=True)
                report(root, 'Planification retirée. Les copies existantes sont conservées.')
            return 0
        if command not in ('setup', 'daily', 'now'):
            raise ValueError('Commande inconnue')
        if command == 'setup':
            if config.exists() and input('Tape MODIFIER pour remplacer la configuration : ') != 'MODIFIER':
                return 0
            settings = ask_settings()
        else:
            settings = unlock(config.read_bytes())
        now = datetime.now()
        if command == 'daily' and already_saved(folder, settings['phrase'], now):
            return 0
        stage = 'connexion, lecture ou contrôle de la copie. Vérifie le réseau, le certificat, les droits et le disque'
        path = take_copy(settings, folder, now)
        report(root, 'Copie vérifiée : ' + path.name)
        if command == 'setup':
            stage = 'protection de la configuration Windows'
            remember(root, settings)
            stage = 'planification Windows. La copie manuelle reste disponible'
            logon = schedule()
            report(root, 'Tâche activée à 21 h' + (' avec rattrapage à la connexion.' if logon else
                                                 ' avec rattrapage par le Planificateur Windows.'))
        return 0
    except Exception as exc:
        # Les messages SQL, URI et arguments d’exception peuvent contenir des secrets.
        report(root, f'Échec ({type(exc).__name__}) pendant cette étape : {stage}.')
        return 1


if __name__ == '__main__':
    if sys.platform != 'win32' or len(sys.argv) != 2:
        raise SystemExit('Utilise les lanceurs Windows fournis.')
    home = Path(os.environ['LOCALAPPDATA']) / 'MyXtbUltra' / 'Sauvegarde'
    home.mkdir(parents=True, exist_ok=True)
    raise SystemExit(run(home, sys.argv[1]))
