"""Controleur Alertes (CDC Sections 7.2 & 11.2 : nouvelle, acquittee, faux_positif)."""
from fastapi import HTTPException

from ..nosql.schemas import AlertStatusUpdate
from ..timeutil import utcnow

_STATUS_ALIAS = {
    "open": "nouvelle",
    "acknowledged": "acquittée",
    "false_positive": "faux_positif",
}


def normalize_status(status: str | None) -> str | None:
    if status is None:
        return None
    return _STATUS_ALIAS.get(status, status)


def list_alerts(
    db,
    status: str | None = None,
    severity: str | None = None,
    rule: str | None = None,
    media_id: str | None = None,
    skip: int = 0,
    limit: int = 50,
) -> dict:
    norm_status = normalize_status(status)
    q = {
        k: v
        for k, v in {"status": norm_status, "severity": severity, "rule": rule, "media_id": media_id}.items()
        if v
    }
    return {
        "total": db.alerts.count_documents(q),
        "items": list(db.alerts.find(q, {"_id": 0}).sort("created_at", -1).skip(skip).limit(limit)),
    }


def update_alert_status(db, alert_id: str, body: AlertStatusUpdate) -> dict:
    now = utcnow()
    fields: dict = {
        "status": body.status,
        "updated_at": now,
        "reviewed_by": body.reviewed_by,
        "comment": body.comment,
    }
    if body.status == "acquittée":
        fields["acknowledged_at"] = now
    elif body.status == "nouvelle":
        fields["acknowledged_at"] = None

    res = db.alerts.update_one({"alert_id": alert_id}, {"$set": fields})
    if res.matched_count == 0:
        raise HTTPException(404, "Alerte introuvable")
    return db.alerts.find_one({"alert_id": alert_id}, {"_id": 0})


def acknowledge_alert(db, alert_id: str) -> dict:
    now = utcnow()
    res = db.alerts.update_one(
        {"alert_id": alert_id, "status": "nouvelle"},
        {"$set": {"status": "acquittée", "acknowledged_at": now, "updated_at": now}},
    )
    if res.matched_count == 0:
        raise HTTPException(404, "Alerte introuvable ou deja traitee")
    return {"alert_id": alert_id, "status": "acquittée"}


def acknowledge_all(db) -> dict:
    now = utcnow()
    res = db.alerts.update_many(
        {"status": "nouvelle"},
        {"$set": {"status": "acquittée", "acknowledged_at": now, "updated_at": now}},
    )
    return {"acknowledged": res.modified_count}
