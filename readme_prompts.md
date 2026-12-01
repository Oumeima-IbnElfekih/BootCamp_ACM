# readme_prompts.md — Prompts du scénario simple

| Serveur dans Claude Desktop | Fichier | Section |
|---|---|---|
| `agence-voyage-tunis` | `mcp-scenario/voyage_server.py` | [1. Serveur classique](#1-serveur-classique--agence-voyage-tunis) |
| `agence-voyage-tunis-2026` | `mcp-scenario/voyage_server_2026.py` | [2. Serveur 2026](#2-serveur-2026--agence-voyage-tunis-2026) |

Fil rouge : Sami prépare un week-end à Tunis (vol + hôtel + budget). Données fictives : vol `TO-3302` 189 € (aller-retour 378 €), hôtel `H-CARTHAGE` 110 €/nuit ; 2 nuits, 1 voyageur = **598 €**. Dates : 2026-12-12 → 2026-12-14 (`AAAA-MM-JJ`).

> Les prompts ne nomment jamais le serveur : **sélectionnez-le vous-même dans Claude Desktop** avant de copier un prompt. Les deux serveurs exposent des outils homonymes (`rechercher_vols`, `reserver_voyage`) ; le choix du serveur est donc fait côté client.

**Prérequis :** MySQL/XAMPP démarré et `init_mysql.sql` exécuté ; `python make_config.py --install` ; Claude Desktop quitté puis rouvert ; nouvelle conversation.
---
**Mcp Inspector :** npx @modelcontextprotocol/inspector@latest "\.venv1\Scripts\python.exe" "\voyage_server.py" 
---

## 1. Serveur classique — `agence-voyage-tunis`

###  Vols, hôtels et budget (lecture seule)
> Trouve les vols Paris → Tunis le 2026-12-12, compare les hôtels de Tunis sous 120 € la nuit, puis estime le budget pour `TO-3302` + `H-CARTHAGE`, 2 nuits, 1 voyageur. Ne réserve rien.

###  Réserver avec les dates
> Réserve `TO-3302` + `H-CARTHAGE` pour 2 nuits et 1 voyageur : vol aller le 2026-12-12, retour le 2026-12-14, hôtel du 2026-12-12 au 2026-12-14. Montre-moi le récapitulatif et le total avant de continuer.

### Confirmer la réservation
> Je confirme 598 € et les dates du 12 au 14 décembre 2026. Appelle `reserver_voyage` avec `confirmation_utilisateur=true`, `montant_confirme_eur=598`, `date_depart=2026-12-12`, `date_retour=2026-12-14`, `date_checkin=2026-12-12`, `date_checkout=2026-12-14`.

**Attendu :** `Réservation R-XXXXXX confirmée` ; notez l'identifiant. Un autre montant est refusé ; refaire la même réservation renvoie le même identifiant (idempotence).

### Vérifier
> Liste mes réservations.

---

## 2. Serveur 2026 — `agence-voyage-tunis-2026`


### Outil homonyme et carte de budget
> Cherche les vols vers Tunis, puis affiche le budget.


###  Réserver (MRTR, tour 1)
> Réserve `TO-3302` + `H-CARTHAGE` pour 2 nuits, vol le 2026-12-12 / retour le 2026-12-14, hôtel du 2026-12-12 au 2026-12-14.

**Attendu :** confirmation demandée avant toute écriture, avec le choix du siège (`hublot`/`couloir`) et les dates. Avec un client ancien, repli sur « Confirmation requise… ».

###  Confirmer (MRTR, tour 2)
> Je confirme : `confirmer=true`, siège `hublot`, total 598 €. Termine la réservation.

**Attendu :** `Réservation R-YYYYYY confirmée, siège hublot, total 598 €.` Le `request_state` scellé accompagne la réponse ; aucun état n'est gardé côté serveur.

---

## Dépannage express

- **Serveurs absents :** chemins absolus dans `claude_desktop_config.json`, environnements `.venv1`/`.venv2`, Claude Desktop quitté puis rouvert.
- **Menu « + » sans prompts/ressources, confirmation ou sampling « repli » :** comportement normal selon la version de Claude Desktop ; utilisez les prompts tapés ci-dessus, ou MCP Inspector et `test_client_v1.py` / `test_client_2026.py` pour voir le protocole complet.

