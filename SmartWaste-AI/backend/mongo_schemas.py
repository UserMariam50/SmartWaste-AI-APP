"""Point d'acces retrocompatible vers backend.nosql.mongo_schemas."""
from .nosql.mongo_schemas import ALERTS, ANNOTATIONS, FRAME_EVENTS, PROCESSING_LOGS, QUARANTINE, VALIDATORS

__all__ = ["ALERTS", "ANNOTATIONS", "FRAME_EVENTS", "PROCESSING_LOGS", "QUARANTINE", "VALIDATORS"]
