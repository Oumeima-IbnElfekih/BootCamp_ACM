@echo off
REM Windows : crée deux environnements Python isolés (SDK 1.x et SDK 2.x) et lance les tests.
cd /d "%~dp0"
python -m venv .venv1 || goto :err
.venv1\Scripts\pip install -q -r requirements-sdk1.txt || goto :err
python -m venv .venv2 || goto :err
.venv2\Scripts\pip install -q -r requirements-sdk2.txt || goto :err
echo == Tests serveur 1 (SDK 1.x) ==
.venv1\Scripts\python test_client_v1.py
echo == Tests serveur 2026 (SDK 2.x) ==
.venv2\Scripts\python test_client_2026.py
echo.
echo OK. Etape suivante : python make_config.py --install  puis redemarrez Claude Desktop.
exit /b 0
:err
echo Echec de l'installation (Python 3.10+ requis).
exit /b 1
