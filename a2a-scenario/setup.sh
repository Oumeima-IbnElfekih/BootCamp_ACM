#!/usr/bin/env bash
# macOS / Linux : crée .venv pour les agents A2A, vérifie les 2 serveurs MCP/MySQL, lance les tests.
set -e
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
$PY -c 'import sys; assert sys.version_info >= (3,10), "Python 3.10+ requis"'
for f in voyage_server.py voyage_server_2026.py; do
  [ -f ../$f ] || { echo "ERREUR : ../$f introuvable"; exit 1; }
done
for v in .venv1 .venv2; do
  [ -x ../$v/bin/python ] || { echo "ERREUR : lancez d'abord setup.sh dans mcp-scenario"; exit 1; }
done
$PY -m venv .venv
.venv/bin/pip install -q -r requirements.txt
echo "== Tests automatiques =="; .venv/bin/python test_a2a.py | tail -4
echo; echo "OK. Lancez la démo :  .venv/bin/python run_demo.py"
