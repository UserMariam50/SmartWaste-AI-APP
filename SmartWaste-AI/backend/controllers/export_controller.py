"""Controleur Export CSV en flux."""
from datetime import datetime

from ..services import export_service, query_service
from .alerts_controller import normalize_status


def export_events(
    db,
    class_name: str | None = None,
    min_confidence: float | None = None,
    media_id: str | None = None,
    model_version: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    alert_only: bool | None = None,
):
    q = query_service.build_event_query(
        class_name=class_name,
        min_confidence=min_confidence,
        media_id=media_id,
        model_version=model_version,
        date_from=date_from,
        date_to=date_to,
        alert_only=alert_only,
    )
    return export_service.events_csv(db, q, class_name, min_confidence)


def export_alerts(db, status: str | None = None):
    norm = normalize_status(status)
    q = {"status": norm} if norm else {}
    return export_service.alerts_csv(db, q)
