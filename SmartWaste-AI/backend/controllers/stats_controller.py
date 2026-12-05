"""Controleur Statistiques & Agregations MongoDB (dont N5 et N6)."""
from datetime import datetime

from ..services import query_service, stats_service


def _match(date_from: datetime | None, date_to: datetime | None) -> dict | None:
    q = query_service.build_event_query(date_from=date_from, date_to=date_to)
    return q or None


def summary(db) -> dict:
    return stats_service.summary(db)


def by_class(db, date_from: datetime | None = None, date_to: datetime | None = None) -> list[dict]:
    return stats_service.by_class(db, _match(date_from, date_to))


def by_class_and_model(db, date_from: datetime | None = None, date_to: datetime | None = None) -> list[dict]:
    return stats_service.n5_by_class_and_model(db, _match(date_from, date_to))


def confidence_buckets(db, date_from: datetime | None = None, date_to: datetime | None = None) -> list[dict]:
    return stats_service.n6_confidence_bucket(db, match=_match(date_from, date_to))


def timeline(db, date_from: datetime | None = None, date_to: datetime | None = None) -> list[dict]:
    return stats_service.timeline(db, _match(date_from, date_to))


def top_media(db, limit: int = 10) -> list[dict]:
    return stats_service.top_media(db, limit)


def alerts_breakdown(db) -> list[dict]:
    return stats_service.alerts_breakdown(db)


def confidence_distribution(
    db, bins: int = 10, date_from: datetime | None = None, date_to: datetime | None = None
) -> list[dict]:
    return stats_service.confidence_distribution(db, bins, _match(date_from, date_to))


def class_metrics(db, date_from: datetime | None = None, date_to: datetime | None = None) -> list[dict]:
    return stats_service.class_metrics(db, _match(date_from, date_to))


def heatmap(db, date_from: datetime | None = None, date_to: datetime | None = None) -> list[dict]:
    return stats_service.heatmap(db, _match(date_from, date_to))


def hourly(db, date_from: datetime | None = None, date_to: datetime | None = None) -> list[dict]:
    return stats_service.hourly(db, _match(date_from, date_to))


def detections_per_event(db, date_from: datetime | None = None, date_to: datetime | None = None) -> list[dict]:
    return stats_service.detections_per_event(db, _match(date_from, date_to))


def model_versions(db) -> list[dict]:
    return stats_service.model_versions(db)


def annotations_stats(db) -> dict:
    return stats_service.annotations_stats(db)


def consistency(db) -> dict:
    return stats_service.consistency(db)


def detections_sample(
    db, limit: int = 1500, date_from: datetime | None = None, date_to: datetime | None = None
) -> list[dict]:
    return stats_service.detections_sample(db, limit, _match(date_from, date_to))
