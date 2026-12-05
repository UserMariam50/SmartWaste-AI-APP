"""Controleur d'integration NoSQL <-> SQL."""
from ..sql.contract import reconciliation_report, sql_gateway


def get_integration_status() -> dict:
    return sql_gateway.status()


def get_reconciliation(db) -> dict:
    return reconciliation_report(db)


def get_exchange_contract() -> dict:
    return {
        "version": "2.0",
        "owner_nosql": "Mariem NAKBI",
        "owner_sql": "Module SQL / PostgreSQL",
        "shared_identifiers": ["media_id", "event_id", "detection_id", "batch_id"],
        "classes": ["plastic", "glass", "metal", "paper", "other"],
        "sample_frame_event": {
            "event_id": "EVT_0001",
            "batch_id": "BATCH_2026_01",
            "media_id": "IMG_0001",
            "media_type": "image",
            "frame_index": 0,
            "model_version": "YOLO_v1",
            "processed_at": "2026-11-19T10:30:00",
            "schema_version": 2,
            "detections": [
                {
                    "detection_id": "DET_0001_01",
                    "class": "plastic",
                    "confidence": 0.92,
                    "bbox": {"x": 120, "y": 80, "width": 200, "height": 150},
                }
            ],
        },
    }
