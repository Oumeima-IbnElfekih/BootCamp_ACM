#!/usr/bin/env python3
"""
Agent Vols (serveur A2A, port 9101) : l'équipe « compagnies aériennes »
=======================================================================
Rôle A2A : AGENT DISTANT. Il publie une Agent Card, reçoit des tâches et renvoie des artefacts.
Rôle MCP : il utilise « rechercher_vols » du serveur 2026 (profil mix) ou classique (A2A_MCP_PROFILE=classic).
Démontre : découverte (carte), Parts texte + données, streaming (progression), INPUT_REQUIRED (date manquante),
           artefact structuré, erreurs propres (FAILED), authentification Bearer.
Lancer :  python agent_vols.py
"""
import os, re
import uvicorn
from a2a_mini import Task, ask, build_app
from mcp_tools import appeler_outil_mcp

PORT = int(os.environ.get("PORT_VOLS", "9101"))
TOKEN = os.environ.get("A2A_TOKEN_VOLS", "jeton-vols-demo")      # un jeton PAR agent (démo ; secret en vrai)
BASE = f"http://127.0.0.1:{PORT}"

CARTE = {
    "name": "Agent Vols",
    "description": "Cherche et compare des vols (équipe compagnies aériennes). Utilise MCP en interne.",
    "version": "1.0.0",
    "supportedInterfaces": [{"url": f"{BASE}/a2a", "protocolBinding": "JSONRPC", "protocolVersion": "1.0"}],
    "capabilities": {"streaming": True, "pushNotifications": False},
    "defaultInputModes": ["text/plain", "application/json"],
    "defaultOutputModes": ["application/json"],
    "skills": [{
        "id": "search_flights", "name": "Recherche de vols",
        "description": "Trouve les vols entre deux villes à une date (AAAA-MM-JJ), du moins cher au plus cher.",
        "tags": ["vols", "voyage"],
        "examples": ["Un vol Paris → Tunis le 2026-12-12"],
    }],
    "securitySchemes": {"bearer": {"type": "http", "scheme": "bearer"}},
    "security": [{"bearer": []}],
}

DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


async def travail(task: Task, texte: str, donnees: dict):
    # 1. Comprendre la demande : partie « data » en priorité, sinon extraction depuis le texte
    depart, arrivee, date = donnees.get("depart"), donnees.get("arrivee"), donnees.get("date")
    villes = re.findall(r"\b(paris|tunis)\b", texte.lower())
    if not depart and len(villes) >= 2:
        depart, arrivee = villes[0], villes[1]
    if not date and (m := DATE.search(texte)):
        date = m.group()
    if not (depart and arrivee):
        task.set("FAILED", "Je ne trouve pas les villes de départ et d'arrivée (villes connues : Paris, Tunis).")
        return
    # 2. INPUT_REQUIRED : il manque la date -> on la demande, puis on REPREND la même tâche
    if not date:
        reponse, d = await ask(task, "Quelle est la date du vol (format AAAA-MM-JJ) ?")
        date = d.get("date") or (DATE.search(reponse).group() if DATE.search(reponse) else None)
        if not date:
            task.set("FAILED", "Date toujours manquante ou invalide.")
            return
    # 3. Travail réel : outil MCP (progression visible en streaming)
    task.set("WORKING", f"[MCP] Appel de l'outil rechercher_vols {depart}→{arrivee} le {date}…")
    resultat, erreur = await appeler_outil_mcp("rechercher_vols", {"depart": depart, "arrivee": arrivee, "date": date}, role="vols")
    if erreur:
        task.set("FAILED", f"Outil MCP en erreur : {resultat}")
        return
    task.add_artifact("Offres de vol", [{"data": resultat}, {"text": f"{len(resultat['vols'])} vols trouvés"}])
    task.set("COMPLETED", "Vols trouvés")


if __name__ == "__main__":
    print(f"[Agent Vols] carte : {BASE}/.well-known/agent-card.json  |  jeton : {TOKEN}", flush=True)
    uvicorn.run(build_app(CARTE, travail, TOKEN), host="127.0.0.1", port=PORT, log_level="warning")
