#!/usr/bin/env python3
"""Génère (ou installe) la configuration Claude Desktop pour les deux serveurs de l'atelier.

    python make_config.py             -> affiche le JSON à coller dans claude_desktop_config.json
    python make_config.py --install   -> fusionne dans le fichier de config de Claude Desktop (sauvegarde .bak)
                                         sans toucher à vos autres serveurs.
Prérequis : avoir lancé setup.sh (macOS/Linux) ou setup.bat (Windows) pour créer .venv1 et .venv2.
Pas besoin d'être administrateur. Redémarrez ensuite Claude Desktop (quitter complètement, puis rouvrir)."""
import json, os, platform, shutil, sys
from pathlib import Path

ICI = Path(__file__).resolve().parent
WIN = platform.system() == "Windows"
def py(venv): return str(ICI / venv / ("Scripts/python.exe" if WIN else "bin/python"))

SERVEURS = {
    "agence-voyage-tunis": {"command": py(".venv1"), "args": [str(ICI / "voyage_server.py")],
                            "env": {"VOYAGE_DATA_DIR": str(Path.home() / "mcp-voyage-data")}},
    "agence-voyage-tunis-2026": {"command": py(".venv2"), "args": [str(ICI / "voyage_server_2026.py")]},
}

def chemin_config():
    s = platform.system()
    if s == "Darwin": return Path.home() / "Library/Application Support/Claude/claude_desktop_config.json"
    if s == "Windows": return Path(os.environ.get("APPDATA", Path.home() / "AppData/Roaming")) / "Claude/claude_desktop_config.json"
    return Path.home() / ".config/Claude/claude_desktop_config.json"

if "--install" not in sys.argv:
    print(json.dumps({"mcpServers": SERVEURS}, indent=2, ensure_ascii=False))
    print("\n# Fichier de config de Claude Desktop :", chemin_config(), file=sys.stderr)
    sys.exit(0)

for v in (".venv1", ".venv2"):
    if not Path(py(v)).exists(): sys.exit(f"{py(v)} introuvable : lancez d'abord setup.sh / setup.bat")
cfg = chemin_config(); cfg.parent.mkdir(parents=True, exist_ok=True)
data = {}
if cfg.exists():
    shutil.copy(cfg, cfg.with_suffix(".json.bak"))
    try: data = json.loads(cfg.read_text(encoding="utf-8") or "{}")
    except json.JSONDecodeError: sys.exit(f"{cfg} n'est pas un JSON valide : corrigez-le d'abord (sauvegarde : .bak)")
data.setdefault("mcpServers", {}).update(SERVEURS)
cfg.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
print("Configuration écrite dans", cfg, "\nQuittez complètement Claude Desktop puis rouvrez-le.")
