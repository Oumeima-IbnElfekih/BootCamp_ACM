#!/usr/bin/env python3
"""
Agence Voyage Tunis, édition « NOUVEAUTÉS 2026-07-28 » (SDK Python officiel « mcp » 2.x, MCPServer)
==================================================================================================
Complète voyage_server.py (SDK 1.x) pour la leçon 11 « Nouveautés & évolutions » :

  • Protocole SANS ÉTAT      : en HTTP, aucune session ; chaque requête est autonome (le SDK gère _meta/en-têtes).
  • MRTR                     : reserver_voyage renvoie InputRequiredResult (confirmation) ; le client RENVOIE une
                               requête complète avec input_responses + request_state. Aucun état serveur.
  • Intégrité de requestState: le SDK scelle/vérifie request_state (le client est considéré comme hostile).
  • Cache des listes         : cache_hints -> ttlMs / cacheScope sur tools/list, resources/list…
  • MCP Apps                 : un outil lié à une ressource ui:// (petite carte HTML de budget).
  • Abonnements              : subscriptions/listen + notifications d'événements (ressource mise à jour).
  • Dépréciations            : pas de Roots/Sampling/Logging ici ; l'elicitation passe par MRTR.
  • Tasks (extension)        : non fournie par ce SDK au moment de l'écriture -> voir l'atelier
                               mcp-atelier/demo_server_2026.py (tasks/get) et la spécification.

Lancer :  python voyage_server_2026.py            (stdio)
          python voyage_server_2026.py --http     (http://127.0.0.1:8001/mcp, sans état)
Réf. :   https://modelcontextprotocol.io/specification/2026-07-28
"""
from __future__ import annotations

import json
import sys
import time
from datetime import date

import mcp_types as types
from mcp.server.apps import Apps
from mcp.server.caching import CacheHint
from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError  # noqa: F401  (disponible pour vos erreurs)
from pydantic import BaseModel

import db

# Données en MySQL (XAMPP) via db.py. Config: MYSQL_HOST/PORT/USER/PASSWORD/DATABASE.
# Initialisation: init_mysql.sql

# ------------------------------- MCP Apps : UI liée à un outil --------------------------------------
apps = Apps()
CARTE_BUDGET = """<!doctype html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Budget week-end à Tunis</title>
<style>
  :root {
    --bg: #0f172a;
    --card: #ffffff;
    --ink: #0f172a;
    --muted: #64748b;
    --line: #e2e8f0;
    --brand: #2563eb;
    --brand-soft: #eff6ff;
    --accent: #10b981;
    --radius: 16px;
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; }
  body {
    font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    color: var(--ink);
    background: linear-gradient(135deg, #f8fafc 0%, #eef2ff 100%);
    padding: 20px;
    display: flex;
    justify-content: center;
    -webkit-font-smoothing: antialiased;
  }
  .budget-card {
    width: 100%;
    max-width: 420px;
    background: var(--card);
    border-radius: var(--radius);
    box-shadow: 0 10px 30px -12px rgba(15, 23, 42, .25), 0 2px 6px rgba(15, 23, 42, .06);
    overflow: hidden;
    animation: rise .35s ease-out both;
  }
  @keyframes rise {
    from { opacity: 0; transform: translateY(8px); }
    to   { opacity: 1; transform: translateY(0); }
  }
  .head {
    padding: 22px 22px 18px;
    background: linear-gradient(135deg, var(--brand) 0%, #4f46e5 100%);
    color: #fff;
    position: relative;
    overflow: hidden;
  }
  .head::after {
    content: "";
    position: absolute;
    right: -40px; top: -40px;
    width: 140px; height: 140px;
    background: rgba(255, 255, 255, .12);
    border-radius: 50%;
  }
  .head .eyebrow {
    font-size: 12px;
    letter-spacing: .08em;
    text-transform: uppercase;
    opacity: .85;
    margin: 0 0 6px;
  }
  .head h1 {
    font-size: 20px;
    font-weight: 700;
    margin: 0;
    position: relative;
    z-index: 1;
  }
  .head .place {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    margin-top: 10px;
    font-size: 13px;
    opacity: .92;
    position: relative;
    z-index: 1;
  }
  .rows { padding: 8px 22px 4px; }
  .row {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 14px 0;
    border-bottom: 1px solid var(--line);
  }
  .row:last-of-type { border-bottom: none; }
  .icon {
    flex: 0 0 38px;
    height: 38px;
    display: grid;
    place-items: center;
    border-radius: 10px;
    background: var(--brand-soft);
    font-size: 18px;
  }
  .row .label { flex: 1; min-width: 0; }
  .row .label .name { font-size: 14px; font-weight: 600; }
  .row .label .sub { font-size: 12px; color: var(--muted); margin-top: 2px; }
  .row .amount {
    font-variant-numeric: tabular-nums;
    font-weight: 600;
    font-size: 15px;
  }
  .total {
    margin: 10px 0 0;
    padding: 16px 22px 20px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    background: #f8fafc;
    border-top: 1px solid var(--line);
  }
  .total .t-label { font-size: 13px; color: var(--muted); font-weight: 500; }
  .total .t-value {
    font-size: 24px;
    font-weight: 800;
    color: var(--accent);
    font-variant-numeric: tabular-nums;
    letter-spacing: -.01em;
  }
  .badge {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    margin: 0 22px 18px;
    padding: 6px 10px;
    font-size: 12px;
    font-weight: 600;
    color: #047857;
    background: #ecfdf5;
    border: 1px solid #a7f3d0;
    border-radius: 999px;
  }
  .badge::before { content: "\\2713"; font-weight: 700; }
</style></head>
<body>
  <section class="budget-card">
    <header class="head">
      <p class="eyebrow">Estimation du budget</p>
      <h1>Week-end à Tunis</h1>
      <span class="place">&#9992; 2 nuits &middot; 1 voyageur</span>
    </header>
    <div class="rows">
      <div class="row">
        <span class="icon" aria-hidden="true">&#9992;</span>
        <div class="label">
          <div class="name">Vol aller-retour</div>
          <div class="sub">Paris &rarr; Tunis</div>
        </div>
        <span class="amount">378 &euro;</span>
      </div>
      <div class="row">
        <span class="icon" aria-hidden="true">&#127976;</span>
        <div class="label">
          <div class="name">H&ocirc;tel Carthage</div>
          <div class="sub">2 nuits &middot; 110 &euro;/nuit</div>
        </div>
        <span class="amount">220 &euro;</span>
      </div>
    </div>
    <div class="total">
      <span class="t-label">Total estim&eacute;</span>
      <span class="t-value">598 &euro;</span>
    </div>
    <span class="badge">Dans le budget</span>
  </section>
</body></html>"""


@apps.tool(resource_uri="ui://voyage/budget.html", description="Affiche une carte de budget (MCP Apps).")
def afficher_budget(ctx: Context) -> str:
    # [SEP-2133] doit rester utile SANS UI : toujours renvoyer un texte pour les clients sans Apps.
    return "Budget : vol 378 € + hôtel 220 € = 598 €."


apps.add_html_resource("ui://voyage/budget.html", CARTE_BUDGET)


def _date_iso(nom: str, valeur: str | None) -> str | None:
    if valeur is None:
        return None
    try:
        date.fromisoformat(valeur)
    except (TypeError, ValueError):
        raise ToolError(f"{nom} invalide « {valeur} ». Utilisez le format AAAA-MM-JJ, par exemple 2026-12-12.")
    return valeur


def _recap_dates(dates: dict) -> str:
    if not any(dates.values()):
        return " Dates non communiquées : à confirmer avec l'agence."
    return (f" Dates : vol aller {dates.get('date_depart') or 'à confirmer'}, "
            f"retour {dates.get('date_retour') or 'à confirmer'}; "
            f"hôtel du {dates.get('date_checkin') or 'à confirmer'} "
            f"au {dates.get('date_checkout') or 'à confirmer'}.")


# ------------------------------- Serveur --------------------------------------------------------------
mcp = MCPServer(
    "agence-voyage-tunis-2026",
    instructions="Édition 2026-07-28 : MRTR, MCP Apps, cache, abonnements. N'appelez reserver_voyage qu'avec accord de l'utilisateur.",
    extensions=[apps],
    # [SEP-2549] Les listes sont rarement modifiées : un client peut les garder 60 s (« public » = partageable)
    cache_hints={"tools/list": CacheHint(ttl_ms=60_000, scope="public"),
                 "resources/list": CacheHint(ttl_ms=60_000, scope="public")},
)


class Siege(BaseModel):
    confirmer: bool
    siege: str = "hublot"


@mcp.tool(title="Rechercher des vols",annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True
    })
def rechercher_vols(arrivee: str = "tunis") -> list[dict]:
    """Lecture seule : vols vers une ville, du moins cher au plus cher."""
    rows = db.get_vols_by_arrivee(arrivee.strip().lower())
    return [{"id": r["id"], "compagnie": r["compagnie"], "prix_eur": r["prix_eur"]} for r in rows]


@mcp.tool(title="Réserver le voyage (MRTR)", annotations={
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": True
    })
async def reserver_voyage(
    vol_id: str, hotel_id: str, nuits: int, ctx: Context,
    date_depart: str | None = None, date_retour: str | None = None,
    date_checkin: str | None = None, date_checkout: str | None = None,
):
    """Réserve vol + hôtel. Tour 1 : demande la confirmation (InputRequiredResult). Tour 2 : le client renvoie
    la requête complète avec input_responses + request_state ; le serveur ne garde RIEN en mémoire.
    Les dates (AAAA-MM-JJ) sont facultatives et voyagent avec le request_state entre les deux tours."""
    vol = db.get_vol(vol_id)
    hotel = db.get_hotel(hotel_id)
    if not vol or not hotel:
        raise ToolError("vol_id ou hotel_id inconnu : appelez d'abord rechercher_vols.")
    total = vol["prix_eur"] * 2 + hotel["prix_nuit_eur"] * nuits
    vol_label, hotel_label = vol["compagnie"], hotel["nom"]
    dates = {
        "date_depart": _date_iso("date_depart", date_depart),
        "date_retour": _date_iso("date_retour", date_retour),
        "date_checkin": _date_iso("date_checkin", date_checkin),
        "date_checkout": _date_iso("date_checkout", date_checkout),
    }
    dates["date_checkin"] = dates["date_checkin"] or dates["date_depart"]
    dates["date_checkout"] = dates["date_checkout"] or dates["date_retour"]
    if dates["date_depart"] and dates["date_retour"] and dates["date_retour"] < dates["date_depart"]:
        raise ToolError("La date de retour doit être postérieure ou égale à la date de départ.")
    if dates["date_checkin"] and dates["date_checkout"] and dates["date_checkout"] < dates["date_checkin"]:
        raise ToolError("La date de sortie de l'hôtel doit être postérieure ou égale à la date d'arrivée.")

    # Connexion « ancienne » (ex. Claude Desktop, handshake initialize) : MRTR n'existe pas -> elicitation classique.
    if not ctx.protocol_version or ctx.protocol_version < "2026-07-28":
        try:
            r = await ctx.elicit(message=f"Confirmer {vol_label} {vol_id} + {hotel_label} "
                                         f"({nuits} nuits) pour {total} € ?" + _recap_dates(dates), schema=Siege)
            if r.action != "accept" or not r.data.confirmer:
                return "Réservation annulée par l'utilisateur. Aucun changement effectué."
            return _enregistrer({"vol": vol_id, "hotel": hotel_id, "nuits": nuits, "total": total, **dates},
                                r.data.siege)
        except ToolError:
            raise
        except Exception:
            return (f"Confirmation requise : total {total} €." + _recap_dates(dates) +
                    " Ce client ne permet pas la fenêtre de confirmation : demandez à l'utilisateur de confirmer "
                    "en toutes lettres, puis réessayez avec un client moderne ou Inspector.")

    reponses = ctx.input_responses
    if not reponses or "confirmation" not in reponses:               # ---- tour 1 : il manque la confirmation
        return types.InputRequiredResult(
            input_requests={"confirmation": types.ElicitRequest(params=types.ElicitRequestFormParams(
                message=f"Confirmer {vol_label} {vol_id} + {hotel_label} ({nuits} nuits) pour {total} € ?"
                        + _recap_dates(dates),
                requested_schema={"type": "object", "properties": {
                    "confirmer": {"type": "boolean", "title": "Je confirme"},
                    "siege": {"type": "string", "enum": ["hublot", "couloir"], "title": "Siège"}},
                    "required": ["confirmer"]}))},
            request_state=json.dumps({"vol": vol_id, "hotel": hotel_id, "nuits": nuits, "total": total, **dates}),
        )                                                              # le SDK scelle request_state (intégrité)
    rep = reponses["confirmation"]                                     # ---- tour 2 : on a la réponse
    if getattr(rep, "action", "") != "accept" or not (rep.content or {}).get("confirmer"):
        return "Réservation annulée par l'utilisateur. Aucun changement effectué."
    etat = json.loads(ctx.request_state or "{}")                      # état reçu, déjà vérifié par le SDK
    return _enregistrer(etat, (rep.content or {}).get("siege", "hublot"))

def _enregistrer(etat: dict, siege: str) -> str:
    vol, hotel, nuits, total = etat.get("vol"), etat.get("hotel"), etat.get("nuits"), etat.get("total")
    cle = (f"2026|{vol}|{hotel}|{nuits}|{total}|{siege}|"
           f"{etat.get('date_depart')}|{etat.get('date_retour')}|"
           f"{etat.get('date_checkin')}|{etat.get('date_checkout')}")
    existante = db.get_reservation_by_cle(cle)
    if existante:
        rid = existante["id"]
    else:
        rid = f"R-{abs(hash((vol, hotel, nuits, siege, etat.get('date_depart'), etat.get('date_retour')))) % 10**6:06d}"
        db.insert_reservation({"id": rid, "cle": cle, "vol_id": vol, "hotel_id": hotel,
                               "nuits": nuits, "voyageurs": 1, "total_eur": total, "siege": siege,
                               "date_depart": etat.get("date_depart"), "date_retour": etat.get("date_retour"),
                               "date_checkin": etat.get("date_checkin"), "date_checkout": etat.get("date_checkout")})
    return f"Réservation {rid} confirmée, siège {siege}, total {total} €." + _recap_dates(etat)


@mcp.tool(title="Mettre à jour la météo (déclenche une notification)")
async def mettre_a_jour_meteo(ville: str, texte: str, ctx: Context) -> str:
    """Modifie la ressource voyage://meteo/{ville} et notifie les clients abonnés (subscriptions/listen)."""
    db.upsert_meteo(ville, texte)
    await ctx.notify_resource_updated(f"voyage://meteo/{ville.lower()}")
    return f"Météo de {ville} mise à jour."


@mcp.resource("voyage://meteo/{ville}", mime_type="text/plain", title="Météo")
def meteo(ville: str) -> str:
    return db.get_meteo(ville)


@mcp.resource("voyage://catalogue/villes", mime_type="application/json")
def catalogue() -> str:
    villes = db.get_villes()
    return json.dumps({k: v["pays"] for k, v in villes.items()}, ensure_ascii=False)


@mcp.prompt(title="Planifier un week-end")
def planifier_weekend(ville: str = "Tunis") -> str:
    return f"Planifie un week-end à {ville} : cherche des vols, propose un budget, demande-moi les dates de départ et de retour, puis demande-moi avant de réserver."


if __name__ == "__main__":
    if "--http" in sys.argv:
        mcp.run(transport="streamable-http", host="127.0.0.1", port=8001, stateless_http=True)
    else:
        mcp.run(transport="stdio")
