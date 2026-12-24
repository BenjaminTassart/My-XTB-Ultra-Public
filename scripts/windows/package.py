"""Assembler uniquement les sources publiques nécessaires à l'assistant Windows."""
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[1] / 'backend'
LAUNCHERS = {'Installer': 'setup', 'Sauvegarder': 'now', 'Verifier': 'verify',
             'Extraire': 'extract', 'Desactiver': 'disable'}
BATCH = r'''@echo off
setlocal
set "HOME_XTB=%LOCALAPPDATA%\MyXtbUltra\Sauvegarde"
set "PY_XTB=%HOME_XTB%\python\Scripts\python.exe"
set "APP_XTB=%HOME_XTB%\outil\windows_backup.py"
if "__MODE__"=="setup" goto install
if exist "%PY_XTB%" if exist "%APP_XTB%" goto run
if "__MODE__"=="verify" goto install
if "__MODE__"=="extract" goto install
echo Lance d'abord Installer.cmd depuis le dossier extrait.
goto failed
:install
if not exist "%~dp0outil\install.py" (
    echo Extrais tout le ZIP avant de lancer cet outil.
    goto failed
)
echo Preparation de la sauvegarde locale de My XTB Ultra...
where py.exe >nul 2>nul
if errorlevel 1 goto python
py -3 -I "%~dp0outil\install.py"
if errorlevel 1 goto failed
goto run
:python
python -I "%~dp0outil\install.py"
if errorlevel 1 goto failed
:run
"%PY_XTB%" -E -s -B "%APP_XTB%" __MODE__
if errorlevel 1 goto failed
echo Dossier prive : "%HOME_XTB%"
pause
exit /b 0
:failed
echo Operation non terminee. Consulte LIRE-MOI.txt.
pause
exit /b 1
'''


def build(path):
    with ZipFile(path, 'x', compression=ZIP_DEFLATED) as archive:
        for name in ('windows_backup.py', 'backup_database.py', 'restore_database.py',
                     'app/__init__.py', 'app/db.py', 'app/config.py'):
            archive.write(BACKEND / name, 'outil/' + name)
        for name in ('install.py', 'requirements.txt'):
            archive.write(HERE / name, 'outil/' + name)
        archive.write(HERE / 'LIRE-MOI.txt', 'LIRE-MOI.txt')
        for label, mode in LAUNCHERS.items():
            body = BATCH.replace('__MODE__', mode).replace('\n', '\r\n')
            archive.writestr(label + '.cmd', body.encode('ascii'))


if __name__ == '__main__':
    build(sys.argv[1])
