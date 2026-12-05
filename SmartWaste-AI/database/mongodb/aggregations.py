"""Pipelines d'agregation MongoDB pour N5, N6 et le tableau de bord (CDC Section 8.3 & 12.1)."""
import math

_AREA = {"$multiply": ["$detections.bbox.width", "$detections.bbox.height"]}


def _active_match(match: dict | None) -> list[dict]:
    base = {"deleted": {"$ne": True}}
    if match:
        merged = {**base, **match}
    else:
        merged = base
    return [{"$match": merged}]


def summary(db) -> dict:
    active_filter = {"deleted": {"$ne": True}}
    avg = list(db.frame_events.aggregate([
        {"$match": active_filter},
        {"$unwind": "$detections"},
        {"$group": {"_id": None, "total": {"$sum": 1}, "avg_conf": {"$avg": "$detections.confidence"}}},
    ]))
    return {
        "events": db.frame_events.count_documents(active_filter),
        "detections": avg[0]["total"] if avg else 0,
        "avg_confidence": round(avg[0]["avg_conf"], 4) if (avg and avg[0].get("avg_conf") is not None) else 0.0,
        "open_alerts": db.alerts.count_documents({"status": "nouvelle"}),
        "false_positive_alerts": db.alerts.count_documents({"status": "faux_positif"}),
        "events_with_alert": db.frame_events.count_documents({**active_filter, "alert_sent": True}),
        "quarantined": db.quarantine.count_documents({"status": "pending"}),
        "annotated_images": db.annotations.count_documents({}),
    }


def by_class(db, match: dict | None = None) -> list[dict]:
    pipeline = _active_match(match) + [
        {"$unwind": "$detections"},
        {"$group": {
            "_id": "$detections.class",
            "count": {"$sum": 1},
            "avg_confidence": {"$avg": "$detections.confidence"},
        }},
        {"$sort": {"count": -1}},
    ]
    return [
        {"class": r["_id"], "count": r["count"], "avg_confidence": round(r["avg_confidence"], 4)}
        for r in db.frame_events.aggregate(pipeline)
    ]


# ===== N5 - Nombre de detections par classe et par version du modele ($unwind + $group) =====
def n5_by_class_and_model(db, match: dict | None = None) -> list[dict]:
    pipeline = _active_match(match) + [
        {"$unwind": "$detections"},
        {"$group": {
            "_id": {"class": "$detections.class", "model_version": "$model_version"},
            "count": {"$sum": 1},
            "avg_confidence": {"$avg": "$detections.confidence"},
        }},
        {"$sort": {"_id.model_version": 1, "count": -1}},
    ]
    return [
        {
            "class": r["_id"]["class"],
            "model_version": r["_id"]["model_version"],
            "count": r["count"],
            "avg_confidence": round(r["avg_confidence"], 4),
        }
        for r in db.frame_events.aggregate(pipeline)
    ]


# ===== N6 - Histogramme des niveaux de confiance ($bucket) =====
def n6_confidence_bucket(db, boundaries: list[float] | None = None, match: dict | None = None) -> list[dict]:
    """Execute $bucket sur MongoDB ; bascule proprement si mongomock ne supporte pas $bucket."""
    bounds = boundaries or [0.0, 0.2, 0.4, 0.6, 0.8, 1.01]
    pipeline = _active_match(match) + [
        {"$unwind": "$detections"},
        {"$bucket": {
            "groupBy": "$detections.confidence",
            "boundaries": bounds,
            "default": "other",
            "output": {
                "count": {"$sum": 1},
                "avg_confidence": {"$avg": "$detections.confidence"},
            },
        }},
    ]
    try:
        rows = list(db.frame_events.aggregate(pipeline))
        return [
            {
                "bucket_start": r["_id"],
                "count": r["count"],
                "avg_confidence": round(r["avg_confidence"], 4),
            }
            for r in rows
        ]
    except Exception:
        # Fallback identique pour mongomock qui n'implemente pas $bucket
        raw = list(db.frame_events.aggregate(_active_match(match) + [{"$unwind": "$detections"}]))
        buckets: dict = {}
        for item in raw:
            conf = item["detections"]["confidence"]
            placed = False
            for i in range(len(bounds) - 1):
                if bounds[i] <= conf < bounds[i + 1]:
                    buckets.setdefault(bounds[i], []).append(conf)
                    placed = True
                    break
            if not placed:
                buckets.setdefault("other", []).append(conf)
        out = []
        for b in bounds[:-1]:
            vals = buckets.get(b, [])
            if vals:
                out.append({"bucket_start": b, "count": len(vals), "avg_confidence": round(sum(vals) / len(vals), 4)})
        if "other" in buckets:
            vals = buckets["other"]
            out.append({"bucket_start": "other", "count": len(vals), "avg_confidence": round(sum(vals) / len(vals), 4)})
        return out


def timeline(db, match: dict | None = None) -> list[dict]:
    pipeline = _active_match(match) + [
        {"$group": {
            "_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$processed_at"}},
            "events": {"$sum": 1},
            "detections": {"$sum": "$detection_count"},
        }},
        {"$sort": {"_id": 1}},
    ]
    return [
        {"date": r["_id"], "events": r["events"], "detections": r["detections"]}
        for r in db.frame_events.aggregate(pipeline)
    ]


def top_media(db, limit: int = 10) -> list[dict]:
    pipeline = _active_match(None) + [
        {"$group": {"_id": "$media_id", "detections": {"$sum": "$detection_count"}, "events": {"$sum": 1}}},
        {"$sort": {"detections": -1, "_id": 1}},
        {"$limit": limit},
    ]
    return [
        {"media_id": r["_id"], "detections": r["detections"], "events": r["events"]}
        for r in db.frame_events.aggregate(pipeline)
    ]


def alerts_breakdown(db) -> list[dict]:
    pipeline = [
        {"$group": {"_id": {"rule": "$rule", "severity": "$severity", "status": "$status"}, "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
    ]
    return [
        {
            "rule": r["_id"]["rule"],
            "severity": r["_id"]["severity"],
            "status": r["_id"]["status"],
            "count": r["count"],
        }
        for r in db.alerts.aggregate(pipeline)
    ]


def confidence_distribution(db, bins: int = 10, match: dict | None = None) -> list[dict]:
    pipeline = _active_match(match) + [
        {"$unwind": "$detections"},
        {"$project": {
            "_id": 0,
            "cls": "$detections.class",
            "bin": {"$floor": {"$multiply": ["$detections.confidence", bins]}},
        }},
        {"$group": {"_id": {"bin": "$bin", "class": "$cls"}, "count": {"$sum": 1}}},
    ]
    merged: dict = {}
    for r in db.frame_events.aggregate(pipeline):
        b = min(int(r["_id"]["bin"]), bins - 1)
        key = (b, r["_id"]["class"])
        merged[key] = merged.get(key, 0) + r["count"]
    return [
        {"bin_start": round(b / bins, 4), "bin_end": round((b + 1) / bins, 4), "class": c, "count": n}
        for (b, c), n in sorted(merged.items())
    ]


def class_metrics(db, match: dict | None = None) -> list[dict]:
    pipeline = _active_match(match) + [
        {"$unwind": "$detections"},
        {"$group": {
            "_id": "$detections.class",
            "count": {"$sum": 1},
            "mean": {"$avg": "$detections.confidence"},
            "mean_sq": {"$avg": {"$multiply": ["$detections.confidence", "$detections.confidence"]}},
            "min": {"$min": "$detections.confidence"},
            "max": {"$max": "$detections.confidence"},
            "avg_area": {"$avg": _AREA},
            "avg_width": {"$avg": "$detections.bbox.width"},
            "avg_height": {"$avg": "$detections.bbox.height"},
        }},
        {"$sort": {"count": -1}},
    ]
    out = []
    for r in db.frame_events.aggregate(pipeline):
        var = max(r["mean_sq"] - r["mean"] ** 2, 0.0)
        out.append({
            "class": r["_id"],
            "count": r["count"],
            "mean_confidence": round(r["mean"], 4),
            "std_confidence": round(math.sqrt(var), 4),
            "min_confidence": r["min"],
            "max_confidence": r["max"],
            "avg_area": round(r["avg_area"], 1),
            "avg_width": round(r["avg_width"], 1),
            "avg_height": round(r["avg_height"], 1),
        })
    return out


def heatmap(db, match: dict | None = None) -> list[dict]:
    pipeline = _active_match(match) + [
        {"$unwind": "$detections"},
        {"$group": {
            "_id": {
                "date": {"$dateToString": {"format": "%Y-%m-%d", "date": "$processed_at"}},
                "class": "$detections.class",
            },
            "count": {"$sum": 1},
        }},
        {"$sort": {"_id.date": 1}},
    ]
    return [
        {"date": r["_id"]["date"], "class": r["_id"]["class"], "count": r["count"]}
        for r in db.frame_events.aggregate(pipeline)
    ]


def hourly(db, match: dict | None = None) -> list[dict]:
    pipeline = _active_match(match) + [
        {"$group": {"_id": {"$hour": "$processed_at"}, "events": {"$sum": 1}, "detections": {"$sum": "$detection_count"}}},
        {"$sort": {"_id": 1}},
    ]
    got = {r["_id"]: r for r in db.frame_events.aggregate(pipeline)}
    return [
        {"hour": h, "events": got.get(h, {}).get("events", 0), "detections": got.get(h, {}).get("detections", 0)}
        for h in range(24)
    ]


def detections_per_event(db, match: dict | None = None) -> list[dict]:
    pipeline = _active_match(match) + [
        {"$group": {"_id": "$detection_count", "events": {"$sum": 1}}},
        {"$sort": {"_id": 1}},
    ]
    return [{"detections": r["_id"], "events": r["events"]} for r in db.frame_events.aggregate(pipeline)]


def model_versions(db) -> list[dict]:
    pipeline = _active_match(None) + [
        {"$unwind": "$detections"},
        {"$group": {
            "_id": "$model_version",
            "detections": {"$sum": 1},
            "avg_confidence": {"$avg": "$detections.confidence"},
            "images": {"$addToSet": "$media_id"},
        }},
        {"$sort": {"detections": -1}},
    ]
    return [
        {
            "model_version": r["_id"],
            "detections": r["detections"],
            "avg_confidence": round(r["avg_confidence"], 4),
            "images": len(r["images"]),
        }
        for r in db.frame_events.aggregate(pipeline)
    ]


def annotations_stats(db) -> dict:
    pipeline = [
        {"$unwind": "$annotations"},
        {"$group": {
            "_id": "$annotations.class",
            "count": {"$sum": 1},
            "avg_area": {"$avg": {"$multiply": ["$annotations.bbox.width", "$annotations.bbox.height"]}},
        }},
        {"$sort": {"count": -1}},
    ]
    classes = [
        {"class": r["_id"], "count": r["count"], "avg_area": round(r["avg_area"], 1)}
        for r in db.annotations.aggregate(pipeline)
    ]
    images = db.annotations.count_documents({})
    total = sum(c["count"] for c in classes)
    return {
        "images": images,
        "objects": total,
        "avg_objects_per_image": round(total / images, 2) if images else 0.0,
        "classes": classes,
    }


def consistency(db) -> dict:
    """Controles de coherence NoSQL (CDC Section 9.3)."""
    active = {"deleted": {"$ne": True}}
    ev_media = set(db.frame_events.distinct("media_id", active))
    ann_media = set(db.annotations.distinct("media_id"))
    mismatch = list(db.frame_events.aggregate([
        {"$match": active},
        {"$project": {"_id": 0, "event_id": 1, "detection_count": 1, "real": {"$size": "$detections"}}},
        {"$match": {"$expr": {"$ne": ["$detection_count", "$real"]}}},
        {"$limit": 50},
    ]))
    try:
        mismatch = [m for m in mismatch if m["detection_count"] != m["real"]]
    except Exception:
        pass
    return {
        "events_media": len(ev_media),
        "annotated_media": len(ann_media),
        "events_without_annotation": sorted(ev_media - ann_media)[:200],
        "events_without_annotation_count": len(ev_media - ann_media),
        "annotations_without_events_count": len(ann_media - ev_media),
        "detection_count_mismatch": mismatch,
        "coverage": round(len(ev_media & ann_media) / len(ev_media), 4) if ev_media else 0.0,
    }


def detections_sample(db, limit: int = 1500, match: dict | None = None) -> list[dict]:
    pipeline = _active_match(match) + [
        {"$unwind": "$detections"},
        {"$sort": {"processed_at": -1}},
        {"$limit": limit},
        {"$project": {
            "_id": 0,
            "event_id": 1,
            "media_id": 1,
            "batch_id": 1,
            "frame_index": 1,
            "model_version": 1,
            "processed_at": 1,
            "class": "$detections.class",
            "confidence": "$detections.confidence",
            "width": "$detections.bbox.width",
            "height": "$detections.bbox.height",
            "area": _AREA,
        }},
    ]
    return list(db.frame_events.aggregate(pipeline))
