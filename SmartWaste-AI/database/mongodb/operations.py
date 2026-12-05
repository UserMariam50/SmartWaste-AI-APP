"""Operations MongoDB N1 a N7 et migration schema_version 1 -> 2 (CDC Sections 8.3 & 8.4)."""
from datetime import datetime, timezone

from pymongo.errors import DuplicateKeyError


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ===== N1 - Insertion idempotente d'un evenement (upsert par event_id) =====
def n1_upsert_event(db, doc: dict) -> str:
    """Insere l'evenement avec _id = event_id si absent. Retourne 'inserted' ou 'duplicate'."""
    payload = dict(doc)
    event_id = payload["event_id"]
    payload["_id"] = event_id
    payload.setdefault("deleted", False)
    payload.setdefault("schema_version", 2)
    try:
        res = db.frame_events.update_one(
            {"_id": event_id},
            {"$setOnInsert": payload},
            upsert=True,
        )
        return "inserted" if res.upserted_id is not None else "duplicate"
    except DuplicateKeyError:
        return "duplicate"


# ===== N2 - Lecture filtree par media, classe ou seuil de confiance =====
def build_event_filter(
    class_name: str | None = None,
    min_confidence: float | None = None,
    media_id: str | None = None,
    model_version: str | None = None,
    batch_id: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    alert_only: bool | None = None,
    include_deleted: bool = False,
) -> dict:
    q: dict = {} if include_deleted else {"deleted": {"$ne": True}}
    if class_name or min_confidence is not None:
        cond: dict = {}
        if class_name:
            cond["class"] = class_name
        if min_confidence is not None:
            cond["confidence"] = {"$gte": min_confidence}
        q["detections"] = {"$elemMatch": cond}
    if media_id:
        q["media_id"] = media_id
    if model_version:
        q["model_version"] = model_version
    if batch_id:
        q["batch_id"] = batch_id
    if date_from or date_to:
        r: dict = {}
        if date_from:
            r["$gte"] = date_from
        if date_to:
            r["$lte"] = date_to
        q["processed_at"] = r
    if alert_only is not None:
        q["alert_sent"] = alert_only
    return q


def n2_find_events(
    db,
    query: dict | None = None,
    skip: int = 0,
    limit: int = 50,
    sort_desc: bool = True,
) -> dict:
    q = query if query is not None else {"deleted": {"$ne": True}}
    cursor = (
        db.frame_events.find(q, {"_id": 0})
        .sort("processed_at", -1 if sort_desc else 1)
        .skip(skip)
        .limit(limit)
    )
    return {
        "total": db.frame_events.count_documents(q),
        "skip": skip,
        "limit": limit,
        "items": list(cursor),
    }


# ===== N3 - Ajout d'une correction ou d'une revue humaine sur un evenement =====
def n3_add_review(
    db,
    event_id: str,
    reviewer: str,
    status: str = "validated",
    comment: str | None = None,
    corrected_class: str | None = None,
) -> dict | None:
    review_doc = {
        "reviewer": reviewer,
        "status": status,
        "comment": comment,
        "corrected_class": corrected_class,
        "reviewed_at": _utcnow(),
    }
    res = db.frame_events.update_one(
        {"event_id": event_id, "deleted": {"$ne": True}},
        {"$set": {"review": review_doc}},
    )
    if res.matched_count == 0:
        return None
    return db.frame_events.find_one({"event_id": event_id}, {"_id": 0})


# ===== N4 - Suppression logique, ou physique sur un jeu de test isole =====
def n4_delete_event(db, event_id: str, soft: bool = True, deleted_by: str = "system") -> dict:
    if soft:
        res = db.frame_events.update_one(
            {"event_id": event_id, "deleted": {"$ne": True}},
            {"$set": {"deleted": True, "deleted_at": _utcnow(), "deleted_by": deleted_by}},
        )
        if res.matched_count == 0:
            return {"found": False, "mode": "soft", "deleted": event_id, "alerts_removed": 0}
        return {"found": True, "mode": "soft", "deleted": event_id, "alerts_removed": 0}

    res = db.frame_events.delete_one({"event_id": event_id})
    if res.deleted_count == 0:
        return {"found": False, "mode": "physical", "deleted": event_id, "alerts_removed": 0}
    removed = db.alerts.delete_many({"event_id": event_id}).deleted_count
    return {"found": True, "mode": "physical", "deleted": event_id, "alerts_removed": removed}


# ===== N7 - Evenements contenant au moins une detection de confiance >= 0.8 ($elemMatch) =====
def n7_high_confidence_events(db, threshold: float = 0.8, limit: int = 50) -> list[dict]:
    q = {
        "deleted": {"$ne": True},
        "detections": {"$elemMatch": {"confidence": {"$gte": threshold}}},
    }
    return list(
        db.frame_events.find(q, {"_id": 0})
        .sort("processed_at", -1)
        .limit(limit)
    )


# ===== Evolution de structure : migration schema_version 1 -> 2 (CDC Section 8.4) =====
def migrate_schema_v1_to_v2(db) -> dict:
    """Met a niveau les anciens documents (v1 ou sans version) vers schema_version=2."""
    events_updated = 0
    legacy_events = list(
        db.frame_events.find({"$or": [{"schema_version": {"$exists": False}}, {"schema_version": 1}]})
    )
    for ev in legacy_events:
        alert_val = ev.get("alert_sent", ev.get("alert_triggered", False))
        db.frame_events.update_one(
            {"_id": ev["_id"]},
            {
                "$set": {
                    "schema_version": 2,
                    "batch_id": ev.get("batch_id", "BATCH_MIGRATED_V1"),
                    "media_type": ev.get("media_type", "image"),
                    "frame_index": ev.get("frame_index", 0),
                    "alert_sent": bool(alert_val),
                    "alert_triggered": bool(alert_val),
                    "deleted": ev.get("deleted", False),
                }
            },
        )
        events_updated += 1

    ann_updated = 0
    legacy_ann = list(
        db.annotations.find({"$or": [{"schema_version": {"$exists": False}}, {"schema_version": 1}]})
    )
    for ann in legacy_ann:
        db.annotations.update_one(
            {"_id": ann["_id"]},
            {
                "$set": {
                    "schema_version": 2,
                    "split": ann.get("split", "train"),
                    "source_group": ann.get("source_group", "default"),
                }
            },
        )
        ann_updated += 1

    return {"frame_events_migrated": events_updated, "annotations_migrated": ann_updated, "target_version": 2}
