"""Regles de validation MongoDB ($jsonSchema) alignees sur le CDC (Section 8.2).

Ces schemas sont la source de verite cote Python ; database/mongodb/validation.js
en est la copie equivalente pour mongosh.
"""
from .. import config

_BBOX = {
    "bsonType": "object",
    "required": ["x", "y", "width", "height"],
    "properties": {
        "x": {"bsonType": "number", "minimum": 0},
        "y": {"bsonType": "number", "minimum": 0},
        "width": {"bsonType": "number", "exclusiveMinimum": 0},
        "height": {"bsonType": "number", "exclusiveMinimum": 0},
    },
}

_CLASS = {"bsonType": "string", "enum": list(config.CLASSES)}

ANNOTATIONS = {
    "bsonType": "object",
    "required": ["media_id", "filename", "width", "height", "annotations", "schema_version", "created_at"],
    "properties": {
        "media_id": {"bsonType": "string", "minLength": 1},
        "filename": {"bsonType": "string"},
        "width": {"bsonType": "int", "minimum": 1},
        "height": {"bsonType": "int", "minimum": 1},
        "split": {"enum": ["train", "val", "test"]},
        "source_group": {"bsonType": "string"},
        "source": {"bsonType": "string"},
        "schema_version": {"bsonType": "int", "minimum": 1},
        "annotations": {
            "bsonType": "array",
            "items": {
                "bsonType": "object",
                "required": ["class", "bbox"],
                "properties": {
                    "category_id": {"bsonType": ["int", "long", "null"]},
                    "original_category": {"bsonType": ["string", "null"]},
                    "class": _CLASS,
                    "bbox": _BBOX,
                },
            },
        },
        "created_at": {"bsonType": "date"},
    },
}

FRAME_EVENTS = {
    "bsonType": "object",
    "required": [
        "event_id", "batch_id", "media_id", "frame_index", "model_version",
        "processed_at", "detections", "detection_count", "alert_sent",
        "alert_triggered", "schema_version", "ingested_at",
    ],
    "properties": {
        "event_id": {"bsonType": "string", "minLength": 1},
        "batch_id": {"bsonType": "string", "minLength": 1},
        "media_id": {"bsonType": "string", "minLength": 1},
        "media_type": {"enum": ["image", "video"]},
        "frame_index": {"bsonType": "int", "minimum": 0},
        "model_version": {"bsonType": "string"},
        "processed_at": {"bsonType": "date"},
        "detection_count": {"bsonType": "int", "minimum": 0},
        "alert_sent": {"bsonType": "bool"},
        "alert_triggered": {"bsonType": "bool"},
        "schema_version": {"bsonType": "int", "minimum": 1},
        "deleted": {"bsonType": "bool"},
        "deleted_at": {"bsonType": ["date", "null"]},
        "review": {"bsonType": ["object", "null"]},
        "ingested_at": {"bsonType": "date"},
        "detections": {
            "bsonType": "array",
            "items": {
                "bsonType": "object",
                "required": ["detection_id", "class", "confidence", "bbox"],
                "properties": {
                    "detection_id": {"bsonType": "string", "minLength": 1},
                    "class": _CLASS,
                    "confidence": {"bsonType": "number", "minimum": 0, "maximum": 1},
                    "bbox": _BBOX,
                },
            },
        },
    },
}

PROCESSING_LOGS = {
    "bsonType": "object",
    "required": ["level", "message", "timestamp"],
    "properties": {
        "level": {"enum": ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]},
        "message": {"bsonType": "string"},
        "batch_id": {"bsonType": ["string", "null"]},
        "step": {"bsonType": ["string", "null"]},
        "duration_ms": {"bsonType": ["number", "null"]},
        "errors": {"bsonType": ["array", "null"]},
        "context": {"bsonType": "object"},
        "timestamp": {"bsonType": "date"},
    },
}

QUARANTINE = {
    "bsonType": "object",
    "required": ["payload", "reason", "quarantined_at", "status"],
    "properties": {
        "payload": {"bsonType": "object"},
        "reason": {"bsonType": "string"},
        "source": {"bsonType": "string"},
        "batch_id": {"bsonType": ["string", "null"]},
        "quarantined_at": {"bsonType": "date"},
        "status": {"enum": ["pending", "retried", "discarded"]},
    },
}

ALERTS = {
    "bsonType": "object",
    "required": ["alert_id", "event_id", "media_id", "rule", "severity", "message", "status", "created_at"],
    "properties": {
        "alert_id": {"bsonType": "string"},
        "event_id": {"bsonType": "string"},
        "media_id": {"bsonType": "string"},
        "batch_id": {"bsonType": ["string", "null"]},
        "rule": {
            "enum": [
                "TARGET_CLASS_CONFIDENCE",
                "VIDEO_PERSISTENCE",
                "HIGH_DENSITY",
                "HAZARD_CLASS",
                "LOW_CONFIDENCE",
            ]
        },
        "severity": {"enum": ["info", "warning", "critical"]},
        "message": {"bsonType": "string"},
        "status": {"enum": ["nouvelle", "acquittée", "faux_positif"]},
        "created_at": {"bsonType": "date"},
        "acknowledged_at": {"bsonType": ["date", "null"]},
        "updated_at": {"bsonType": ["date", "null"]},
        "reviewed_by": {"bsonType": ["string", "null"]},
        "comment": {"bsonType": ["string", "null"]},
    },
}

VALIDATORS = {
    "annotations": ANNOTATIONS,
    "frame_events": FRAME_EVENTS,
    "processing_logs": PROCESSING_LOGS,
    "quarantine": QUARANTINE,
    "alerts": ALERTS,
}
