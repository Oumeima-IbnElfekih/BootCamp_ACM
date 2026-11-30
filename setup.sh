#!/usr/bin/env bash
# macOS / Linux : crée deux environnements Python isolés (SDK 1.x et SDK 2.x) et lance les tests.
set -e
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
$PY -c 'import sys; assert sys.version_info >= (3,10), "Python 3.10+ requis"'
$PY -m venv .venv1 && .venv1/bin/pip install -q -r requirements-sdk1.txt
$PY -m venv .venv2 && .venv2/bin/pip install -q -r requirements-sdk2.txt
echo "== Tests serveur 1 (SDK 1.x) =="; .venv1/bin/python test_client_v1.py | tail -3
echo "== Tests serveur 2026 (SDK 2.x) =="; .venv2/bin/python test_client_2026.py | tail -3
echo; echo "OK. Étape suivante :  python3 make_config.py --install   puis redémarrez Claude Desktop."
