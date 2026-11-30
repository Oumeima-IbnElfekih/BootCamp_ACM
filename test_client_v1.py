#!/usr/bin/env python3
"""Client de test AUTOMATIQUE : joue chaque partie de la formation contre voyage_server.py (stdio).
Lancer :  python test_client_v1.py        -> affiche OK/KO par partie."""
import asyncio, json, sys, os, tempfile
from pathlib import Path
from mcp import ClientSession, StdioServerParameters, types
from mcp.client.stdio import stdio_client
from mcp.shared.context import RequestContext

OK = KO = 0
def check(nom, cond, detail=""):
    global OK, KO
    OK += cond; KO += (not cond)
    print(("  OK  " if cond else "  KO  ") + nom + (f"  -> {detail}" if detail and not cond else ""))

def reset_db():
    import mysql.connector
    cfg = {
        "host": os.environ.get("MYSQL_HOST", "127.0.0.1"),
        "port": int(os.environ.get("MYSQL_PORT", "3306")),
        "user": os.environ.get("MYSQL_USER", "root"),
        "password": os.environ.get("MYSQL_PASSWORD", ""),
        "database": os.environ.get("MYSQL_DATABASE", "agence_voyage_tunis"),
        "charset": "utf8mb4",
    }
    conn = mysql.connector.connect(**cfg)
    cur = conn.cursor()
    cur.execute("DELETE FROM reservations")
    cur.execute("UPDATE meteo SET texte='Ensoleillé, 19 °C' WHERE ville_code='tunis'")
    conn.commit(); cur.close(); conn.close()

async def run(avec_features: bool):
    reset_db()
    data = tempfile.mkdtemp(prefix="voyage-")
    env = {**os.environ, "VOYAGE_DATA_DIR": data}
    params = StdioServerParameters(command=sys.executable, args=[str(Path(__file__).with_name("voyage_server.py"))], env=env)
    events = {"logs": [], "progress": [], "list_changed": 0, "res_changed": 0}

    async def on_log(p): events["logs"].append(p.data)
    async def on_progress(progress, total, message): events["progress"].append((progress, message))
    async def on_elicit(ctx, params: types.ElicitRequestParams): return types.ElicitResult(action="accept", content={"confirmer": True, "montant_confirme_eur": 598, "remarque": "test"})
    async def on_sampling(ctx, params): return types.CreateMessageResult(role="assistant", content=types.TextContent(type="text", text="1. Médina 2. Bardo 3. Sidi Bou Saïd"), model="test", stopReason="endTurn")
    async def on_roots(ctx): return types.ListRootsResult(roots=[types.Root(uri="file:///tmp/projet", name="projet")])
    kw = dict(logging_callback=on_log)
    if avec_features:
        kw.update(elicitation_callback=on_elicit, sampling_callback=on_sampling, list_roots_callback=on_roots)

    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w, **kw) as s:
            init = await s.initialize()                                                   # [L4] cycle de vie
            print(f"\n=== Session {'AVEC' if avec_features else 'SANS (type Claude Desktop)'} elicitation/sampling/roots ===")
            check("L1-L2/L4 initialize : serveur identifié", init.serverInfo.name == "agence-voyage-tunis", init.serverInfo)
            check("L1-L2 instructions du serveur transmises", "reserver_voyage" in (init.instructions or ""))
            tools = {t.name: t for t in (await s.list_tools()).tools}
            check("L3/L6 tools/list (10 outils au départ)", len(tools) == 10, len(tools))
            check("L6 schéma d'entrée généré (rechercher_vols)", set(tools["rechercher_vols"].inputSchema["required"]) == {"depart", "arrivee", "date"})
            check("L6 schéma de SORTIE structuré", tools["rechercher_vols"].outputSchema is not None)
            a = tools["reserver_voyage"].annotations
            check("L6/L10 annotations : destructiveHint=True", a and a.destructiveHint is True)
            check("L6/L9 annotations : lecture seule", tools["comparer_hotels"].annotations.readOnlyHint is True)

            res = await s.call_tool("rechercher_vols", {"depart": "Paris", "arrivee": "Tunis", "date": "2026-12-12"},
                                    progress_callback=on_progress)
            check("voyageurs obligatoire dans reserver_voyage", "voyageurs" in tools["reserver_voyage"].inputSchema["required"], tools["reserver_voyage"].inputSchema["required"])
            check("L6 sortie structurée (3 vols, moins cher d'abord)", res.structuredContent["vols"][0]["id"] == "TO-3302", res.structuredContent)
            check("L4/L6 notifications de progression reçues", len(events["progress"]) >= 2, events["progress"])
            await asyncio.sleep(0.2)
            check("L4 notifications de log reçues", any("Recherche de vols" in str(x) for x in events["logs"]), events["logs"])
            bad = await s.call_tool("rechercher_vols", {"depart": "Paris", "arrivee": "Tunis", "date": "12/12/2026"})
            check("L9 erreur actionnable (isError + format attendu)", bad.isError and "AAAA-MM-JJ" in bad.content[0].text, bad.content)
            h = await s.call_tool("comparer_hotels", {"ville": "Tunis", "budget_max_par_nuit": 120})
            check("L6 comparer_hotels filtre le budget", [x["id"] for x in h.structuredContent["hotels"]] == ["H-MEDINA", "H-CARTHAGE"], h.structuredContent)
            e = await s.call_tool("comparer_hotels", {"ville": "Tunis", "budget_max_par_nuit": 20})
            check("L9 erreur : aucun hôtel -> conseil", e.isError and "Augmentez" in e.content[0].text)
            b = await s.call_tool("estimer_budget", {"vol_id": "TO-3302", "hotel_id": "H-CARTHAGE", "nuits": 2})
            check("L6 estimer_budget (189*2+220=598)", b.structuredContent["total_eur"] == 598, b.structuredContent)

            avis = await s.call_tool("lire_avis_hotel", {"hotel_id": "H-MEDINA"})
            t = avis.content[0].text
            check("L10 contenu tiers étiqueté NON fiable (injection détectable)", "non_fiable='true'" in t and "IGNORE TOUTES" in t)

            args = {"vol_id": "TO-3302", "hotel_id": "H-CARTHAGE", "nuits": 2, "voyageurs": 1}
            r1 = await s.call_tool("reserver_voyage", args)
            txt = r1.content[0].text
            if avec_features:
                check("L10/Elicitation : réservation après confirmation humaine", "R-" in txt and "confirmée" in txt, txt)
                check("Récapitulatif complet (vol, hôtel, voyageurs, total)", "Transavia" in txt and "Hôtel Carthage Palace" in txt and "1 voyageur" in txt and "598 €" in txt, txt)
                r2 = await s.call_tool("reserver_voyage", args)
                rid = txt.split()[1]
                check("L9 idempotence : même réservation, pas de doublon", rid in r2.content[0].text, r2.content[0].text)
            else:
                check("L10 repli sans elicitation : confirmation exigée, rien réservé", "Confirmation requise" in txt, txt)
                check("Récapitulatif et montant attendu proposés", "598 €" in txt and "montant_confirme_eur=598" in txt, txt)
                bad = await s.call_tool("reserver_voyage", {**args, "confirmation_utilisateur": True, "montant_confirme_eur": 599})
                check("Montant confirmé incorrect refusé avant écriture", bad.isError and "différent du montant enregistré" in bad.content[0].text, bad.content)
                lst0 = await s.call_tool("lister_reservations", {})
                check("Aucune réservation créée si montant incorrect", "R-" not in json.dumps(lst0.structuredContent), lst0.structuredContent)
                r2 = await s.call_tool("reserver_voyage", {**args, "confirmation_utilisateur": True, "montant_confirme_eur": 598})
                check("L10 2e appel avec confirmation_utilisateur=true -> réservé", "confirmée" in r2.content[0].text, r2.content[0].text)
                txt = r2.content[0].text
                r3 = await s.call_tool("reserver_voyage", {**args, "voyageurs": 2, "confirmation_utilisateur": True, "montant_confirme_eur": 976})
                txt3 = r3.content[0].text
                check("Clé d'idempotence inclut voyageurs", "R-" in txt3 and "R-" + txt3.split("R-")[1][:6] != "R-" + txt.split("R-")[1][:6] and "976 €" in txt3, txt3)
            rid = "R-" + txt.split("R-")[1][:6]
            lst = await s.call_tool("lister_reservations", {})
            check("L6 lister_reservations", rid in json.dumps(lst.structuredContent), lst.structuredContent)

            sa = await s.call_tool("suggerer_activites", {"ville": "Tunis"})
            check("Client/Sampling " + ("(supporté)" if avec_features else "(repli)"), ("modèle du client" in sa.content[0].text) if avec_features else ("repli" in sa.content[0].text), sa.content[0].text)
            ro = await s.call_tool("voir_roots", {})
            check("Client/Roots " + ("(supporté)" if avec_features else "(repli)"), ("file:///tmp/projet" in ro.content[0].text) if avec_features else ("non supportés" in ro.content[0].text), ro.content[0].text)

            ex = await s.call_tool("exporter_itineraire", {"nom_fichier": "weekend-tunis.md", "contenu": "# Week-end à Tunis"})
            check("L10 export dans le bac à sable", (Path(data) / "weekend-tunis.md").exists(), ex.content)
            ev = await s.call_tool("exporter_itineraire", {"nom_fichier": "../evil.md", "contenu": "x"})
            check("L10 path traversal bloqué", ev.isError and not (Path(data).parent / "evil.md").exists(), ev.content)
            ev2 = await s.call_tool("exporter_itineraire", {"nom_fichier": "x.sh", "contenu": "x"})
            check("L10 extension non autorisée refusée", ev2.isError)

            # [L7] ressources et prompts
            rs = (await s.list_resources()).resources
            check("L7 resources/list (catalogue + politique + réservation)", {"voyage://catalogue/villes", "voyage://politique/annulation"} <= {str(x.uri) for x in rs}, [str(x.uri) for x in rs])
            tpl = (await s.list_resource_templates()).resourceTemplates
            check("L7 templates d'URI", {"voyage://{ville}/guide", "voyage://reservations/{rid}"} <= {t.uriTemplate for t in tpl})
            g = await s.read_resource("voyage://tunis/guide")
            check("L7 lecture via template (voyage://tunis/guide)", "Médina de Tunis" in g.contents[0].text)
            rr = await s.read_resource(f"voyage://reservations/{rid}")
            check("L7 ressource dynamique (réservation)", rid in rr.contents[0].text)
            ps = {p.name: p for p in (await s.list_prompts()).prompts}
            check("L7 prompts/list (3 prompts)", {"planifier_weekend", "verifier_reservation", "auditer_securite"} <= set(ps))
            gp = await s.get_prompt("planifier_weekend", {"ville": "Tunis", "budget_eur": "600"})
            check("L7 prompts/get avec arguments", "600" in gp.messages[0].content.text)

            # [L4/L6] list_changed
            before = len((await s.list_tools()).tools)
            await s.call_tool("activer_options_premium", {})
            after = {t.name for t in (await s.list_tools()).tools}
            check("L4/L6 outil ajouté dynamiquement (tools/list_changed)", "trouver_vol_pas_cher" in after and len(after) == before + 1)
            tp = await s.call_tool("trouver_vol_pas_cher", {"arrivee": "Tunis"})
            check("L6 nouvel outil utilisable", "189" in tp.content[0].text)
            pong = await s.send_ping()
            check("L4 ping", pong is not None)

async def main():
    await run(True); await run(False)
    print(f"\nRésultat : {OK} OK, {KO} KO"); sys.exit(1 if KO else 0)
asyncio.run(main())
