"""Controleur Administration, Inference, Quarantaine, Logs, Sauvegarde et Migration."""
import json
from pathlib import Path

from fastapi import HTTPException, UploadFile

from database.mongodb.connection import get_concern_info
from database.mongodb.operations import migrate_schema_v1_to_v2

from .. import config
from ..services import backup_service, ingest_service, log_service, query_service, seed_service
from ..services.yolo_service import yolo_service

MAX_IMAGE_BYTES = 15 * 1024 * 1024

_DEMO_METRICS = {
    "demo": True,
    "models": {
        "YOLOv8n (nano - reference)": {
            "mAP50": 0.52, "mAP50_95": 0.34, "precision": 0.61, "recall": 0.49, "f1": 0.54,
            "inference_ms": 8.1, "params_m": 3.2,
            "per_class_ap50": {"plastic": 0.61, "paper": 0.49, "metal": 0.47, "glass": 0.44, "other": 0.38},
        },
        "YOLOv8s (small - candidate)": {
            "mAP50": 0.64, "mAP50_95": 0.43, "precision": 0.70, "recall": 0.59, "f1": 0.64,
            "inference_ms": 14.6, "params_m": 11.2,
            "per_class_ap50": {"plastic": 0.72, "paper": 0.63, "metal": 0.60, "glass": 0.58, "other": 0.51},
        },
    },
}


async def predict_image(
    db,
    file: UploadFile,
    media_id: str | None = None,
    batch_id: str = "BATCH_LIVE_API",
    media_type: str = "image",
    frame_index: int = 0,
) -> dict:
    if not (file.content_type or "").startswith("image/"):
        raise HTTPException(415, "Le fichier doit etre une image")
    data = await file.read()
    if not data or len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "Image vide ou trop volumineuse (max 15 Mo)")
    try:
        event = yolo_service.predict(
            data,
            media_id or (file.filename or "").rsplit(".", 1)[0] or None,
            batch_id=batch_id,
            media_type=media_type,
            frame_index=frame_index,
        )
    except Exception as exc:
        log_service.log(db, "ERROR", "Echec inference YOLO", step="predict", errors=[str(exc)], filename=file.filename)
        raise HTTPException(500, "Echec de l'inference") from exc
    result = ingest_service.ingest_event(db, event, source="predict")
    return {"event": event, "storage": result, "model": yolo_service.info}


def list_quarantine(db, status: str = "pending", limit: int = 50) -> dict:
    items = [
        query_service.clean(d)
        for d in db.quarantine.find({"status": status}).sort("quarantined_at", -1).limit(limit)
    ]
    return {"total": len(items), "items": items}


def retry_quarantine(db, qid: str) -> dict:
    return ingest_service.retry_quarantine(db, qid)


def discard_quarantine(db, qid: str) -> dict:
    from bson import ObjectId

    try:
        oid = ObjectId(qid)
    except Exception:
        raise HTTPException(400, "Identifiant de quarantaine invalide")
    res = db.quarantine.update_one({"_id": oid, "status": "pending"}, {"$set": {"status": "discarded"}})
    if res.matched_count == 0:
        raise HTTPException(404, "Entree de quarantaine introuvable ou deja traitee")
    return {"status": "discarded", "id": qid}


def list_logs(db, level: str | None = None, batch_id: str | None = None, limit: int = 100) -> dict:
    q: dict = {}
    if level:
        q["level"] = level
    if batch_id:
        q["batch_id"] = batch_id
    items = [query_service.clean(d) for d in db.processing_logs.find(q).sort("timestamp", -1).limit(limit)]
    return {"items": items}


def make_backup(db) -> dict:
    return backup_service.backup(db)


def restore_backup(db, path: str, drop: bool = True) -> dict:
    target = Path(path)
    if not target.exists() or not target.is_dir():
        raise HTTPException(404, "Dossier de sauvegarde introuvable")
    return backup_service.restore(db, str(target), drop=drop)


def migrate_schema(db) -> dict:
    res = migrate_schema_v1_to_v2(db)
    log_service.log(db, "INFO", "Migration schema_version 1 -> 2 executee", step="migrate", **res)
    return res


def simulate(db, n: int = 5) -> dict:
    return ingest_service.ingest_many(db, seed_service.make_live_events(n), source="simulate")


def seed_demo(db, n: int = 60) -> dict:
    return seed_service.seed(db, n)


def get_config() -> dict:
    concerns = get_concern_info()
    return {
        "database": concerns["database"],
        "mongo_mode": concerns["mode"],
        "write_concern": concerns["write_concern"],
        "read_concern": concerns["read_concern"],
        "sql_enabled": config.SQL_ENABLED,
        "classes": config.CLASSES,
        "alert_rules": {
            "target_classes": config.ALERT_TARGET_CLASSES,
            "min_confidence": config.ALERT_MIN_CONFIDENCE,
            "video_min_frames": config.ALERT_VIDEO_MIN_FRAMES,
            "density_threshold": config.ALERT_DENSITY_THRESHOLD,
            "low_confidence": config.ALERT_LOW_CONFIDENCE,
            "hazard_classes": config.ALERT_HAZARD_CLASSES,
        },
        "model": yolo_service.info,
    }


def model_metrics(db) -> dict:
    path = Path(config.MODEL_PATH).parent / "metrics.json"
    if path.exists():
        try:
            return {"demo": False, **json.loads(path.read_text(encoding="utf-8"))}
        except (OSError, ValueError):
            log_service.log(db, "ERROR", "metrics.json illisible", path=str(path))
    return _DEMO_METRICS
