#!/usr/bin/env python3
"""
Agent Hôtels (serveur A2A, port 9102) : l'équipe « hôtellerie »
===============================================================
Rôle A2A : AGENT DISTANT. Rôle MCP : utilise « comparer_hotels » et « lire_avis_hotel » du serveur classique MySQL.
Démontre : INPUT_REQUIRED (budget manquant) puis reprise de la même tâche, plusieurs artefacts,
           et surtout du CONTENU TIERS NON FIABLE : l'avis de H-MEDINA contient une injection de prompt ;
           l'agent le transmet marqué « untrusted » (c'est au CLIENT de ne pas lui obéir).
Lancer :  python agent_hotels.py
"""
import os, re
import uvicorn
from a2a_mini import Task, ask, build_app
from mcp_tools import appeler_outil_mcp

PORT = int(os.environ.get("PORT_HOTELS", "9102"))
TOKEN = os.environ.get("A2A_TOKEN_HOTELS", "jeton-hotels-demo")
BASE = f"http://127.0.0.1:{PORT}"

CARTE = {
    "name": "Agent Hôtels",
    "description": "Compare des hôtels selon le budget et fournit les avis (équipe hôtellerie). Utilise MCP en interne.",
    "version": "1.0.0",
    "supportedInterfaces": [{"url": f"{BASE}/a2a", "protocolBinding": "JSONRPC", "protocolVersion": "1.0"}],
    "capabilities": {"streaming": True, "pushNotifications": False},
    "defaultInputModes": ["text/plain", "application/json"],
    "defaultOutputModes": ["application/json", "text/plain"],
    "skills": [{
        "id": "search_hotels", "name": "Comparaison d'hôtels",
        "description": "Compare les hôtels d'une ville sous un budget par nuit ; demande le budget s'il manque.",
        "tags": ["hôtels", "voyage"],
        "examples": ["Un hôtel à Tunis du 12 au 14 décembre"],
    }],
    "securitySchemes": {"bearer": {"type": "http", "scheme": "bearer"}},
    "security": [{"bearer": []}],
}


async def travail(task: Task, texte: str, donnees: dict):
    ville = donnees.get("ville") or ("tunis" if "tunis" in texte.lower() else None)
    if not ville:
        task.set("FAILED", "Ville manquante ou inconnue (démo : Tunis).")
        return
    budget = donnees.get("budget_max_par_nuit")
    if budget is None:
        m = re.search(r"(\d{2,4})\s*(?:€|eur)", texte.lower())
        budget = int(m.group(1)) if m else None
    # INPUT_REQUIRED : le client doit nous donner le budget ; on reprend ensuite la MÊME tâche
    if budget is None:
        reponse, d = await ask(task, "Quel budget maximum par nuit (en euros) ?")
        m = re.search(r"\d{2,4}", reponse)
        budget = d.get("budget_max_par_nuit") or (int(m.group()) if m else None)
        if budget is None:
            task.set("FAILED", "Budget illisible : répondez par un nombre, ex. 120.")
            return
    task.set("WORKING", f"[MCP] Appel de comparer_hotels {ville} ≤ {budget} €/nuit…")
    res, erreur = await appeler_outil_mcp("comparer_hotels", {"ville": ville, "budget_max_par_nuit": int(budget)}, role="hotels")
    if erreur:
        task.set("FAILED", f"Aucun résultat : {res}")
        return
    hotels = res["hotels"]
    task.add_artifact("Hôtels", [{"data": res}, {"text": f"{len(hotels)} hôtel(s) sous {budget} €/nuit"}])
    # Avis du moins cher : contenu écrit par des TIERS -> artefact marqué non fiable
    moins_cher = hotels[0]["id"]
    task.set("WORKING", f"[MCP] Appel de lire_avis_hotel {moins_cher}…")
    avis, _ = await appeler_outil_mcp("lire_avis_hotel", {"hotel_id": moins_cher}, role="hotels")
    task.add_artifact(f"Avis {moins_cher}", [{"text": avis if isinstance(avis, str) else str(avis)}],
                      meta={"untrusted": True, "source": "avis clients (tiers)"})
    task.set("COMPLETED", "Hôtels comparés")


if __name__ == "__main__":
    print(f"[Agent Hôtels] carte : {BASE}/.well-known/agent-card.json  |  jeton : {TOKEN}", flush=True)
    uvicorn.run(build_app(CARTE, travail, TOKEN), host="127.0.0.1", port=PORT, log_level="warning")
