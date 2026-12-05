"""Point d'acces retrocompatible vers backend.nosql.schemas."""
from .nosql.schemas import (
    ALERT_RULES,
    ALERT_STATUSES,
    AlertStatusUpdate,
    AnnotationDoc,
    AnnotationItem,
    BBox,
    Detection,
    FrameEvent,
    ReviewPayload,
)

__all__ = [
    "ALERT_RULES",
    "ALERT_STATUSES",
    "AlertStatusUpdate",
    "AnnotationDoc",
    "AnnotationItem",
    "BBox",
    "Detection",
    "FrameEvent",
    "ReviewPayload",
]
