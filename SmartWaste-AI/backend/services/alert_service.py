"""Moteur de regles d'alerte SmartWaste AI (CDC Section 11.2)."""
import uuid

from .. import config
from ..timeutil import utcnow


def _has_consecutive_video_frames(db, event: dict, target_class: str, min_conf: float, n_frames: int) -> bool:
    """Verifie la persistance sur N trames consecutives d'une video (CDC Section 11.2)."""
    if n_frames <= 1:
        return True
    if db is None:
        return False
    frame_idx = int(event.get("frame_index", 0))
    if frame_idx < n_frames - 1:
        return False
    needed_indices = set(range(frame_idx - (n_frames - 1), frame_idx))
    cursor = db.frame_events.find(
        {
            "deleted": {"$ne": True},
            "media_id": event["media_id"],
            "media_type": "video",
            "frame_index": {"$in": list(needed_indices)},
            "detections": {"$elemMatch": {"class": target_class, "confidence": {"$gte": min_conf}}},
        },
        {"_id": 0, "frame_index": 1},
    )
    found_indices = {doc["frame_index"] for doc in cursor}
    return needed_indices.issubset(found_indices)


def _already_alerted_video(db, media_id: str, rule: str) -> bool:
    """Anti-doublon video : evite d'emettre plusieurs alertes ouvertes pour le meme suivi."""
    if db is None:
        return False
    return (
        db.alerts.count_documents(
            {"media_id": media_id, "rule": rule, "status": "nouvelle"},
            limit=1,
        )
        > 0
    )


def evaluate(event: dict, db=None) -> list[dict]:
    """Evalue les regles CDC Section 11.2 et retourne les alertes declenchees."""
    dets = event.get("detections", [])
    alerts: list[dict] = []
    media_type = event.get("media_type", "image")

    # R1 - Classe cible (ex: plastic) avec confiance >= theta (0.80 par defaut)
    target_hits = [
        d
        for d in dets
        if d["class"] in config.ALERT_TARGET_CLASSES and d["confidence"] >= config.ALERT_MIN_CONFIDENCE
    ]
    if target_hits:
        classes = sorted({d["class"] for d in target_hits})
        max_conf = max(d["confidence"] for d in target_hits)
        if media_type == "video":
            for cls_name in classes:
                if _has_consecutive_video_frames(
                    db, event, cls_name, config.ALERT_MIN_CONFIDENCE, config.ALERT_VIDEO_MIN_FRAMES
                ) and not _already_alerted_video(db, event["media_id"], "VIDEO_PERSISTENCE"):
                    alerts.append(
                        _alert(
                            event,
                            "VIDEO_PERSISTENCE",
                            "critical",
                            f"Persistance video ({config.ALERT_VIDEO_MIN_FRAMES} trames) : "
                            f"{cls_name} (confiance max {max_conf:.2f} >= {config.ALERT_MIN_CONFIDENCE})",
                        )
                    )
        else:
            alerts.append(
                _alert(
                    event,
                    "TARGET_CLASS_CONFIDENCE",
                    "critical",
                    f"Classe cible detectee ({', '.join(classes)}) avec confiance "
                    f"{max_conf:.2f} >= {config.ALERT_MIN_CONFIDENCE}",
                )
            )

    # R2 - Quantite excessive de dechets dans un meme media
    if len(dets) >= config.ALERT_DENSITY_THRESHOLD:
        alerts.append(
            _alert(
                event,
                "HIGH_DENSITY",
                "warning",
                f"{len(dets)} objets detectes dans le media (seuil {config.ALERT_DENSITY_THRESHOLD})",
            )
        )

    # R3 - Classes secondaires configurables (si definies dans .env)
    if config.ALERT_HAZARD_CLASSES:
        hazard = [
            d
            for d in dets
            if d["class"] in config.ALERT_HAZARD_CLASSES and d["confidence"] >= config.ALERT_MIN_CONFIDENCE
        ]
        if hazard:
            classes = sorted({d["class"] for d in hazard})
            alerts.append(
                _alert(
                    event,
                    "HAZARD_CLASS",
                    "critical",
                    f"Classe(s) secondaire(s) sensible(s) : {', '.join(classes)} "
                    f"(confiance >= {config.ALERT_MIN_CONFIDENCE})",
                )
            )

    # R4 - Detection peu fiable : revue humaine recommandee
    low = [d for d in dets if d["confidence"] < config.ALERT_LOW_CONFIDENCE]
    if low:
        alerts.append(
            _alert(
                event,
                "LOW_CONFIDENCE",
                "info",
                f"{len(low)} detection(s) sous le seuil de revue {config.ALERT_LOW_CONFIDENCE}",
            )
        )

    return alerts


def _alert(event: dict, rule: str, severity: str, message: str) -> dict:
    return {
        "alert_id": f"ALT_{uuid.uuid4().hex[:10].upper()}",
        "event_id": event["event_id"],
        "media_id": event["media_id"],
        "batch_id": event.get("batch_id"),
        "rule": rule,
        "severity": severity,
        "message": message,
        "status": "nouvelle",
        "created_at": event.get("processed_at") or utcnow(),
        "acknowledged_at": None,
        "updated_at": None,
        "reviewed_by": None,
        "comment": None,
    }
