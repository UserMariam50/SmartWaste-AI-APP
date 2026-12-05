"""Construction des filtres, lectures N2/N7, revue N3 et suppression N4."""
from datetime import datetime

from database.mongodb.operations import (
    build_event_filter,
    n2_find_events,
    n3_add_review,
    n4_delete_event,
    n7_high_confidence_events,
)


def build_event_query(
    class_name=None,
    min_confidence=None,
    media_id=None,
    model_version=None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    alert_only: bool | None = None,
    batch_id: str | None = None,
    include_deleted: bool = False,
) -> dict:
    return build_event_filter(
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


def clean(doc: dict | None) -> dict | None:
    if doc is None:
        return None
    doc = dict(doc)
    if "_id" in doc:
        doc["id"] = str(doc.pop("_id"))
    return doc


def list_events(db, query: dict, skip: int = 0, limit: int = 50, sort_desc: bool = True) -> dict:
    return n2_find_events(db, query=query, skip=skip, limit=limit, sort_desc=sort_desc)


def add_review(
    db,
    event_id: str,
    reviewer: str,
    status: str = "validated",
    comment: str | None = None,
    corrected_class: str | None = None,
) -> dict | None:
    return n3_add_review(db, event_id, reviewer, status, comment, corrected_class)


def delete_event(db, event_id: str, soft: bool = True, deleted_by: str = "system") -> dict:
    return n4_delete_event(db, event_id, soft=soft, deleted_by=deleted_by)


def high_confidence_events(db, threshold: float = 0.8, limit: int = 50) -> list[dict]:
    return n7_high_confidence_events(db, threshold=threshold, limit=limit)
