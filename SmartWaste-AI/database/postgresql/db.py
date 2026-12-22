"""Accès PostgreSQL partagé (chargement, tests, backend).

Configuration SANS secret dans le code : variables d'environnement (voir .env.example) :
    DATABASE_URL=postgresql://user:motdepasse@localhost:5432/smartwaste
ou bien POSTGRES_HOST / POSTGRES_PORT / POSTGRES_DB / POSTGRES_USER / POSTGRES_PASSWORD.

Toutes les requêtes utilisent des PARAMÈTRES (%s / %(nom)s) : jamais de concaténation de
chaînes avec des données externes (protection contre l'injection SQL, exigence §7.4).

Utilisation depuis le backend :
    from database.postgresql.db import connect, register_detections
    with connect() as conn:
        n_det, n_alerts = register_detections(conn, media_id=12, model_version_id=1, batch_id=5,
                                              event_id="evt-12-0", detections=[{"class": "plastic", "confidence": 0.93}])
"""
from __future__ import annotations

import os
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

try:  # .env facultatif
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
except ImportError:  # pragma: no cover
    pass

SQL_DIR = Path(__file__).resolve().parent


def dsn() -> str:
    url = os.getenv("DATABASE_URL")
    if url:
        return url
    return psycopg.conninfo.make_conninfo(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        dbname=os.getenv("POSTGRES_DB", "smartwaste"),
        user=os.getenv("POSTGRES_USER", "postgres"),
        password=os.getenv("POSTGRES_PASSWORD", ""),
    )


def connect(**kwargs) -> psycopg.Connection:
    """Connexion psycopg 3. Utiliser en `with` : COMMIT à la sortie normale, ROLLBACK sur exception."""
    return psycopg.connect(dsn(), **kwargs)


def run_script(conn: psycopg.Connection, filename: str) -> None:
    """Exécute un fichier .sql du dossier (schéma, index, fonctions). Fichiers de confiance uniquement."""
    conn.execute((SQL_DIR / filename).read_text(encoding="utf-8"))


def register_detections(conn: psycopg.Connection, media_id: int, model_version_id: int, batch_id: int | None,
                        event_id: str, detections: list[dict], frame_index: int = 0,
                        alert_threshold: float = 0.80, quantity_threshold: int | None = None) -> tuple[int, int]:
    """Enregistre détections + alertes + compteur du média en UNE transaction (fonction SQL).

    detections : [{"class": "plastic", "confidence": 0.93, "rank": 1 (facultatif)}, ...]
    Retourne (nb_détections de l'événement, nb_alertes de l'événement).
    Lève psycopg.errors.* en cas d'erreur : rien n'est alors enregistré (le `with connect()`
    de l'appelant annule la transaction).
    """
    row = conn.execute(
        # casts explicites : psycopg 3 envoie les petits entiers en smallint, ce qui empêcherait de retrouver la fonction
        "SELECT * FROM register_media_detections(%s::integer, %s::integer, %s::bigint, %s::text, %s::jsonb, "
        "%s::integer, %s::numeric, %s::integer)",
        (media_id, model_version_id, batch_id, event_id, Jsonb(detections), frame_index,
         alert_threshold, quantity_threshold),
    ).fetchone()
    return int(row[0]), int(row[1])


def detections_by_class(conn: psycopg.Connection, label: str, limit: int = 100) -> list[tuple]:
    """Exemple de lecture PARAMÉTRÉE : une entrée malformée (ex. « '; DROP TABLE detection; -- »)
    est traitée comme une simple valeur et ne renvoie aucune ligne."""
    return conn.execute(
        """SELECT d.detection_id, d.media_id, d.confidence
           FROM detection d JOIN waste_class wc ON wc.class_id = d.class_id
           WHERE wc.label = %s ORDER BY d.detection_id LIMIT %s""",
        (label, limit),
    ).fetchall()


def set_alert_status(conn: psycopg.Connection, alert_id: int, statut: str) -> bool:
    """Change le statut d'une alerte (le CHECK SQL refuse toute valeur hors domaine)."""
    cur = conn.execute(
        "UPDATE alert SET statut = %s, reviewed_at = now() WHERE alert_id = %s",
        (statut, alert_id),
    )
    return cur.rowcount == 1
