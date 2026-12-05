from datetime import datetime

from fastapi import APIRouter, Depends, Query

from ..controllers import events_controller
from ..nosql.connection import get_db
from ..nosql.schemas import ReviewPayload
from ..services.auth_service import require_admin

router = APIRouter(prefix="/events", tags=["Evenements (NoSQL)"])


@router.post("", status_code=201)
def create_event(payload: dict):
    """N1 - Importe un evenement de detection (upsert idempotent par event_id ; invalide -> quarantaine)."""
    return events_controller.create_event(get_db(), payload)


@router.post("/bulk")
def create_events_bulk(payloads: list[dict]):
    return events_controller.create_events_bulk(get_db(), payloads)


@router.get("")
def list_events(
    class_name: str | None = Query(None, alias="class"),
    min_confidence: float | None = Query(None, ge=0, le=1),
    media_id: str | None = None,
    model_version: str | None = None,
    batch_id: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    alert_only: bool | None = None,
    include_deleted: bool = False,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=500),
    order: str = Query("desc", pattern="^(asc|desc)$"),
):
    """N2 - Lecture filtree par media, classe, confiance, lot ou periode."""
    return events_controller.list_events(
        get_db(),
        class_name=class_name,
        min_confidence=min_confidence,
        media_id=media_id,
        model_version=model_version,
        batch_id=batch_id,
        date_from=date_from,
        date_to=date_to,
        alert_only=alert_only,
        include_deleted=include_deleted,
        skip=skip,
        limit=limit,
        order=order,
    )


@router.get("/high-confidence")
def high_confidence_events(
    threshold: float = Query(0.8, ge=0, le=1),
    limit: int = Query(50, ge=1, le=500),
):
    """N7 - Evenements contenant au moins une detection de confiance >= seuil ($elemMatch)."""
    return events_controller.high_confidence_events(get_db(), threshold=threshold, limit=limit)


@router.get("/{event_id}")
def get_event(event_id: str):
    return events_controller.get_event(get_db(), event_id)


@router.patch("/{event_id}/review")
def review_event(event_id: str, body: ReviewPayload, _admin: dict = Depends(require_admin)):
    """N3 - Ajoute une revue humaine ou correction sur un evenement (Admin requis)."""
    return events_controller.review_event(get_db(), event_id, body)


@router.delete("/{event_id}")
def delete_event(event_id: str, soft: bool = Query(True), admin: dict = Depends(require_admin)):
    """N4 - Suppression logique par defaut (soft=true), ou physique sur jeu de test isole (Admin requis)."""
    return events_controller.delete_event(get_db(), event_id, soft=soft, deleted_by=admin.get("sub", "admin"))
