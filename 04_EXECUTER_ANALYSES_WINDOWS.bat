@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo [ERREUR] Lancez 01_INSTALLER_ET_TELECHARGER_WINDOWS.bat d'abord.
 pause
 exit /b 1
)
call ".venv\Scripts\activate.bat"
echo Execution des notebooks 01 (analyse) puis 02 (ML)...
python scripts\executer_notebooks.py %*
if errorlevel 1 (
 echo [ERREUR] Un notebook a echoue. Ouvrez-le dans VS Code pour lire le message.
 pause
 exit /b 1
)
echo Resultats prets. Lancez 02_DEMARRER_DJANGO_WINDOWS.bat
pause
