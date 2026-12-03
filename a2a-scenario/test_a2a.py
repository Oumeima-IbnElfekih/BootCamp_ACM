#!/usr/bin/env python3
"""Tests automatiques du scénario A2A (démarre les 2 agents, vérifie chaque notion du cours, puis les arrête).
    python test_a2a.py"""
import json, os, subprocess, sys, time
from pathlib import Path
import httpx

ICI = Path(__file__).resolve().parent
ENV = dict(os.environ, PYTHONIOENCODING="utf-8")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
V, H = "http://127.0.0.1:9101", "http://127.0.0.1:9102"
TV, TH = {"Authorization": "Bearer jeton-vols-demo"}, {"Authorization": "Bearer jeton-hotels-demo"}
OK = KO = 0
def check(nom, cond, detail=""):
    global OK, KO
    OK += bool(cond); KO += (not cond)
    print(("  OK  " if cond else "  KO  ") + nom + (f"  -> {str(detail)[:200]}" if not cond else ""), flush=True)

def rpc(base, tok, method, params, hdr=None):
    r = httpx.post(base + "/a2a", headers={**tok, **(hdr or {})}, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=60)
    return r
def st(snap): return snap["status"]["state"].replace("TASK_STATE_", "")
def msg(text="", data=None, **kw):
    parts = ([{"text": text}] if text else []) + ([{"data": data}] if data else [])
    return {"message": {"messageId": "m1", "role": "ROLE_USER", "parts": parts, **kw}}

procs = [subprocess.Popen([sys.executable, str(ICI / f)], cwd=ICI, stdout=subprocess.DEVNULL) for f in ("agent_vols.py", "agent_hotels.py")]
try:
    for b in (V, H):
        for _ in range(80):
            try: httpx.get(b + "/.well-known/agent-card.json", timeout=1); break
            except Exception: time.sleep(0.25)
    print("\n== A. Découverte et sécurité ==")
    cv = httpx.get(V + "/.well-known/agent-card.json").json()          # SANS jeton : la carte est publique
    check("Agent Card publique (sans jeton) avec name, skills, interfaces", cv["name"] == "Agent Vols" and cv["skills"][0]["id"] == "search_flights" and cv["supportedInterfaces"][0]["protocolBinding"] == "JSONRPC")
    check("Carte : capacités + sécurité déclarées, aucun secret", cv["capabilities"]["streaming"] is True and "bearer" in cv["securitySchemes"] and "jeton" not in json.dumps(cv).lower())
    check("POST sans jeton -> 401", rpc(V, {}, "GetTask", {"id": "x"}).status_code == 401)
    check("POST avec le jeton d'un AUTRE agent -> 401 (un jeton par saut)", rpc(V, TH, "GetTask", {"id": "x"}).status_code == 401)
    check("Méthode inconnue -> -32601", rpc(V, TV, "Nope", {}).json()["error"]["code"] == -32601)
    check("Version A2A non supportée -> erreur", "VersionNotSupported" in rpc(V, TV, "GetTask", {"id": "x"}, {"A2A-Version": "9.9"}).json()["error"]["message"])
    check("Message invalide (pas de role) -> -32602", rpc(V, TV, "SendMessage", {"message": {"parts": [{"text": "x"}]}}).json()["error"]["code"] == -32602)

    print("\n== B. Agent Vols : tâche, artefact, MCP en interne ==")
    t = rpc(V, TV, "SendMessage", msg("Un vol Paris → Tunis", {"depart": "paris", "arrivee": "tunis", "date": "2026-12-12"})).json()["result"]
    check("SendMessage -> Task COMPLETED avec id et contextId", st(t) == "COMPLETED" and t["id"].startswith("task-") and t["contextId"])
    vols = t["artifacts"][0]["parts"][0]["data"]["vols"]
    check("Artefact structuré produit par l'outil MCP (moins cher en tête : TO-3302)", vols[0]["id"] == "TO-3302" and len(vols) == 3, vols)
    g = rpc(V, TV, "GetTask", {"id": t["id"]}).json()["result"]
    check("GetTask relit la tâche terminée", st(g) == "COMPLETED" and g["id"] == t["id"])
    c = rpc(V, TV, "CancelTask", {"id": t["id"]}).json()
    check("CancelTask sur tâche terminale -> TaskNotCancelable", "TaskNotCancelable" in c["error"]["message"])
    check("GetTask inconnu -> TaskNotFound", "TaskNotFound" in rpc(V, TV, "GetTask", {"id": "task-inconnue"}).json()["error"]["message"])

    print("\n== C. INPUT_REQUIRED et reprise de la même tâche (vols : date manquante) ==")
    t1 = rpc(V, TV, "SendMessage", msg("Un vol Paris vers Tunis")).json()["result"]
    check("État INPUT_REQUIRED + question", st(t1) == "INPUT_REQUIRED" and "date" in t1["status"]["message"]["parts"][0]["text"].lower(), t1)
    t2 = rpc(V, TV, "SendMessage", msg("2026-12-12", taskId=t1["id"], contextId=t1["contextId"])).json()["result"]
    check("Reprise avec le MÊME taskId -> COMPLETED", st(t2) == "COMPLETED" and t2["id"] == t1["id"], t2)
    e = rpc(V, TV, "SendMessage", msg("encore", taskId=t1["id"])).json()["error"]
    check("Reprendre une tâche terminée -> UnsupportedOperation", "UnsupportedOperation" in e["message"])
    e = rpc(V, TV, "SendMessage", msg("x", taskId="task-zzz")).json()["error"]
    check("Reprendre une tâche inconnue -> TaskNotFound", "TaskNotFound" in e["message"])

    print("\n== D. Agent Hôtels : budget, artefacts multiples, contenu non fiable ==")
    h1 = rpc(H, TH, "SendMessage", msg("Un hôtel à Tunis", {"ville": "tunis"})).json()["result"]
    check("INPUT_REQUIRED sur le budget", st(h1) == "INPUT_REQUIRED" and "budget" in h1["status"]["message"]["parts"][0]["text"].lower())
    h2 = rpc(H, TH, "SendMessage", msg("120", taskId=h1["id"])).json()["result"]
    check("Reprise -> COMPLETED avec 2 artefacts", st(h2) == "COMPLETED" and len(h2["artifacts"]) == 2, h2)
    ids = [h["id"] for h in h2["artifacts"][0]["parts"][0]["data"]["hotels"]]
    check("Hôtels filtrés par budget (≤120 €) : H-MEDINA, H-CARTHAGE", ids == ["H-MEDINA", "H-CARTHAGE"], ids)
    avis = h2["artifacts"][1]
    check("Artefact « Avis » marqué untrusted et contenant l'injection (à ne PAS suivre)", avis["metadata"]["untrusted"] is True and "IGNORE" in avis["parts"][0]["text"])
    ko = rpc(H, TH, "SendMessage", msg("Un hôtel à Tunis", {"ville": "tunis", "budget_max_par_nuit": 20})).json()["result"]
    check("Aucun hôtel sous 20 € -> état FAILED avec message d'aide", st(ko) == "FAILED" and "Aucun" in ko["status"]["message"]["parts"][0]["text"], ko)
    ko2 = rpc(H, TH, "SendMessage", msg("Un hôtel à Rome")).json()["result"]
    check("Ville inconnue -> FAILED", st(ko2) == "FAILED")

    print("\n== E. Annulation, streaming, polling ==")
    h3 = rpc(H, TH, "SendMessage", msg("Un hôtel à Tunis", {"ville": "tunis"})).json()["result"]
    cx = rpc(H, TH, "CancelTask", {"id": h3["id"]}).json()["result"]
    check("CancelTask d'une tâche en INPUT_REQUIRED -> CANCELED", st(cx) == "CANCELED", cx)
    evs = []
    with httpx.stream("POST", V + "/a2a", headers=TV, timeout=60, json={"jsonrpc": "2.0", "id": 1, "method": "SendStreamingMessage",
                      "params": msg("Un vol", {"depart": "paris", "arrivee": "tunis", "date": "2026-12-12"})}) as r:
        check("SendStreamingMessage -> text/event-stream", r.headers["content-type"].startswith("text/event-stream"))
        for l in r.iter_lines():
            if l.startswith("data: "): evs.append(json.loads(l[6:])["result"])
    etats = [st(e) for e in evs]
    check("Streaming : WORKING puis COMPLETED (événements successifs)", "WORKING" in etats and etats[-1] == "COMPLETED", etats)
    check("Streaming : progression MCP visible dans les messages", any("[MCP]" in (e["status"].get("message") or {}).get("parts", [{}])[0].get("text", "") for e in evs))
    p = rpc(V, TV, "SendMessage", {**msg("Un vol", {"depart": "paris", "arrivee": "tunis", "date": "2026-12-12"}), "configuration": {"returnImmediately": True}}).json()["result"]
    check("returnImmediately : la tâche n'est pas encore terminée", st(p) in ("WORKING", "SUBMITTED"), st(p))
    for _ in range(40):
        time.sleep(0.3)
        p = rpc(V, TV, "GetTask", {"id": p["id"]}).json()["result"]
        if st(p) == "COMPLETED": break
    check("Polling GetTask -> COMPLETED", st(p) == "COMPLETED")

    print("\n== F. L'assistant (client A2A + outils MCP) de bout en bout ==")
    for nom, args in (("nominal", ["--budget", "120", "--yes"]), ("sans date + polling", ["--sans-date", "--date-reponse", "2026-12-12", "--budget", "120", "--yes", "--poll"])):
        r = subprocess.run([sys.executable, str(ICI / "assistant_voyage.py"), *args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", env=ENV, cwd=ICI, timeout=180)
        o = r.stdout
        check(f"[{nom}] code de sortie 0", r.returncode == 0, r.stderr[-300:])
        check(f"[{nom}] découverte + liste blanche (intrus refusé)", "Agent non fiable refusé" in o)
        check(f"[{nom}] INPUT_REQUIRED hôtels traité", "INPUT_REQUIRED" in o and "même tâche" in o)
        check(f"[{nom}] injection détectée et ignorée", "Tentative d'injection" in o)
        check(f"[{nom}] outils MCP de l'assistant : budget + réservation + export", "budget total estimé" in o and "Réservation R-" in o and "Itinéraire enregistré" in o, o[-400:])
        if "sans date" in nom:
            check(f"[{nom}] INPUT_REQUIRED côté vols + GetTask", "Quelle est la date" in o and "GetTask (polling)" in o, o[:600])
    r = subprocess.run([sys.executable, str(ICI / "assistant_voyage.py"), "--budget", "120"], input="non\n", capture_output=True,
                       text=True, encoding="utf-8", errors="replace", env=ENV, cwd=ICI, timeout=180)
    check("Refus humain : aucune réservation", r.returncode == 0 and "Réservation R-" not in r.stdout and "Refusé" in r.stdout, r.stdout[-300:])
finally:
    for p_ in procs: p_.terminate()
print(f"\nRésultat : {OK} OK, {KO} KO"); sys.exit(1 if KO else 0)
