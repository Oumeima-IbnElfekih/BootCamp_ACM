"""Accès MySQL (XAMPP) pour le scénario Agence Voyage Tunis.

Configuration via variables d'environnement (valeurs par défaut XAMPP) :
  MYSQL_HOST=127.0.0.1
  MYSQL_PORT=3306
  MYSQL_USER=root
  MYSQL_PASSWORD=
  MYSQL_DATABASE=agence_voyage_tunis
"""
from __future__ import annotations

import os
from contextlib import contextmanager

import mysql.connector


def db_config() -> dict:
    return {
        "host": os.environ.get("MYSQL_HOST", "127.0.0.1"),
        "port": int(os.environ.get("MYSQL_PORT", "3306")),
        "user": os.environ.get("MYSQL_USER", "root"),
        "password": os.environ.get("MYSQL_PASSWORD", ""),
        "database": os.environ.get("MYSQL_DATABASE", "agence_voyage_tunis"),
        "charset": "utf8mb4",
        "use_unicode": True,
    }


def get_connection():
    return mysql.connector.connect(**db_config())


@contextmanager
def db_cursor(dictionary: bool = True):
    conn = get_connection()
    cur = conn.cursor(dictionary=dictionary)
    try:
        yield conn, cur
        conn.commit()
    finally:
        cur.close()
        conn.close()


# ------------------------- Lectures communes -------------------------

def get_villes() -> dict:
    with db_cursor() as (_, cur):
        cur.execute("SELECT code, nom, pays, meilleure_saison FROM villes")
        villes = cur.fetchall()
        cur.execute("SELECT ville_code, nom FROM lieux ORDER BY ville_code, ordre, id")
        lieux = cur.fetchall()
    lieux_by_ville: dict[str, list[str]] = {}
    for l in lieux:
        lieux_by_ville.setdefault(l["ville_code"], []).append(l["nom"])
    return {
        v["code"]: {
            "pays": v["pays"],
            "meilleure_saison": v["meilleure_saison"],
            "a_voir": lieux_by_ville.get(v["code"], []),
        }
        for v in villes
    }


def get_ville(code: str) -> dict | None:
    code = code.strip().lower()
    with db_cursor() as (_, cur):
        cur.execute("SELECT code, nom, pays, meilleure_saison FROM villes WHERE code=%s", (code,))
        v = cur.fetchone()
        if not v:
            return None
        cur.execute("SELECT nom FROM lieux WHERE ville_code=%s ORDER BY ordre, id", (code,))
        lieux = [r["nom"] for r in cur.fetchall()]
    return {"code": v["code"], "nom": v["nom"], "pays": v["pays"], "meilleure_saison": v["meilleure_saison"], "a_voir": lieux}


def get_vols(depart: str, arrivee: str) -> list[dict]:
    with db_cursor() as (_, cur):
        cur.execute(
            """SELECT id, depart, arrivee, compagnie, prix_eur, duree_min
               FROM vols WHERE depart=%s AND arrivee=%s ORDER BY prix_eur ASC""",
            (depart, arrivee),
        )
        return cur.fetchall()


def get_vol(vol_id: str) -> dict | None:
    with db_cursor() as (_, cur):
        cur.execute("SELECT id, depart, arrivee, compagnie, prix_eur, duree_min FROM vols WHERE id=%s", (vol_id,))
        return cur.fetchone()


def get_vols_by_arrivee(arrivee: str) -> list[dict]:
    with db_cursor() as (_, cur):
        cur.execute(
            "SELECT id, compagnie, prix_eur FROM vols WHERE arrivee=%s ORDER BY prix_eur ASC",
            (arrivee,),
        )
        return cur.fetchall()


def get_hotels(ville: str, budget_max: int) -> list[dict]:
    with db_cursor() as (_, cur):
        cur.execute(
            """SELECT id, nom, prix_nuit_eur, etoiles
               FROM hotels WHERE ville_code=%s AND prix_nuit_eur <= %s ORDER BY prix_nuit_eur ASC""",
            (ville, budget_max),
        )
        return cur.fetchall()


def get_hotel(hotel_id: str) -> dict | None:
    with db_cursor() as (_, cur):
        cur.execute("SELECT id, ville_code, nom, prix_nuit_eur, etoiles FROM hotels WHERE id=%s", (hotel_id,))
        return cur.fetchone()


def get_avis(hotel_id: str) -> list[str] | None:
    with db_cursor() as (_, cur):
        cur.execute("SELECT id FROM hotels WHERE id=%s", (hotel_id,))
        if not cur.fetchone():
            return None
        cur.execute("SELECT contenu FROM avis WHERE hotel_id=%s ORDER BY ordre, id", (hotel_id,))
        return [r["contenu"] for r in cur.fetchall()]


def get_meteo(ville: str) -> str:
    with db_cursor() as (_, cur):
        cur.execute("SELECT texte FROM meteo WHERE ville_code=%s", (ville.lower(),))
        row = cur.fetchone()
        return row["texte"] if row else "Inconnue"


def upsert_meteo(ville: str, texte: str) -> None:
    with db_cursor() as (_, cur):
        cur.execute(
            """INSERT INTO meteo (ville_code, texte) VALUES (%s, %s)
               ON DUPLICATE KEY UPDATE texte=VALUES(texte)""",
            (ville.lower(), texte),
        )


# ------------------------- Réservations -------------------------

def get_reservation_by_cle(cle: str) -> dict | None:
    with db_cursor() as (_, cur):
        cur.execute("SELECT * FROM reservations WHERE cle=%s", (cle,))
        return cur.fetchone()


def insert_reservation(res: dict) -> str:
    valeurs = {k: None for k in ("date_depart", "date_retour", "date_checkin", "date_checkout")}
    valeurs.update(res)
    with db_cursor() as (_, cur):
        cur.execute(
            """INSERT INTO reservations (id, cle, vol_id, hotel_id, nuits, voyageurs, total_eur, siege,
                                          date_depart, date_retour, date_checkin, date_checkout)
               VALUES (%(id)s, %(cle)s, %(vol_id)s, %(hotel_id)s, %(nuits)s, %(voyageurs)s, %(total_eur)s, %(siege)s,
                       %(date_depart)s, %(date_retour)s, %(date_checkin)s, %(date_checkout)s)""",
            valeurs,
        )
    return res["id"]


def get_reservation(rid: str) -> dict | None:
    with db_cursor() as (_, cur):
        cur.execute("SELECT * FROM reservations WHERE id=%s", (rid,))
        return cur.fetchone()


def list_reservations() -> list[dict]:
    with db_cursor() as (_, cur):
        cur.execute(
            """SELECT id, vol_id, hotel_id, nuits, voyageurs, total_eur, siege,
                      date_depart, date_retour, date_checkin, date_checkout, created_at
               FROM reservations ORDER BY created_at ASC, id ASC"""
        )
        return cur.fetchall()
