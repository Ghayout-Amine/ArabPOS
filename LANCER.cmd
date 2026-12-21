@echo off
setlocal
rem Utiliser le dossier du projet, quel que soit le repertoire de lancement.
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
rem Creer un environnement Python isole au premier lancement.
if not exist ".venv\Scripts\python.exe" py -3.11 -m venv .venv
if not exist ".venv\Scripts\python.exe" goto fail
rem Installer les dependances si les imports echouent.
".venv\Scripts\python.exe" -c "import torch, transformers, numpy" >nul 2>&1
if errorlevel 1 ".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto fail
rem Demarrer le serveur local et conserver les traces dans la console.
".venv\Scripts\python.exe" -B -u src\app.py
if errorlevel 1 goto fail
echo Termine.
pause
exit /b 0
:fail
echo Echec. Gardez le message pour diagnostic.
pause
exit /b 1
