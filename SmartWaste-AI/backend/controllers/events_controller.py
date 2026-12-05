"""Controleur Evenements (NoSQL frame_events - operations N1 a N4 et N7)."""
from datetime import datetime

from fastapi import HTTPException

from ..nosql.schemas import ReviewPayload
from ..services import ingest_service, query_service


def create_event(db, payload: dict) -> dict:
    result = ingest_service.ingest_event(db, payload)
    if result["status"] == "quarantined":
        raise HTTPException(status_code=422, detail=result)
    return result


def create_events_bulk(db, payloads: list[dict]) -> dict:
    return ingest_service.ingest_many(db, payloads)


def list_events(
    db,
    class_name: str | None = None,
    min_confidence: float | None = None,
    media_id: str | None = None,
    model_version: str | None = None,
    batch_id: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    alert_only: bool | None = None,
    include_deleted: bool = False,
    skip: int = 0,
    limit: int = 50,
    order: str = "desc",
) -> dict:
    q = query_service.build_event_query(
        class_name=class_name,
        min_confidence=min_confidence,
        media_id=media_id,
        model_version=model_version,
        batch_id=batch_id,
        date_from=date_from,
        date_to=date_to,
        alert_only=alert_only,
        include_deleted=include_deleted,
    )
    return query_service.list_events(db, q, skip, limit, order == "desc")


def high_confidence_events(db, threshold: float = 0.8, limit: int = 50) -> dict:
    items = query_service.high_confidence_events(db, threshold=threshold, limit=limit)
    return {"threshold": threshold, "total": len(items), "items": items}


def get_event(db, event_id: str) -> dict:
    doc = db.frame_events.find_one({"event_id": event_id, "deleted": {"$ne": True}}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Evenement introuvable")
    return doc


def review_event(db, event_id: str, body: ReviewPayload) -> dict:
    updated = query_service.add_review(
        db,
        event_id=event_id,
        reviewer=body.reviewer,
        status=body.status,
        comment=body.comment,
        corrected_class=body.corrected_class,
    )
    if not updated:
        raise HTTPException(404, "Evenement introuvable ou supprime")
    return updated


def delete_event(db, event_id: str, soft: bool = True, deleted_by: str = "api") -> dict:
    res = query_service.delete_event(db, event_id, soft=soft, deleted_by=deleted_by)
    if not res["found"]:
        raise HTTPException(404, "Evenement introuvable")
    return res
