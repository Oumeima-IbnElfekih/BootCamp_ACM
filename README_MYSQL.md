# Migration MySQL (XAMPP) - Agence Voyage Tunis

## 1. Prérequis
- XAMPP installé (MySQL/MariaDB démarré)
- Python 3.10+

## 2. Créer la base de données
1. Démarrer **Apache** et **MySQL** dans XAMPP Control Panel.
2. Ouvrir phpMyAdmin: http://localhost/phpmyadmin
3. Onglet **Importer** (ou SQL) -> importer/exécuter `init_mysql.sql`.
   - Le script crée la base `agence_voyage_tunis`, les tables, et insère les mêmes données de démonstration.

Alternative ligne de commande (MySQL XAMPP) :
```bat
cd "C:\Users\Oumeima\Downloads\ACM Programme\mcp-scenario-complet\mcp-scenario"
"C:\xampp\mysql\bin\mysql.exe" -u root < init_mysql.sql
```

## 3. Configurer la connexion
Par défaut (XAMPP standard) : host `127.0.0.1`, port `3306`, user `root`, mot de passe vide, DB `agence_voyage_tunis`.

Pour personnaliser, définir les variables d'environnement avant de lancer le serveur :
```bat
set MYSQL_HOST=127.0.0.1
set MYSQL_PORT=3306
set MYSQL_USER=root
set MYSQL_PASSWORD=
set MYSQL_DATABASE=agence_voyage_tunis
```
PowerShell :
```powershell
$env:MYSQL_HOST="127.0.0.1"
$env:MYSQL_PORT="3306"
$env:MYSQL_USER="root"
$env:MYSQL_PASSWORD=""
$env:MYSQL_DATABASE="agence_voyage_tunis"
```

## 4. Installer la dépendance MySQL
Dans l'environnement utilisé par le serveur :

SDK 1.x (.venv1) :
```bat
cd "C:\Users\Oumeima\Downloads\ACM Programme\mcp-scenario-complet\mcp-scenario"
.venv1\Scripts\pip install mysql-connector-python
```

SDK 2.x (.venv2) :
```bat
.venv2\Scripts\pip install mysql-connector-python
```

Ou réinstaller depuis les requirements :
```bat
.venv1\Scripts\pip install -r requirements-sdk1.txt
.venv2\Scripts\pip install -r requirements-sdk2.txt
```

## 5. Lancer les serveurs
SDK 1.x (Claude Desktop) :
```bat
.venv1\Scripts\python.exe voyage_server.py
```

SDK 2.x (MCP Inspector / nouveautés 2026) :
```bat
.venv2\Scripts\python.exe voyage_server_2026.py
```

MCP Inspector :
```bat
npx @modelcontextprotocol/inspector "C:\Users\Oumeima\Downloads\ACM Programme\mcp-scenario-complet\mcp-scenario\.venv2\Scripts\python.exe" "C:\Users\Oumeima\Downloads\ACM Programme\mcp-scenario-complet\mcp-scenario\voyage_server_2026.py"
```

## 6. Ce qui a changé
- `init_mysql.sql` : script SQL de création + données de démo (même scénario).
- `db.py` : couche d'accès MySQL (lecture/écriture), configurée par variables d'environnement.
- `voyage_server.py` et `voyage_server_2026.py` : plus de données en mémoire; lectures/écritures via MySQL.
- Réservations persistées dans la table `reservations`.
- Météo persistée dans `meteo` (outil `mettre_a_jour_meteo` fait un upsert).
- Les avis incluent toujours l'avis d'injection de prompt (démo sécurité).

## 7. Réinitialiser les données de démo
Ré-exécuter `init_mysql.sql` dans phpMyAdmin. Attention: cela supprime et recrée les tables/données.

## 8. Tables
- `villes(code, nom, pays, meilleure_saison)`
- `lieux(id, ville_code, nom, ordre)`
- `vols(id, depart, arrivee, compagnie, prix_eur, duree_min)`
- `hotels(id, ville_code, nom, prix_nuit_eur, etoiles)`
- `avis(id, hotel_id, contenu, ordre)`
- `meteo(ville_code, texte)`
- `reservations(id, cle, vol_id, hotel_id, nuits, voyageurs, total_eur, siege, created_at)`
