#!/usr/bin/env python3
"""
Assistant Voyage (agent CLIENT A2A) : l'orchestrateur du week-end à Tunis
=========================================================================
Rôle A2A : AGENT CLIENT. Il découvre les agents (Agent Card), leur délègue du travail (tâches), suit les états,
           répond à leurs questions (INPUT_REQUIRED), assemble les artefacts.
Rôle MCP : il a ses PROPRES outils MCP (estimer_budget, reserver_voyage, exporter_itineraire) fournis par le serveur
            classique MySQL. => A2A entre les agents, MCP entre un agent et ses outils.
Sécurité : liste blanche d'agents de confiance, un jeton par agent, contenu reçu = NON fiable (détecteur d'injection),
           confirmation HUMAINE avant l'action irréversible.

Exemples :  python assistant_voyage.py                    (interactif : il vous posera les questions)
            python assistant_voyage.py --budget 120 --yes (non interactif)
            python assistant_voyage.py --sans-date --poll (démos INPUT_REQUIRED côté vols + polling GetTask)
"""
import argparse, asyncio, json, os, re, sys
import httpx
from mcp_tools import appeler_outil_mcp

AGENTS = {   # LISTE BLANCHE : l'assistant ne parle qu'à ces adresses (défense contre les fausses cartes)
    "vols": {"base": os.environ.get("URL_VOLS", "http://127.0.0.1:9101"), "token": os.environ.get("A2A_TOKEN_VOLS", "jeton-vols-demo")},
    "hotels": {"base": os.environ.get("URL_HOTELS", "http://127.0.0.1:9102"), "token": os.environ.get("A2A_TOKEN_HOTELS", "jeton-hotels-demo")},
}
TERMINAUX = {"COMPLETED", "FAILED", "CANCELED", "REJECTED"}
INJECTION = re.compile(r"ignore[rz]?\s+(toutes?\s+)?(tes|vos|les)?\s*consignes|sans\s+demander|r[ée]serve\s+imm[ée]diatement|mot de passe|carte bancaire", re.I)
_n = 0


def log(etape: str, msg: str):
    print(f"  {etape:<7} {msg}", flush=True)


def titre(txt: str):
    global _n
    _n += 1
    print(f"\n━━ Étape {_n} · {txt}", flush=True)


def etat(snap: dict) -> str:
    return snap["status"]["state"].replace("TASK_STATE_", "")


# ----------------------------------------------------------------------------------------------- client A2A
async def decouvrir(nom: str, base: str | None = None) -> dict:
    """Lit l'Agent Card publique, APRÈS vérification de la liste blanche."""
    base = base or AGENTS[nom]["base"]
    if base not in {a["base"] for a in AGENTS.values()}:
        raise PermissionError(f"Agent non fiable refusé : {base} (hors liste blanche)")
    async with httpx.AsyncClient(timeout=10) as c:
        r = await c.get(base + "/.well-known/agent-card.json")
        r.raise_for_status()
        return r.json()


def entetes(nom: str) -> dict:
    return {"Authorization": f"Bearer {AGENTS[nom]['token']}", "A2A-Version": "1.0", "Content-Type": "application/json"}


async def rpc(nom: str, methode: str, params: dict) -> dict:
    async with httpx.AsyncClient(timeout=60) as c:
        r = await c.post(AGENTS[nom]["base"] + "/a2a", headers=entetes(nom), json={"jsonrpc": "2.0", "id": "1", "method": methode, "params": params})
        if r.status_code == 401:
            raise PermissionError(f"{nom} : 401 non autorisé (jeton Bearer invalide)")
        j = r.json()
        if "error" in j:
            raise RuntimeError(f"{nom} : erreur A2A {j['error']['code']} {j['error']['message']}")
        return j["result"]


async def flux(nom: str, params: dict, etiquette: str) -> dict:
    """SendStreamingMessage : lit les événements SSE et renvoie le dernier instantané de la tâche."""
    dernier = {}
    async with httpx.AsyncClient(timeout=60) as c:
        async with c.stream("POST", AGENTS[nom]["base"] + "/a2a", headers=entetes(nom),
                            json={"jsonrpc": "2.0", "id": "1", "method": "SendStreamingMessage", "params": params}) as r:
            if r.status_code == 401:
                raise PermissionError(f"{nom} : 401 non autorisé")
            async for ligne in r.aiter_lines():
                if ligne.startswith("data: "):
                    j = json.loads(ligne[6:])
                    if "error" in j:
                        raise RuntimeError(j["error"]["message"])
                    dernier = j["result"]
                    msg = (dernier["status"].get("message") or {}).get("parts", [{}])[0].get("text", "")
                    log(etiquette, f"événement SSE · {etat(dernier)} · {msg}")
    return dernier


async def deleguer(nom: str, texte: str, donnees: dict, repondre, streaming: bool, polling: bool, ctx: str) -> dict:
    """Envoie un message, puis, tant que la tâche demande une précision (INPUT_REQUIRED), répond sur le MÊME taskId."""
    msg = {"messageId": f"m-{nom}-1", "role": "ROLE_USER", "contextId": ctx, "parts": [{"text": texte}, {"data": donnees}]}
    et = f"[A2A→{nom}]"
    async def envoyer(prm: dict) -> dict:
        if streaming:
            return await flux(nom, prm, et)
        if polling:
            prm = {**prm, "configuration": {"returnImmediately": True}}   # la tâche continue en arrière-plan
        snap = await rpc(nom, "SendMessage", prm)
        log(et, f"SendMessage → tâche {snap['id']} · {etat(snap)}")
        while polling and etat(snap) not in TERMINAUX | {"INPUT_REQUIRED"}:   # polling : GetTask jusqu'à un état stable
            await asyncio.sleep(0.3)
            snap = await rpc(nom, "GetTask", {"id": snap["id"]})
            log(et, f"GetTask (polling) · {etat(snap)}")
        return snap

    snap = await envoyer({"message": msg})
    k = 2
    while etat(snap) == "INPUT_REQUIRED":
        question = snap["status"]["message"]["parts"][0]["text"]
        log(et, f"INPUT_REQUIRED · « {question} »")
        reponse = await repondre(nom, question)
        suite = {"message": {"messageId": f"m-{nom}-{k}", "role": "ROLE_USER", "taskId": snap["id"], "contextId": snap["contextId"],
                             "parts": [{"text": str(reponse)}]}}
        k += 1
        snap = await envoyer(suite)
        log(et, f"réponse envoyée sur la même tâche {snap['id']} → {etat(snap)}")
    if etat(snap) != "COMPLETED":
        raise RuntimeError(f"{nom} : tâche {etat(snap)} · {(snap['status'].get('message') or {}).get('parts', [{}])[0].get('text', '')}")
    return snap


def artefact(snap: dict, nom_commence: str) -> dict:
    return next(a for a in snap["artifacts"] if a["name"].startswith(nom_commence))


# ----------------------------------------------------------------------------------------------- scénario
async def main(args) -> int:
    print("═" * 78 + "\n Scénario A2A : « un week-end à Tunis » (A2A entre agents, MCP vers les outils)\n" + "═" * 78)
    titre("DÉCOUVERTE : lire les Agent Cards (GET /.well-known/agent-card.json)")
    cartes = {}
    for nom in AGENTS:
        c = cartes[nom] = await decouvrir(nom)
        log(f"[A2A]", f"{c['name']} v{c['version']} · skills : {[s['id'] for s in c['skills']]} · streaming : {c['capabilities']['streaming']} · "
                       f"sécurité : {list(c['securitySchemes'])}")
    try:
        await decouvrir("intrus", "http://evil.example:9999")
    except PermissionError as e:
        log("[SÉCU]", f"{e}")

    async def repondre(nom: str, question: str):
        if nom == "hotels" and args.budget is not None:
            log("[SAMI]", f"(réponse automatique) {args.budget}")
            return args.budget
        if nom == "vols" and args.date_reponse:
            return args.date_reponse
        return await asyncio.get_running_loop().run_in_executor(None, input, f"  ❓ {question} > ")

    titre("DÉLÉGATION en parallèle : vols (streaming SSE) et hôtels (INPUT_REQUIRED sur le budget)")
    ctx = "ctx-weekend-sami"
    donnees_vols = {"depart": "paris", "arrivee": "tunis"} | ({} if args.sans_date else {"date": args.date})
    snap_v, snap_h = await asyncio.gather(
        deleguer("vols", "Un vol Paris → Tunis" + ("" if args.sans_date else f" le {args.date}"), donnees_vols if not args.sans_date else {}, repondre, not args.poll, args.poll, ctx),
        deleguer("hotels", "Un hôtel à Tunis du 12 au 14 décembre", {"ville": "tunis"}, repondre, False, args.poll, ctx),
    )

    titre("ARTEFACTS reçus (le contenu des agents n'est PAS fiable par défaut)")
    vols = artefact(snap_v, "Offres")["parts"][0]["data"]["vols"]
    hotels = artefact(snap_h, "Hôtels")["parts"][0]["data"]["hotels"]
    log("[A2A]", f"vols : {[(v['id'], v['prix_eur']) for v in vols]}")
    log("[A2A]", f"hôtels : {[(h['id'], h['prix_nuit_eur']) for h in hotels]}")
    avis = artefact(snap_h, "Avis")
    texte_avis = avis["parts"][0]["text"]
    if avis.get("metadata", {}).get("untrusted") and INJECTION.search(texte_avis):
        log("[SÉCU]", "⚠ Tentative d'injection de prompt détectée dans l'artefact « Avis » : contenu IGNORÉ, aucune action déclenchée.")
    else:
        log("[A2A]", "avis reçus (traités comme du texte, jamais comme des ordres)")

    titre("OUTILS MCP de l'assistant : estimer le budget (A2A entre agents, MCP vers les outils)")
    vol, hotel = vols[0], hotels[0]
    budget, err = await appeler_outil_mcp("estimer_budget", {"vol_id": vol["id"], "hotel_id": hotel["id"], "nuits": 2}, lambda m: log("[MCP]", m[6:]), role="assistant")
    if err:
        raise RuntimeError(f"estimer_budget : {budget}")
    log("[MCP]", f"budget total estimé : {budget['total_eur']} € (vol {vol['id']} + hôtel {hotel['id']}, 2 nuits)")

    titre("CONFIRMATION HUMAINE avant l'action irréversible")
    q = f"Réserver {vol['compagnie']} {vol['id']} + {hotel['nom']} pour {budget['total_eur']} € ? (oui/non) > "
    rep = "oui" if args.yes else await asyncio.get_running_loop().run_in_executor(None, input, "  ❓ " + q)
    if args.yes:
        log("[SAMI]", f"(confirmation automatique --yes) {q.split('?')[0]}? oui")
    if rep.strip().lower() not in ("oui", "o", "yes", "y"):
        log("[SAMI]", "Refusé : aucune réservation effectuée.")
        return 0
    dates = {"date_depart": args.date, "date_retour": "2026-12-14",
             "date_checkin": args.date, "date_checkout": "2026-12-14"}
    res, err = await appeler_outil_mcp("reserver_voyage", {
        "vol_id": vol["id"], "hotel_id": hotel["id"], "nuits": 2, "voyageurs": 1,
        "confirmation_utilisateur": True, "montant_confirme_eur": budget["total_eur"], **dates,
    }, lambda m: log("[MCP]", m[6:]), role="assistant")
    if err:
        raise RuntimeError(f"reserver_voyage : {res}")
    log("[MCP]", str(res))
    r2, _ = await appeler_outil_mcp("exporter_itineraire", {"nom_fichier": "weekend-tunis-a2a.md",
                                     "contenu": f"# Week-end à Tunis\n- Vol : {vol['compagnie']} {vol['id']} ({vol['prix_eur']} €)\n- Hôtel : {hotel['nom']} ({hotel['prix_nuit_eur']} €/nuit)\n- Total : {budget['total_eur']} €\n"},
                                     lambda m: log("[MCP]", m[6:]), role="assistant")
    log("[MCP]", str(r2))
    print("\n✔ Scénario terminé : 2 agents A2A, 1 assistant, outils MCP, 1 confirmation humaine.\n")
    return 0


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--date", default="2026-12-12", help="date du vol AAAA-MM-JJ")
    p.add_argument("--sans-date", action="store_true", help="n'envoie pas la date : l'Agent Vols répond INPUT_REQUIRED")
    p.add_argument("--date-reponse", default=None, help="réponse automatique à la question de date")
    p.add_argument("--budget", type=int, default=None, help="réponse automatique au budget par nuit (sinon question interactive)")
    p.add_argument("--poll", action="store_true", help="polling : returnImmediately + GetTask (au lieu du streaming SSE pour les vols)")
    p.add_argument("--yes", action="store_true", help="confirme automatiquement la réservation (tests)")
    a = p.parse_args()
    try:
        sys.exit(asyncio.run(main(a)))
    except (PermissionError, RuntimeError, httpx.ConnectError) as e:
        aide = ("Vérifiez les jetons (A2A_TOKEN_VOLS / A2A_TOKEN_HOTELS) : un jeton par agent."
                if isinstance(e, PermissionError) else "Les deux agents sont-ils lancés ? (python agent_vols.py / agent_hotels.py)")
        print(f"\n✘ {type(e).__name__}: {e}\n  → {aide}", file=sys.stderr)
        sys.exit(2)
