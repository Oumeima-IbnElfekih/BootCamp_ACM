"""Pont MCP des agents A2A vers les deux serveurs MySQL du projet.

A2A entre les agents, MCP entre un agent et ses outils. Le client A2A n'importe aucun SDK MCP :
il lance le Python de .venv1 (SDK 1.x) ou de .venv2 (SDK 2.x) avec mcp_client_child.py, puis lit son JSON.
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ICI = Path(__file__).resolve().parent
RACINE = ICI.parent
DATA = os.environ.get("VOYAGE_DATA_DIR", str(Path(tempfile.gettempdir()) / "a2a-voyage-data"))

SERVEURS = {
    "classic": RACINE / "voyage_server.py",
    "2026": RACINE / "voyage_server_2026.py",
}
PYTHONS = {
    "classic": RACINE / (".venv1/Scripts/python.exe" if os.name == "nt" else ".venv1/bin/python"),
    "2026": RACINE / (".venv2/Scripts/python.exe" if os.name == "nt" else ".venv2/bin/python"),
}
DEFAUTS = {"vols": "2026", "hotels": "classic", "assistant": "classic"}
ROLES = ("vols", "hotels", "assistant")
VARS = ("MYSQL_HOST", "MYSQL_PORT", "MYSQL_USER", "MYSQL_PASSWORD", "MYSQL_DATABASE", "A2A_VERBOSE")


def profil(role: str) -> str:
    global_profile = os.environ.get("A2A_MCP_PROFILE", "mix")
    if global_profile not in ("mix", "classic"):
        raise ValueError("A2A_MCP_PROFILE doit valoir « mix » (défaut) ou « classic »")
    choix = os.environ.get(f"A2A_MCP_{role.upper()}")
    if choix:
        if choix not in SERVEURS:
            raise ValueError(f"A2A_MCP_{role.upper()} doit valoir « classic » ou « 2026 »")
        return choix
    return "classic" if global_profile == "classic" else DEFAUTS[role]


def _executable(profile: str) -> str:
    python = PYTHONS[profile]
    if not python.exists():
        raise FileNotFoundError(f"Python introuvable : {python} (lancez setup.bat dans mcp-scenario)")
    return str(python)


def _arguments(profile: str, outil: str, arguments: dict) -> dict:
    args = dict(arguments)
    if profile == "2026" and outil == "rechercher_vols":
        return {"arrivee": args.get("arrivee", "tunis")}
    return args


def _normaliser(profile: str, outil: str, contenu, arguments: dict):
    if isinstance(contenu, dict) and set(contenu) == {"result"}:
        contenu = contenu["result"]
    if profile == "2026" and outil == "rechercher_vols" and isinstance(contenu, list):
        return {"depart": arguments.get("depart", "paris"), "arrivee": arguments.get("arrivee", "tunis"),
                "vols": contenu, "conseil": "Serveur MCP 2026 : vols triés du moins cher au plus cher."}
    return contenu


async def appeler_outil_mcp(nom: str, arguments: dict, journal=None, role: str = "assistant"):
    """Appelle un outil MCP dans le profil du rôle ; renvoie (contenu, est_erreur)."""
    if role not in ROLES:
        raise ValueError(f"Rôle inconnu : {role} (attendu : {', '.join(ROLES)})")
    choix = profil(role)
    serveur = SERVEURS[choix]
    if not serveur.exists():
        raise FileNotFoundError(f"Serveur MCP introuvable : {serveur}")
    args = _arguments(choix, nom, arguments)
    if journal:
        journal(f"[MCP] tools/call {nom} {args} (profil {choix})")
    env = dict(os.environ, VOYAGE_DATA_DIR=DATA)
    env.update({k: env[k] for k in VARS if k in env})
    commande = [_executable(choix), str(ICI / "mcp_client_child.py"), choix, str(serveur),
                json.dumps({"outil": nom, "arguments": args}, ensure_ascii=False)]
    resultat = await asyncio.to_thread(subprocess.run, commande, capture_output=True, text=True,
                                       encoding="utf-8", errors="replace", cwd=str(RACINE), env=env, timeout=180)
    if resultat.returncode != 0:
        raise RuntimeError(f"Client MCP {choix} en échec : {resultat.stderr.strip()[-400:]}")
    try:
        payload = json.loads(resultat.stdout)
    except ValueError as exc:
        raise RuntimeError(f"Réponse MCP illisible ({choix}) : {resultat.stdout[-400:]}") from exc
    return _normaliser(choix, nom, payload["contenu"], arguments), bool(payload["erreur"])
