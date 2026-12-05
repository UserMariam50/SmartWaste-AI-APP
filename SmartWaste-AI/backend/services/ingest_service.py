"""Import des evenements (contrat JSON) : validation, quarantaine, idempotence N1, alertes."""
import time

from bson import ObjectId
from pydantic import ValidationError
from pymongo.errors import PyMongoError

from database.mongodb.operations import n1_upsert_event

from ..nosql.schemas import FrameEvent
from ..timeutil import utcnow
from . import alert_service, log_service


def _jsonable(obj):
    return obj if isinstance(obj, dict) else {"raw": str(obj)}


def quarantine(db, payload, reason: str, source: str = "api", batch_id: str | None = None) -> str:
    res = db.quarantine.insert_one(
        {
            "payload": _jsonable(payload),
            "reason": reason[:2000],
            "source": source,
            "batch_id": batch_id,
            "quarantined_at": utcnow(),
            "status": "pending",
        }
    )
    log_service.log(
        db,
        "WARNING",
        "Document mis en quarantaine",
        batch_id=batch_id,
        step="validate",
        errors=[reason[:200]],
        source=source,
    )
    return str(res.inserted_id)


def ingest_event(db, payload: dict, source: str = "api") -> dict:
    """Retourne {status: inserted|duplicate|quarantined, ...}. Idempotent sur event_id (N1)."""
    t0 = time.perf_counter()
    batch_id = payload.get("batch_id") if isinstance(payload, dict) else None

    try:
        ev = FrameEvent.model_validate(payload)
    except ValidationError as exc:
        reason = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
        qid = quarantine(db, payload, reason, source, batch_id=batch_id)
        return {"status": "quarantined", "reason": reason, "quarantine_id": qid}

    doc = ev.model_dump(by_alias=True)
    alerts = alert_service.evaluate(doc, db=db)
    doc["detection_count"] = len(doc["detections"])
    doc["alert_sent"] = bool(alerts)
    doc["alert_triggered"] = bool(alerts)
    doc["deleted"] = False
    doc["ingested_at"] = utcnow()

    try:
        status = n1_upsert_event(db, doc)
    except PyMongoError as exc:
        qid = quarantine(db, payload, f"Rejet MongoDB : {exc}", source, batch_id=ev.batch_id)
        return {"status": "quarantined", "reason": str(exc), "quarantine_id": qid}

    duration_ms = round((time.perf_counter() - t0) * 1000, 2)
    if status == "duplicate":
        log_service.log(
            db,
            "INFO",
            "Evenement deja importe (ignore)",
            batch_id=ev.batch_id,
            step="upsert",
            duration_ms=duration_ms,
            event_id=ev.event_id,
        )
        return {"status": "duplicate", "event_id": ev.event_id}

    if alerts:
        try:
            db.alerts.insert_many(alerts)
        except PyMongoError as exc:
            log_service.log(
                db,
                "ERROR",
                "Echec ecriture alertes",
                batch_id=ev.batch_id,
                step="alerts",
                errors=[str(exc)],
                event_id=ev.event_id,
            )

    log_service.log(
        db,
        "INFO",
        "Evenement importe",
        batch_id=ev.batch_id,
        step="persist",
        duration_ms=duration_ms,
        event_id=ev.event_id,
        detections=doc["detection_count"],
        alerts=len(alerts),
    )
    return {
        "status": "inserted",
        "event_id": ev.event_id,
        "batch_id": ev.batch_id,
        "detection_count": doc["detection_count"],
        "alerts": [a["rule"] for a in alerts],
    }


def ingest_many(db, payloads: list[dict], source: str = "bulk") -> dict:
    summary = {"inserted": 0, "duplicate": 0, "quarantined": 0}
    for p in payloads:
        summary[ingest_event(db, p, source)["status"]] += 1
    summary["total"] = len(payloads)
    return summary


def retry_quarantine(db, qid: str) -> dict:
    try:
        oid = ObjectId(qid)
    except Exception:
        return {"status": "error", "reason": "identifiant invalide"}
    item = db.quarantine.find_one({"_id": oid, "status": "pending"})
    if not item:
        return {"status": "error", "reason": "introuvable ou deja traite"}
    result = ingest_event(db, item["payload"], source="retry")
    if result["status"] in ("inserted", "duplicate"):
        db.quarantine.update_one({"_id": oid}, {"$set": {"status": "retried"}})
    else:
        db.quarantine.delete_one({"_id": ObjectId(result["quarantine_id"])})
    return result
