# Scénario A2A : « Agence Voyage Tunis », la suite du scénario MCP 

Dans le scénario MCP, un seul client (Claude Desktop) parlait à un ou deux serveurs MCP.
Ici, la même agence devient **un système de plusieurs agents autonomes qui collaborent via A2A**,
et chacun utilise **en interne** l'un des serveurs MCP du projet. Les données (vols, hôtels, avis,
réservations, météo) viennent désormais de **MySQL/XAMPP** via `db.py`.

```
                    Sami  (vous, l
                    'utilisateur)
                      │  « un week-end à Tunis »
                      ▼
        ┌───────────────────────────┐          ┌──────────────────────────────┐
        │  Assistant Voyage          │  MCP     │ voyage_server.py (SDK 1.x)    │
        │  agent CLIENT A2A          │─────────▶│ estimer_budget               │
        │  (assistant_voyage.py)     │          │ reserver_voyage              │
        └──────────┬───────┬─────────┘          │ exporter_itineraire …        │
          A2A      │       │      A2A           └──────────────┬───────────────┘
        ┌──────────▼──┐  ┌─▼───────────────┐                   │ MCP
        │ Agent Vols  │  │ Agent Hôtels    │   MCP              │
        │ :9101       │  │ :9102           │───────────────────┘
        │ serveur A2A │  │ serveur A2A     │
        └──────┬──────┘  └─────────────────┘
               │ MCP
        ┌──────▼──────────────────────────────┐
        │ voyage_server_2026.py (SDK 2.x)     │
        │ rechercher_vols (arrivee seulement) │
        └──────┬──────────────────────────────┘
               │ db.py
        ┌──────▼──────────────────────────────┐
        │ MySQL/XAMPP : agence_voyage_tunis   │
        │ villes, vols, hotels, avis,         │
        │ reservations, meteo                 │
        └─────────────────────────────────────┘
```

**La phrase à retenir : A2A entre les agents (axe horizontal), MCP entre un agent et ses outils (axe vertical).**

## 1. Le lien avec le scénario MCP

| Dans le scénario MCP | Dans le scénario A2A |
|---|---|
| Deux serveurs MCP (`voyage_server.py`, `voyage_server_2026.py`) | **Les deux sont réutilisés** : vols → 2026, hôtels + assistant → classique (profil `mix`) |
| Données en mémoire (avant migration) | **MySQL** via `db.py` ; les réservations sont persistées dans la table `reservations` |
| Sami parle à Claude, qui appelle des outils | Sami parle à l'**Assistant Voyage**, qui **délègue** à des agents |
| Avis d'hôtel piégé (injection de prompt) | L'**Agent Hôtels** transmet l'avis `untrusted` ; l'assistant détecte l'injection |
| Confirmation humaine avant de réserver | Même principe, avec en plus `montant_confirme_eur` et les dates envoyés à l'outil MCP |
| Jeton Bearer en HTTP | **Un jeton par agent** (« un jeton par saut ») |
| MRTR (serveur 2026) / elicitation (serveur classique) | Conservé côté MCP ; l'assistant A2A garde sa propre confirmation humaine |

## 2. Prérequis et installation

- **Python 3.10+**, **XAMPP avec MySQL démarré**, base `agence_voyage_tunis` créée via `init_mysql.sql`.
- Le dossier `a2a-scenario` reste **dans** `mcp-scenario`, à côté des serveurs `voyage_server*.py`.
- Les deux environnements `mcp-scenario/.venv1` (SDK 1.x) et `.venv2` (SDK 2.x) doivent exister
  (ils sont créés par `mcp-scenario/setup.bat` ou `setup.sh`).

Ordre d'installation (Windows) :

```bat
cd "C:\Users\Oumeima\Downloads\ACM Programme\mcp-scenario-complet\mcp-scenario"
"C:\xampp\mysql\bin\mysql.exe" -u root < init_mysql.sql
setup.bat
cd a2a-scenario
setup.bat
```

Résultat attendu : `Résultat : 40 OK, 0 KO`.

Le `.venv` d'`a2a-scenario` ne contient volontairement **aucun SDK MCP** : les agents hébergent
le protocole A2A (Starlette/uvicorn + httpx), et `mcp_client_child.py` est exécuté par le Python
de `.venv1` ou `.venv2` selon le serveur MCP cible. Cela évite de mélanger les SDK 1.x et 2.x.

## 3. Profils MCP (ce qui a changé)

`mcp_tools.py` choisit le serveur et le Python selon le **rôle** de l'appelant :

| Rôle | Profil par défaut (`A2A_MCP_PROFILE=mix`) | Serveur | Python |
|---|---|---|---|
| `vols` | `2026` | `voyage_server_2026.py` | `.venv2` |
| `hotels` | `classic` | `voyage_server.py` | `.venv1` |
| `assistant` | `classic` | `voyage_server.py` | `.venv1` |

Variables d'environnement :

- `A2A_MCP_PROFILE=mix` (défaut) ou `classic` (tout passe par le serveur classique).
- `A2A_MCP_VOLS`, `A2A_MCP_HOTELS`, `A2A_MCP_ASSISTANT` : `classic` ou `2026` (surcharge par rôle).
- `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE` : transmis aux serveurs MCP.
- `VOYAGE_DATA_DIR` : dossier d'écriture de `exporter_itineraire` (par défaut `%TEMP%\a2a-voyage-data`).
- `A2A_VERBOSE=1` : affiche les journaux des serveurs MCP.

> Le serveur 2026 n'expose ni `comparer_hotels`, ni `lire_avis_hotel`, ni `estimer_budget`, ni
> `exporter_itineraire` : c'est pourquoi les rôles `hotels` et `assistant` restent sur le serveur
> classique dans le profil `mix`.

## 4. Exécuter le scénario

### A. En une commande

```bat
.venv\Scripts\python.exe run_demo.py
```

Variantes :

```bat
.venv\Scripts\python.exe run_demo.py --interactif
.venv\Scripts\python.exe run_demo.py --sans-date --poll
```

### B. Avec 3 terminaux

```bat
:: Terminal 1                         :: Terminal 2                           :: Terminal 3
.venv\Scripts\python.exe agent_vols.py  .venv\Scripts\python.exe agent_hotels.py  .venv\Scripts\python.exe assistant_voyage.py
```

L'assistant est interactif (budget, confirmation). Options : `--budget 120`, `--yes`,
`--sans-date`, `--date-reponse AAAA-MM-JJ`, `--poll`, `--date`.

### C. Avec curl

Voir `docs/EXERCICES_CURL.md` : 12 exercices avec les réponses attendues.

## 5. Ce que vous devez voir

```
━━ Étape 1 · DÉCOUVERTE : lire les Agent Cards
  [A2A]   Agent Vols v1.0.0 · skills : ['search_flights'] · streaming : True · sécurité : ['bearer']
  [SÉCU]  Agent non fiable refusé : http://evil.example:9999 (hors liste blanche)
━━ Étape 2 · DÉLÉGATION en parallèle : vols (SSE, MCP 2026) et hôtels (INPUT_REQUIRED, MCP classique)
  [A2A→hotels] INPUT_REQUIRED · « Quel budget maximum par nuit (en euros) ? »
  [A2A→vols] événement SSE · WORKING · [MCP] Appel de rechercher_vols … (profil 2026)
  [A2A→hotels] réponse envoyée sur la même tâche → COMPLETED
━━ Étape 3 · ARTEFACTS reçus
  [SÉCU]  ⚠ Tentative d'injection détectée dans l'artefact « Avis » : contenu IGNORÉ…
━━ Étape 4 · OUTILS MCP de l'assistant : budget total estimé : 548 €
━━ Étape 5 · CONFIRMATION HUMAINE … Réservation R-XXXXXX confirmée …
```

Étiquettes : **[A2A]** échange entre agents · **[MCP]** appel d'outil · **[SÉCU]** défense · **[SAMI]** décision humaine.
Le fichier `weekend-tunis-a2a.md` est écrit dans `VOYAGE_DATA_DIR`, et la réservation est visible
dans MySQL (`SELECT * FROM reservations;`).

## 6. Les étapes du scénario

| # | Ce qui se passe | Concept A2A | Où dans le code |
|---|---|---|---|
| 1 | L'assistant lit l'**Agent Card** de chaque agent ; une adresse hors liste blanche est refusée | Découverte, confiance | `decouvrir()` dans `assistant_voyage.py` ; `CARTE` dans `agent_*.py` |
| 2a | Demande à l'Agent Vols en **streaming SSE** | `SendStreamingMessage`, états | `flux()` ; `build_app` dans `a2a_mini.py` |
| 2b | L'Agent Hôtels répond **INPUT_REQUIRED** ; l'assistant répond sur le **même `taskId`** | Reprise de tâche | `ask()` ; boucle de `deleguer()` |
| 2c | Les deux agents travaillent **en parallèle** ; chacun appelle son serveur MCP | A2A + MCP | `appeler_outil_mcp()` dans `mcp_tools.py` |
| 3 | **Artefacts** structurés + texte ; l'avis `untrusted` contient une injection, détectée | Message/Part/Artifact, menaces | `artefact()`, `INJECTION` |
| 4 | L'assistant appelle `estimer_budget` sur le serveur classique (MySQL) | MCP vertical | `assistant_voyage.py` |
| 5 | **Confirmation humaine**, puis `reserver_voyage` (montant + dates) et `exporter_itineraire` | Action irréversible | `assistant_voyage.py` |

Options : `--poll` (polling `GetTask`), `--sans-date` (INPUT_REQUIRED côté vols), curl (annulation, erreurs 401…).

## 7. Les fichiers

| Fichier | Rôle |
|---|---|
| `a2a_mini.py` | Mini-framework A2A : carte, JSON-RPC, tâches, états, SSE, jeton. **À lire en premier** |
| `agent_vols.py` | Agent distant n°1 (port 9101) : artefact de vols via le serveur MCP 2026 |
| `agent_hotels.py` | Agent distant n°2 (port 9102) : INPUT_REQUIRED, artefacts, avis non fiable via le serveur classique |
| `assistant_voyage.py` | Agent client : découverte, délégation, sécurité, outils MCP, confirmation humaine |
| `mcp_tools.py` | Pont MCP : choisit profil/serveur/Python selon le rôle et transmet la config MySQL |
| `mcp_client_child.py` | Petit client stdio exécuté par `.venv1` ou `.venv2` (un seul SDK par processus) |
| `run_demo.py` | Lance tout en une commande |
| `test_a2a.py` | 40 tests automatiques (A à F) |
| `docs/EXPLICATION_CODE.md` | Visite guidée du code |
| `docs/EXERCICES_CURL.md` | Exercices curl avec réponses attendues |
| `../README_MYSQL.md` | Installation MySQL et schéma de la base |

## 8. Exercices

1. `--budget 90` : quel hôtel reste ? (`H-CARTHAGE` disparaît.)
2. `A2A_TOKEN_VOLS=faux python assistant_voyage.py` : quelle erreur ? Pourquoi la carte reste-t-elle publique ?
3. `A2A_MCP_PROFILE=classic python run_demo.py` : tous les appels MCP passent par le serveur 1.x.
4. Changez une ville dans `init_mysql.sql`, réimportez la base, puis relancez : que faut-il changer dans les agents ?
5. Ajoutez un agent Météo (nouveau port, nouvelle skill) et ajoutez-le à la liste blanche.
6. Annulez une tâche en attente avec `CancelTask` (exercice curl n° 9).

## 9. Dépannage

| Symptôme | Cause / solution |
|---|---|
| `Can't connect to MySQL server on '127.0.0.1:3306'` | Démarrez MySQL dans XAMPP et exécutez `init_mysql.sql` |
| `Python introuvable : …\.venv1…` | Lancez `setup.bat` dans `mcp-scenario` d'abord |
| `Address already in use` | Ports 9101/9102 pris : arrêtez l'ancien agent ou changez `PORT_VOLS`/`PORT_HOTELS` **et** les URL |
| `ModuleNotFoundError: httpx` | Utilisez le `.venv` de `a2a-scenario` (créé par `setup.bat`) |
| `401 non autorisé` | Jeton incorrect (`A2A_TOKEN_VOLS` / `A2A_TOKEN_HOTELS`) |
| `Réservation … montant confirmé … différent` | L'assistant doit envoyer `montant_confirme_eur` (déjà corrigé dans `assistant_voyage.py`) |
| Caractères bizarres | Utilisez Windows Terminal ou `chcp 65001` |

## 10. Limites

- `a2a_mini.py` est **pédagogique** (spécification A2A 1.0.x simplifiée), pas le SDK officiel.
- Les agents n'embarquent pas de LLM : leur logique est déterministe (regex).
- Les tâches A2A restent en mémoire ; les jetons sont des jetons de démonstration.
- Ne pas exposer ces serveurs sur Internet.
