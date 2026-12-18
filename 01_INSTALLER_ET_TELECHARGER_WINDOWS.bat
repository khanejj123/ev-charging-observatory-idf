@echo off
setlocal
cd /d "%~dp0"
echo =====================================================
echo  PROJET IA S1 : installation VS Code + Jupyter + Django
 echo =====================================================
if not exist ".venv\Scripts\python.exe" (
  where py >nul 2>&1
  if not errorlevel 1 (py -3 -m venv .venv) else (python -m venv .venv)
)
if not exist ".venv\Scripts\python.exe" (
  echo [ERREUR] Installer Python 3.11 ou plus depuis python.org.
  pause
  exit /b 1
)
call ".venv\Scripts\activate.bat"
echo.
echo [1/5] Installation des bibliotheques du projet...
python -m pip install -r requirements.txt
if errorlevel 1 (
  echo [ERREUR] Installation des bibliotheques. Verifier Internet et Python.
  pause
  exit /b 1
)
echo.
echo [2/5] Preparation de la base locale Django...
python manage.py migrate --noinput
if errorlevel 1 goto :failure
echo.
echo [3/5] Telechargement des donnees officielles IRVE + SDES + communes INSEE...
python telecharger_donnees.py
if errorlevel 1 echo [INFO] CSV officiels non recuperes. Un test avec donnees_demo reste possible. Voir README.md.
echo.
echo [4/5] Actualisation des contours administratifs des departements...
python scripts/telecharger_carte.py
if errorlevel 1 echo [INFO] Contours non actualises. Le dernier fichier local est conserve.
echo.
echo [5/5] Execution des notebooks (analyse puis ML)...
python scripts\executer_notebooks.py
if errorlevel 1 echo [INFO] Execution automatique impossible : ouvrir les notebooks dans VS Code et faire Run All.
echo.
echo ================================================
echo  Installation terminee.
echo  Notebooks : 01_analyse_bornes_IDF.ipynb puis 02_ml_parc_ve.ipynb
 echo  Relancer les analyses : 04_EXECUTER_ANALYSES_WINDOWS.bat
echo  Demarrer le dashboard : 02_DEMARRER_DJANGO_WINDOWS.bat
 echo ================================================
pause
exit /b 0
:failure
echo [ERREUR] Installation Django.
pause
exit /b 1
