from datetime import datetime

from fastapi import APIRouter, Query

from ..controllers import stats_controller
from ..nosql.connection import get_db

router = APIRouter(prefix="/stats", tags=["Statistiques & Agregations (NoSQL)"])


@router.get("/summary")
def summary():
    return stats_controller.summary(get_db())


@router.get("/by-class")
def by_class(date_from: datetime | None = None, date_to: datetime | None = None):
    return stats_controller.by_class(get_db(), date_from, date_to)


@router.get("/n5-by-class-model")
def n5_by_class_model(date_from: datetime | None = None, date_to: datetime | None = None):
    """N5 - Detections par classe et par version du modele ($unwind + $group)."""
    return stats_controller.by_class_and_model(get_db(), date_from, date_to)


@router.get("/n6-confidence-buckets")
def n6_confidence_buckets(date_from: datetime | None = None, date_to: datetime | None = None):
    """N6 - Histogramme des niveaux de confiance ($bucket)."""
    return stats_controller.confidence_buckets(get_db(), date_from, date_to)


@router.get("/timeline")
def timeline(date_from: datetime | None = None, date_to: datetime | None = None):
    return stats_controller.timeline(get_db(), date_from, date_to)


@router.get("/top-media")
def top_media(limit: int = Query(10, ge=1, le=100)):
    return stats_controller.top_media(get_db(), limit)


@router.get("/alerts")
def alerts_breakdown():
    return stats_controller.alerts_breakdown(get_db())


@router.get("/confidence-distribution")
def confidence_distribution(
    bins: int = Query(10, ge=2, le=50),
    date_from: datetime | None = None,
    date_to: datetime | None = None,
):
    return stats_controller.confidence_distribution(get_db(), bins, date_from, date_to)


@router.get("/class-metrics")
def class_metrics(date_from: datetime | None = None, date_to: datetime | None = None):
    return stats_controller.class_metrics(get_db(), date_from, date_to)


@router.get("/heatmap")
def heatmap(date_from: datetime | None = None, date_to: datetime | None = None):
    return stats_controller.heatmap(get_db(), date_from, date_to)


@router.get("/hourly")
def hourly(date_from: datetime | None = None, date_to: datetime | None = None):
    return stats_controller.hourly(get_db(), date_from, date_to)


@router.get("/detections-per-event")
def detections_per_event(date_from: datetime | None = None, date_to: datetime | None = None):
    return stats_controller.detections_per_event(get_db(), date_from, date_to)


@router.get("/model-versions")
def model_versions():
    return stats_controller.model_versions(get_db())


@router.get("/annotations")
def annotations_stats():
    return stats_controller.annotations_stats(get_db())


@router.get("/consistency")
def consistency():
    return stats_controller.consistency(get_db())


@router.get("/detections-sample")
def detections_sample(
    limit: int = Query(1500, ge=1, le=10000),
    date_from: datetime | None = None,
    date_to: datetime | None = None,
):
    return stats_controller.detections_sample(get_db(), limit, date_from, date_to)
