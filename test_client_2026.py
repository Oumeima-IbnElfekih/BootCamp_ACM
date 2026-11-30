#!/usr/bin/env python3
"""Test automatique de voyage_server_2026.py (SDK 2.x) : sans état, MRTR, cache, Apps, abonnements."""
import asyncio, sys
from pathlib import Path
import mcp_types as types
from mcp.client.client import Client
from mcp.client.stdio import StdioServerParameters

OK = KO = 0
def check(nom, cond, detail=""):
    global OK, KO
    OK += bool(cond); KO += (not cond)
    print(("  OK  " if cond else "  KO  ") + nom + (f"  -> {detail}" if detail and not cond else ""))

SRV = str(Path(__file__).with_name("voyage_server_2026.py"))
async def on_elicit(ctx, params):
    return types.ElicitResult(action="accept", content={"confirmer": True, "siege": "couloir"})

def reset_db():
    import os, mysql.connector
    cfg = {"host": os.environ.get("MYSQL_HOST","127.0.0.1"), "port": int(os.environ.get("MYSQL_PORT","3306")),
           "user": os.environ.get("MYSQL_USER","root"), "password": os.environ.get("MYSQL_PASSWORD",""),
           "database": os.environ.get("MYSQL_DATABASE","agence_voyage_tunis"), "charset": "utf8mb4"}
    conn = mysql.connector.connect(**cfg); cur = conn.cursor()
    cur.execute("DELETE FROM reservations")
    cur.execute("INSERT INTO meteo (ville_code,texte) VALUES ('tunis','Ensoleillé, 19 °C') ON DUPLICATE KEY UPDATE texte=VALUES(texte)")
    conn.commit(); cur.close(); conn.close()

async def main():
    for mode in ("auto", "legacy"):
        reset_db()
        print(f"\n=== mode de connexion : {mode} ===")
        async with Client(StdioServerParameters(command=sys.executable, args=[SRV]), mode=mode, elicitation_callback=on_elicit) as c:
            print("  protocole négocié :", c.protocol_version)
            moderne = c.protocol_version >= "2026-07-28"
            check("version attendue pour le mode " + mode, moderne == (mode == "auto"), c.protocol_version)
            lt = await c.list_tools()
            tools = lt.tools
            if moderne:
                check("Cache : tools/list porte ttl_ms=60000 et scope public", lt.ttl_ms == 60000 and str(lt.cache_scope) == "public", (lt.ttl_ms, lt.cache_scope))
            names = {t.name for t in tools}
            check("tools/list : 4 outils (dont afficher_budget MCP Apps)", {"rechercher_vols", "reserver_voyage", "afficher_budget", "mettre_a_jour_meteo"} <= names, names)
            app = next(t for t in tools if t.name == "afficher_budget")
            check("MCP Apps : _meta.ui.resourceUri = ui://voyage/budget.html", (app.meta or {}).get("ui", {}).get("resourceUri") == "ui://voyage/budget.html", app.meta)
            html = await c.read_resource("ui://voyage/budget.html")
            check("MCP Apps : la ressource ui:// est servie en text/html;profile=mcp-app", "mcp-app" in (html.contents[0].mime_type or ""), html.contents[0].mime_type)
            ab = await c.call_tool("afficher_budget", {})
            check("MCP Apps : repli texte pour clients sans UI", "598" in ab.content[0].text)
            r = await c.call_tool("reserver_voyage", {"vol_id": "TO-3302", "hotel_id": "H-CARTHAGE", "nuits": 2})
            t = r.content[0].text
            check(("MRTR (2026-07-28)" if moderne else "Elicitation classique (connexion ancienne, type Claude Desktop)"), "confirmée" in t and "couloir" in t and "598" in t, t)
            bad = await c.call_tool("reserver_voyage", {"vol_id": "XX", "hotel_id": "H-CARTHAGE", "nuits": 2})
            check("Erreur actionnable", bad.is_error and "rechercher_vols" in bad.content[0].text, bad.content)
            res = await c.list_resources()
            check("resources/list", any(str(x.uri) == "voyage://catalogue/villes" for x in res.resources))
            m = await c.read_resource("voyage://meteo/tunis")
            check("template de ressource voyage://meteo/{ville}", "Ensoleillé" in m.contents[0].text)
    print("\n=== abonnements (subscriptions/listen) ===")
    async with Client(StdioServerParameters(command=sys.executable, args=[SRV]), mode="auto") as c:
        async with c.listen(resource_subscriptions=["voyage://meteo/tunis"]) as sub:
            await c.call_tool("mettre_a_jour_meteo", {"ville": "Tunis", "texte": "Pluie, 14 °C"})
            ev = await asyncio.wait_for(sub.__anext__(), 5)
            check("Abonnement : événement reçu après mise à jour de la ressource", "meteo/tunis" in str(ev), ev)
            m = await c.read_resource("voyage://meteo/tunis")
            check("Ressource relue après notification", "Pluie" in m.contents[0].text)
    print(f"\nRésultat : {OK} OK, {KO} KO"); sys.exit(1 if KO else 0)
asyncio.run(main())
