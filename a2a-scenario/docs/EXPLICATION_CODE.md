# Visite guidée du code

Ordre de lecture conseillé : **1.** `a2a_mini.py` → **2.** `agent_vols.py` → **3.** `agent_hotels.py` → **4.** `assistant_voyage.py` → **5.** `mcp_tools.py` → **6.** `mcp_client_child.py`.
Python de niveau intermédiaire suffit (async/await, dictionnaires). Chaque morceau ci-dessous renvoie à une notion du cours A2A.

## 1. `a2a_mini.py` : le « moteur » d'un agent A2A

| Morceau | Ce qu'il fait | Notion du cours |
|---|---|---|
| `class Task` | Une tâche : `id`, `context_id`, `state`, `artifacts`, file d'événements. `snapshot()` produit le JSON envoyé au client (`TASK_STATE_…`). | Task, états, contextId |
| `Task.set(état, texte)` | Change l'état **et** publie un événement (pour le streaming). | Cycle de vie |
| `Task.add_artifact(nom, parts)` | Ajoute un livrable : liste de *parts* (`{"text":…}` ou `{"data":…}`). | Artifact, Part |
| `ask(task, question)` | Passe en `INPUT_REQUIRED` puis **attend** (`await`) la réponse du client. Le travail est suspendu, pas recommencé. | INPUT_REQUIRED |
| `build_app(card, work, token)` | Construit l'application web : 2 routes. | Bindings (JSON-RPC sur HTTP) |
| Route `GET /.well-known/agent-card.json` | Renvoie la carte, **publique**. | Agent Card, découverte |
| Route `POST /a2a` | 1) vérifie le jeton Bearer → 401 ; 2) vérifie `A2A-Version` ; 3) aiguille la méthode. | Sécurité, opérations |
| `SendMessage` | Nouvelle tâche (pas de `taskId`) **ou reprise** (`taskId` + état `INPUT_REQUIRED`). Attend un état stable puis répond. | Opérations |
| `SendStreamingMessage` | Renvoie un flux **SSE** : un événement par changement d'état. | Streaming |
| `returnImmediately` | Répond tout de suite ; le client fait ensuite `GetTask`. | Polling |
| `GetTask` / `CancelTask` | Relit / annule (refuse si état terminal). | Opérations, états terminaux |
| `runner()` | Exécute le travail de l'agent ; transforme toute exception en état `FAILED` avec message. | Échecs propres |

**Idée clé** : un agent = *une fonction `travail(task, texte, donnees)`* + *une carte* + *un jeton*. Le framework s'occupe du protocole.

## 2. `agent_vols.py`
- `CARTE` : l'Agent Card (nom, `supportedInterfaces`, `capabilities.streaming`, `skills`, `securitySchemes`).
- `travail()` : (1) lit la demande dans la *part* `data` (sinon regex sur le texte) ; (2) si la date manque → `await ask(...)` ;
  (3) appelle l'outil **MCP** `rechercher_vols` ; (4) ajoute l'artefact « Offres de vol » ; (5) `COMPLETED`.
- Les messages `task.set("WORKING", "[MCP] Appel…")` sont ce que le client voit en **streaming**.

## 3. `agent_hotels.py`
- Même squelette. Particularités : demande le **budget** (`INPUT_REQUIRED`), produit **deux artefacts**, et marque les avis
  clients `metadata.untrusted = True` : l'agent sait que ce contenu vient de tiers et le **dit** au client.

## 4. `assistant_voyage.py` : le client
- `decouvrir()` : applique la **liste blanche** (`AGENTS`) *avant* tout appel réseau, puis lit la carte.
- `rpc()` / `flux()` : appels JSON-RPC et lecture SSE, avec le jeton **propre à chaque agent** (`entetes()`).
- `deleguer()` : envoie le message ; **tant que** la tâche est `INPUT_REQUIRED`, pose la question à l'humain et répond sur le même `taskId`.
  Gère streaming (`flux`) ou polling (`returnImmediately` + `GetTask`).
- `main()` : `asyncio.gather(...)` lance vols et hôtels **en parallèle** ; puis sécurité (`INJECTION`), outils MCP, confirmation humaine.
- Les étiquettes `[A2A]`, `[MCP]`, `[SÉCU]`, `[SAMI]` de la sortie rappellent à quel « axe » appartient chaque ligne.

## 5. `mcp_tools.py` : le pont MCP
Choisit le serveur selon le **rôle** : `vols` → `voyage_server_2026.py` (`.venv2`), `hotels` et `assistant` →
`voyage_server.py` (`.venv1`). `A2A_MCP_PROFILE=classic` force tout sur le serveur classique.
Les variables `MYSQL_*` et `VOYAGE_DATA_DIR` sont transmises au serveur, qui lit/écrit via `db.py`.
`appeler_outil_mcp()` n'importe aucun SDK : il lance `mcp_client_child.py` avec le bon Python et lit son JSON.
C'est volontairement simple (un processus par appel) ; en production on garderait la session ouverte.

## 6. `mcp_client_child.py` : le client stdio interne
Exécuté par le Python du serveur cible. Il utilise `ClientSession` (SDK 1.x) ou `Client(mode="auto")`
(SDK 2.x), appelle l'outil, puis renvoie `{"contenu": …, "erreur": …}` sur stdout. Cela évite de
mélanger deux versions majeures du SDK MCP dans un seul environnement.

## Où se trouve chaque idée de sécurité ?
| Idée | Fichier / endroit |
|---|---|
| Carte publique sans secret | `CARTE` (aucun jeton dedans ; vérifié par `test_a2a.py`) |
| Un jeton par agent | `build_app(... token)` + `entetes()` |
| Liste blanche d'agents | `AGENTS` + `decouvrir()` |
| Contenu tiers non fiable | `metadata.untrusted` + `INJECTION` |
| Confirmation humaine | `main()` étape 5 |
| Erreurs sans fuite d'infos | `runner()` : message court, pas de trace complète |

## Pour passer à la production
Remplacer `a2a_mini.py` par le **SDK A2A officiel**, brancher un **LLM** dans chaque agent, stocker les tâches dans une base,
gérer les notifications push, signer les Agent Cards, utiliser **OAuth 2.0** (et non des jetons fixes) et déployer derrière HTTPS.
