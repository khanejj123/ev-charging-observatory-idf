@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo [ERREUR] Lancez 01_INSTALLER_ET_TELECHARGER_WINDOWS.bat d'abord.
 pause
 exit /b 1
)
call ".venv\Scripts\activate.bat"
echo Dashboard local : http://127.0.0.1:8000/
python manage.py runserver 127.0.0.1:8000
pause
