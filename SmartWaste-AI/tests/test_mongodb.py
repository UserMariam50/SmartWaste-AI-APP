"""Tests NoSQL MongoDB : collections, index, N1-N7, alertes CDC, migration v1->v2, sauvegarde."""
from datetime import datetime

from conftest import det, make_event

from backend.services import alert_service, backup_service, ingest_service, stats_service
from database.mongodb.operations import (
    migrate_schema_v1_to_v2,
    n3_add_review,
    n4_delete_event,
    n7_high_confidence_events,
)


def test_collections_et_index(db):
    assert db.name == "smartwaste_db"
    names = set(db.list_collection_names())
    assert {"annotations", "frame_events", "alerts", "processing_logs", "quarantine"} <= names
    idx = db.frame_events.index_information()
    assert "uniq_event_id" in idx
    assert "idx_media_frame" in idx


def test_import_valide_n1_et_doublons(db):
    ev_no_alert = make_event("EVT_OK", detections=[det(1, "paper", 0.72)])
    r = ingest_service.ingest_event(db, ev_no_alert)
    assert r["status"] == "inserted"
    doc = db.frame_events.find_one({"event_id": "EVT_OK"})
    assert doc["_id"] == "EVT_OK"
    assert doc["detection_count"] == 1
    assert doc["alert_sent"] is False
    assert doc["schema_version"] == 2

    # N1 idempotence : meme event_id ignore
    assert ingest_service.ingest_event(db, ev_no_alert)["status"] == "duplicate"
    assert db.frame_events.count_documents({}) == 1


def test_reprise_apres_erreur_quarantaine(db):
    bad = make_event("EVT_BAD", detections=[det(1, cls="banana")])
    r = ingest_service.ingest_event(db, bad)
    assert r["status"] == "quarantined"
    assert db.frame_events.count_documents({}) == 0
    assert db.quarantine.count_documents({"status": "pending"}) == 1

    qid = str(db.quarantine.find_one()["_id"])
    again = ingest_service.retry_quarantine(db, qid)
    assert again["status"] == "quarantined"
    assert db.quarantine.count_documents({}) == 1

    db.quarantine.update_one({"_id": db.quarantine.find_one()["_id"]}, {"$set": {"payload.detections.0.class": "plastic"}})
    ok = ingest_service.retry_quarantine(db, qid)
    assert ok["status"] == "inserted"
    assert db.quarantine.find_one()["status"] == "retried"


def test_import_en_masse(db):
    res = ingest_service.ingest_many(db, [make_event("E1"), make_event("E1"), make_event("E2"), {"event_id": "E3"}])
    assert res == {"inserted": 2, "duplicate": 1, "quarantined": 1, "total": 4}


def test_regles_alertes_cdc(db):
    # R1 : plastic >= 0.80 sur image -> TARGET_CLASS_CONFIDENCE
    ev_plastic = make_event("E_PLASTIC", detections=[det(1, "plastic", 0.88)])
    rules_plastic = [a["rule"] for a in alert_service.evaluate(ev_plastic, db=db)]
    assert rules_plastic == ["TARGET_CLASS_CONFIDENCE"]

    # R2 : haute densite >= 5
    ev_dense = make_event("E_DENSE", detections=[det(i, "paper", 0.65) for i in range(5)])
    assert [a["rule"] for a in alert_service.evaluate(ev_dense, db=db)] == ["HIGH_DENSITY"]

    # R4 : confiance faible < 0.40
    ev_low = make_event("E_LOW", detections=[det(1, "paper", 0.2)])
    assert [a["rule"] for a in alert_service.evaluate(ev_low, db=db)] == ["LOW_CONFIDENCE"]

    # Aucune alerte pour paper 0.70
    assert alert_service.evaluate(make_event("E_NONE", detections=[det(1, "paper", 0.70)]), db=db) == []


def test_persistance_video_et_antidoublon(db):
    # Video : 3 trames consecutives avec plastic >= 0.80 -> 1 seule alerte VIDEO_PERSISTENCE a la trame 2
    for idx in range(4):
        res = ingest_service.ingest_event(
            db,
            make_event(
                f"VID_F{idx}",
                media_id="VID_001",
                media_type="video",
                frame_index=idx,
                detections=[det(1, "plastic", 0.91)],
            ),
        )
        if idx < 2:
            assert res["alerts"] == []
        elif idx == 2:
            assert res["alerts"] == ["VIDEO_PERSISTENCE"]
        else:
            # Trame 3 : anti-doublon -> pas de seconde alerte ouverte
            assert res["alerts"] == []

    assert db.alerts.count_documents({"media_id": "VID_001", "rule": "VIDEO_PERSISTENCE", "status": "nouvelle"}) == 1


def test_operations_n3_n4_n5_n6_n7(db):
    ingest_service.ingest_event(
        db,
        make_event("E1", detections=[det(1, "plastic", 0.85), det(2, "paper", 0.6)], processed_at="2026-11-18T08:00:00"),
    )
    ingest_service.ingest_event(
        db,
        make_event("E2", "IMG_2", [det(1, "plastic", 0.95)], processed_at="2026-11-19T08:00:00"),
    )

    # N3 : revue humaine
    rev = n3_add_review(db, "E1", reviewer="mariem", status="validated", comment="OK")
    assert rev["review"]["reviewer"] == "mariem"

    # N7 : $elemMatch >= 0.8
    hi = n7_high_confidence_events(db, threshold=0.8)
    assert len(hi) == 2

    # N5 : $unwind + $group par classe et model_version
    n5 = {r["class"]: r for r in stats_service.n5_by_class_and_model(db)}
    assert n5["plastic"]["count"] == 2 and n5["plastic"]["model_version"] == "YOLO_v1"

    # N6 : histogramme confiance ($bucket)
    n6 = stats_service.n6_confidence_bucket(db)
    assert sum(b["count"] for b in n6) == 3

    # N4 : suppression logique exclut des stats sans detruire le document
    dres = n4_delete_event(db, "E2", soft=True, deleted_by="mariem")
    assert dres["found"] is True and dres["mode"] == "soft"
    assert stats_service.summary(db)["events"] == 1
    assert db.frame_events.count_documents({"event_id": "E2", "deleted": True}) == 1


def test_migration_schema_v1_to_v2(db):
    db.frame_events.insert_one({
        "_id": "LEGACY_1",
        "event_id": "LEGACY_1",
        "media_id": "IMG_OLD",
        "model_version": "YOLO_v0",
        "processed_at": datetime(2026, 10, 1, 10, 0),
        "detections": [],
        "detection_count": 0,
        "alert_triggered": False,
        "ingested_at": datetime(2026, 10, 1, 10, 0),
        "schema_version": 1,
    })
    res = migrate_schema_v1_to_v2(db)
    assert res["frame_events_migrated"] == 1
    migrated = db.frame_events.find_one({"event_id": "LEGACY_1"})
    assert migrated["schema_version"] == 2 and migrated["frame_index"] == 0 and migrated["alert_sent"] is False


def test_sauvegarde_restauration(db, tmp_path):
    ingest_service.ingest_event(db, make_event("E1"))
    info = backup_service.backup(db, str(tmp_path))
    assert info["counts"]["frame_events"] == 1
    db.frame_events.delete_many({})
    backup_service.restore(db, info["path"])
    assert db.frame_events.count_documents({"event_id": "E1"}) == 1
