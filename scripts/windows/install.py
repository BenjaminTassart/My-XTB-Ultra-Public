"""Installation locale sans privilèges. Aucune connexion à la base dans cette étape."""
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import venv


def install():
    if (sys.platform != 'win32' or sys.implementation.name != 'cpython'
            or not (3, 12) <= sys.version_info[:2] <= (3, 14)
            or platform.machine().lower() not in ('amd64', 'x86_64')
            or sys.maxsize < 2**32):
        raise SystemExit('Python pour Windows x64, version 3.12, 3.13 ou 3.14, est requis.')
    src = Path(__file__).resolve().parent
    home = Path(os.environ['LOCALAPPDATA']) / 'MyXtbUltra' / 'Sauvegarde'
    home.mkdir(parents=True, exist_ok=True)
    env = home / 'python'
    venv.EnvBuilder(with_pip=True).create(env)
    python = env / 'Scripts' / 'python.exe'
    subprocess.run([python, '-I', '-m', 'pip', '--isolated', '--disable-pip-version-check',
                    '--no-input', 'install', '--only-binary=:all:', '--require-hashes',
                    '-r', src / 'requirements.txt'], check=True)
    subprocess.run([python, '-I', '-m', 'pip', 'check'], check=True)
    for name in ('windows_backup.py', 'backup_database.py', 'restore_database.py',
                 'app/__init__.py', 'app/db.py', 'app/config.py'):
        path = home / 'outil' / name
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src / name, path)
    print('Outil installe dans', home)


if __name__ == '__main__':
    install()
