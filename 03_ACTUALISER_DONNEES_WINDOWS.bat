@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo [ERREUR] Installez d'abord le projet.
 pause
 exit /b 1
)
call ".venv\Scripts\activate.bat"
python telecharger_donnees.py --force
if errorlevel 1 echo [INFO] Echec de la mise a jour des CSV. Voir README.
python scripts/telecharger_carte.py
if errorlevel 1 echo [INFO] Le GeoJSON est optionnel.
python scripts\executer_notebooks.py
if errorlevel 1 echo [INFO] Reexecuter 01_analyse_bornes_IDF.ipynb puis 02_ml_parc_ve.ipynb dans VS Code (Run All).
pause
