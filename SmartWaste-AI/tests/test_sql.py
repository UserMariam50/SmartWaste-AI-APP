"""Tests PostgreSQL : contraintes (T02), transaction (T03), catalogue Q1-Q8, index, sécurité, idempotence.

Lancer :  TEST_DATABASE_URL=postgresql://postgres@localhost:5432/postgres pytest tests/test_sql.py -v
Les tests sont ignorés (skip) si PostgreSQL n'est pas joignable.
"""
from __future__ import annotations

import re
from decimal import Decimal
from pathlib import Path

import psycopg
import pytest
from psycopg import errors

from database.postgresql import load_data
from database.postgresql.db import detections_by_class, register_detections, set_alert_status

PG_DIR = Path(__file__).resolve().parents[1] / "database" / "postgresql"


def run_query(conn, name: str):
    """Exécute la requête « -- @Qn » du fichier queries.sql."""
    text = (PG_DIR / "queries.sql").read_text(encoding="utf-8")
    blocks = re.split(r"^-- @(Q\d+)\s*$", text, flags=re.M)
    sql = dict(zip(blocks[1::2], blocks[2::2]))[name]
    return conn.execute(sql).fetchall()


def counts(conn):
    return conn.execute("SELECT (SELECT COUNT(*) FROM detection), (SELECT COUNT(*) FROM alert), "
                        "(SELECT COALESCE(SUM(nb_detections),0) FROM media)").fetchone()


# ----------------------------------------------------------------------------- structure
def test_tables_and_reference_data(conn):
    names = {r[0] for r in conn.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = current_schema()")}
    assert {"waste_class", "media", "model_version", "import_batch", "detection", "alert", "eval_result"} <= names
    assert conn.execute("SELECT label FROM waste_class ORDER BY class_id").fetchall() == \
        [("plastic",), ("glass",), ("metal",), ("paper",), ("other",)]


def test_schema_is_rerunnable(conn):
    conn.execute((PG_DIR / "schema.sql").read_text(encoding="utf-8"))   # 2e exécution : aucune erreur
    assert conn.execute("SELECT COUNT(*) FROM waste_class").fetchone()[0] == 5


def test_at_least_two_indexes(conn):
    idx = {r[0] for r in conn.execute("SELECT indexname FROM pg_indexes WHERE schemaname = current_schema()")}
    assert {"idx_detection_media_id", "idx_alert_statut"} <= idx


# ----------------------------------------------------------------------------- T02 : contraintes
@pytest.mark.parametrize("sql, exc", [
    ("INSERT INTO waste_class VALUES (9, 'carton')", errors.CheckViolation),                       # domaine fermé
    ("INSERT INTO media (file_name, split) VALUES ('x.jpg', 'validation')", errors.CheckViolation),
    ("INSERT INTO media (file_name, width) VALUES ('x.jpg', 0)", errors.CheckViolation),
    ("INSERT INTO import_batch (source_name, statut) VALUES ('s', 'recu_ok')", errors.CheckViolation),
    ("INSERT INTO media (file_name) VALUES ('a.jpg'), ('a.jpg')", errors.UniqueViolation),           # nom unique
    ("INSERT INTO model_version (version) VALUES ('v'), ('v')", errors.UniqueViolation),             # version unique
])
def test_reference_constraints(conn, sql, exc):
    with pytest.raises(exc):
        conn.execute(sql)
    conn.rollback()


@pytest.mark.parametrize("confidence, exc", [(1.5, errors.CheckViolation), (-0.1, errors.CheckViolation)])
def test_confidence_between_0_and_1(loaded, confidence, exc):
    with pytest.raises(exc):
        loaded.execute("INSERT INTO detection (event_id, rang, media_id, class_id, model_version_id, confidence) "
                       "VALUES ('z', 1, 1, 0, 1, %s)", (confidence,))
    loaded.rollback()


def test_foreign_keys_and_event_rank_uniqueness(loaded):
    with pytest.raises(errors.ForeignKeyViolation):                     # média inexistant
        loaded.execute("INSERT INTO detection (event_id, rang, media_id, class_id, model_version_id, confidence) "
                       "VALUES ('z', 1, 999, 0, 1, 0.5)")
    loaded.rollback()
    with pytest.raises(errors.UniqueViolation):                         # (event_id, rang) déjà présent
        loaded.execute("INSERT INTO detection (event_id, rang, media_id, class_id, model_version_id, confidence) "
                       "VALUES ('evt-1', 1, 1, 0, 1, 0.5)")
    loaded.rollback()


def test_alert_status_domain(loaded):
    aid = loaded.execute("SELECT alert_id FROM alert LIMIT 1").fetchone()[0]
    assert set_alert_status(loaded, aid, "acquittee")
    with pytest.raises(errors.CheckViolation):
        set_alert_status(loaded, aid, "hacked")
    loaded.rollback()


# ----------------------------------------------------------------------------- T03 : transaction
def test_transaction_rolls_back_on_error(loaded):
    before = counts(loaded)
    bad = [{"class": "plastic", "confidence": 0.95}, {"class": "metal", "confidence": 1.5}]   # 2e élément invalide
    with pytest.raises(errors.CheckViolation):
        register_detections(loaded, 6, 1, 1, "evt-bad", bad)
    loaded.rollback()
    assert counts(loaded) == before, "la base doit rester inchangée après l'erreur"


@pytest.mark.parametrize("media_id, payload, exc", [
    (6, [{"class": "plastic", "confidence": 0.9}, {"class": "carton", "confidence": 0.5}], errors.NotNullViolation),
    (999, [{"class": "plastic", "confidence": 0.9}], errors.ForeignKeyViolation),
    (999, [], errors.ForeignKeyViolation),
])
def test_transaction_other_errors_leave_db_unchanged(loaded, media_id, payload, exc):
    before = counts(loaded)
    with pytest.raises(exc):
        register_detections(loaded, media_id, 1, 1, "evt-err", payload)
    loaded.rollback()
    assert counts(loaded) == before


def test_transaction_creates_detections_alerts_and_counter(loaded):
    n_det, n_alert = register_detections(loaded, 6, 1, 1, "evt-6",
                                         [{"class": "plastic", "confidence": 0.93}, {"class": "metal", "confidence": 0.5}])
    loaded.commit()
    assert (n_det, n_alert) == (2, 1)
    assert loaded.execute("SELECT nb_detections FROM media WHERE media_id = 6").fetchone()[0] == 2
    assert loaded.execute("SELECT alert_sent FROM detection WHERE event_id = 'evt-6' ORDER BY rang").fetchall() == [(True,), (False,)]


def test_transaction_is_idempotent(loaded):
    payload = [{"class": "plastic", "confidence": 0.93}, {"class": "metal", "confidence": 0.5}]
    register_detections(loaded, 6, 1, 1, "evt-6", payload)
    once = counts(loaded)
    register_detections(loaded, 6, 1, 1, "evt-6", payload)      # même événement rejoué
    assert counts(loaded) == once


def test_quantity_alert(loaded):
    payload = [{"class": "metal", "confidence": 0.4}] * 3
    register_detections(loaded, 6, 1, 1, "evt-q", payload, quantity_threshold=2)
    assert loaded.execute("SELECT COUNT(*) FROM alert WHERE alert_type = 'quantity'").fetchone()[0] == 1


# ----------------------------------------------------------------------------- catalogue Q1-Q8
def test_q1_detections_and_alerts_per_batch(loaded):
    assert run_query(loaded, "Q1") == [(1, "lot-A", "persiste", 5, 2), (2, "lot-B", "persiste", 6, 2), (3, "lot-C", "recu", 0, 0)]


def test_q2_per_class_and_model(loaded):
    rows = [(v, c, n) for v, c, n, _ in run_query(loaded, "Q2")]
    assert rows == [("v_nano", "plastic", 4), ("v_nano", "metal", 1), ("v_nano", "paper", 1),
                    ("v_small", "plastic", 2), ("v_small", "glass", 1), ("v_small", "metal", 1), ("v_small", "other", 1)]


def test_q3_top_media(loaded):
    assert [(m, n) for m, _, n in run_query(loaded, "Q3")] == [(3, 4), (1, 3), (2, 2), (4, 1), (5, 1)]


def test_q4_unacknowledged_alerts(loaded):
    rows = run_query(loaded, "Q4")
    assert [(r[3], r[5], r[6]) for r in rows] == [(3, "plastic", Decimal("0.9200")), (3, "plastic", Decimal("0.8100"))]


def test_q5_confidence_buckets(loaded):
    assert [(t, n) for t, _, n in run_query(loaded, "Q5")] == [(3, 1), (4, 1), (5, 1), (6, 1), (7, 1), (8, 3), (9, 3)]


def test_q6_media_without_detection(loaded):
    assert [r[0] for r in run_query(loaded, "Q6")] == [6]


def test_q7_class_share(loaded):
    got = {c: (n, p) for c, n, p in run_query(loaded, "Q7")}
    assert got == {"plastic": (6, Decimal("54.55")), "glass": (1, Decimal("9.09")), "metal": (2, Decimal("18.18")),
                   "paper": (1, Decimal("9.09")), "other": (1, Decimal("9.09"))}
    assert abs(sum(p for _, p in got.values()) - 100) < Decimal("0.05")   # les parts font ~100 % (arrondis)


def test_q8_false_alert_rate(loaded):
    assert run_query(loaded, "Q8") == [("v_nano", 2, 1, 2, Decimal("50.00")), ("v_small", 2, 0, 0, Decimal("0.00"))]


def test_queries_work_on_empty_database(conn):
    for q in ("Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7", "Q8"):
        run_query(conn, q)          # aucune erreur (division par zéro, etc.)
    assert all(n == 0 for _, n, _ in run_query(conn, "Q7"))


# ----------------------------------------------------------------------------- sécurité
def test_malformed_input_is_inert(loaded):
    evil = "plastic'; DROP TABLE detection; --"
    assert detections_by_class(loaded, evil) == []
    assert loaded.execute("SELECT COUNT(*) FROM detection").fetchone()[0] == 11
    with pytest.raises(Exception):  # une entrée mal typée est refusée, pas interprétée
        register_detections(loaded, "6; DROP TABLE media", 1, 1, "e", [])
    loaded.rollback()


# ----------------------------------------------------------------------------- chargement des données
def test_load_media_is_idempotent(conn, tmp_path, monkeypatch):
    (tmp_path / "split_manifest.csv").write_text(
        "media_id,file_name,yolo_name,width,height,split,source_group,n_annotations,url\n"
        "10,batch_1/a.jpg,batch_1_a,640,480,train,batch_1,2,http://x/a\n"
        "11,batch_2/b.jpg,batch_2_b,480,640,val,batch_2,1,\n", encoding="utf-8")
    monkeypatch.setattr(load_data, "PROCESSED_DIR", tmp_path)
    load_data.load_media(conn)
    load_data.load_media(conn)
    assert conn.execute("SELECT COUNT(*) FROM media").fetchone()[0] == 2
    assert conn.execute("SELECT COUNT(*) FROM import_batch WHERE source_name = 'TACO-initial-import'").fetchone()[0] == 1
    # la séquence a été recalée : un nouveau média reçoit un identifiant > 11
    new = conn.execute("INSERT INTO media (file_name) VALUES ('new.jpg') RETURNING media_id").fetchone()[0]
    assert new > 11
