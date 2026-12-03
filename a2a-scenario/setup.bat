@echo off
REM Windows : cree .venv pour les agents A2A, verifie les 2 serveurs MCP/MySQL, lance les tests.
cd /d "%~dp0"
if not exist ..\voyage_server.py (echo ERREUR : ..\voyage_server.py introuvable & exit /b 1)
if not exist ..\voyage_server_2026.py (echo ERREUR : ..\voyage_server_2026.py introuvable & exit /b 1)
if not exist ..\.venv1\Scripts\python.exe (echo ERREUR : lancez d'abord setup.bat dans mcp-scenario & exit /b 1)
if not exist ..\.venv2\Scripts\python.exe (echo ERREUR : lancez d'abord setup.bat dans mcp-scenario & exit /b 1)
python -m venv .venv || goto :err
.venv\Scripts\pip install -q -r requirements.txt || goto :err
echo == Tests automatiques ==
.venv\Scripts\python test_a2a.py || exit /b 1
echo.
echo OK. Lancez la demo : .venv\Scripts\python run_demo.py
exit /b 0
:err
echo Echec (Python 3.10+ requis).
exit /b 1
