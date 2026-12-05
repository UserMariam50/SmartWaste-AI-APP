"""Export CSV en flux (une ligne par detection ou par alerte)."""
import csv
import io

EVENT_COLUMNS = [
    "event_id", "batch_id", "media_id", "media_type", "frame_index", "model_version",
    "processed_at", "detection_id", "class", "confidence",
    "bbox_x", "bbox_y", "bbox_width", "bbox_height", "alert_sent",
]

ALERT_COLUMNS = [
    "alert_id", "event_id", "media_id", "batch_id", "rule", "severity", "message",
    "status", "created_at", "acknowledged_at", "reviewed_by", "comment",
]


def _line(values) -> str:
    buf = io.StringIO()
    csv.writer(buf).writerow(values)
    return buf.getvalue()


def _matches(d: dict, class_name, min_confidence) -> bool:
    return (not class_name or d["class"] == class_name) and (
        min_confidence is None or d["confidence"] >= min_confidence
    )


def events_csv(db, query: dict, class_name: str | None = None, min_confidence: float | None = None):
    """Generateur de lignes CSV avec BOM UTF-8 pour Excel."""
    yield "\ufeff" + _line(EVENT_COLUMNS)
    active_query = {"deleted": {"$ne": True}, **query} if "deleted" not in query else query
    for ev in db.frame_events.find(active_query, {"_id": 0}).sort("processed_at", -1):
        alert_val = ev.get("alert_sent", ev.get("alert_triggered", False))
        head = [
            ev["event_id"],
            ev.get("batch_id", ""),
            ev["media_id"],
            ev.get("media_type", "image"),
            ev.get("frame_index", 0),
            ev["model_version"],
            ev["processed_at"].isoformat(),
        ]
        dets = [d for d in ev.get("detections", []) if _matches(d, class_name, min_confidence)]
        if not dets:
            yield _line(head + ["", "", "", "", "", "", "", alert_val])
            continue
        for d in dets:
            b = d["bbox"]
            yield _line(
                head
                + [
                    d["detection_id"],
                    d["class"],
                    d["confidence"],
                    b["x"],
                    b["y"],
                    b["width"],
                    b["height"],
                    alert_val,
                ]
            )


def alerts_csv(db, query: dict):
    yield "\ufeff" + _line(ALERT_COLUMNS)
    for a in db.alerts.find(query, {"_id": 0}).sort("created_at", -1):
        yield _line(
            [
                a["alert_id"],
                a["event_id"],
                a["media_id"],
                a.get("batch_id", ""),
                a["rule"],
                a["severity"],
                a["message"],
                a["status"],
                a["created_at"].isoformat(),
                a["acknowledged_at"].isoformat() if a.get("acknowledged_at") else "",
                a.get("reviewed_by") or "",
                a.get("comment") or "",
            ]
        )
