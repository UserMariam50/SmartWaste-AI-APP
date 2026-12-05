"""Donnees fictives de test clairement identifiees comme donnees de demonstration (CDC Section 5.3)."""
import random
import uuid
from datetime import timedelta

from .. import config
from ..timeutil import utcnow
from . import ingest_service


def make_events(n: int = 60, days: int = 14, seed: int = 42) -> list[dict]:
    rng = random.Random(seed)
    now = utcnow()
    events = []
    for i in range(1, n + 1):
        dets = []
        for j in range(1, rng.randint(0, 8) + 1):
            dets.append({
                "detection_id": f"DET_{i:04d}_{j:02d}",
                "class": rng.choices(config.CLASSES, weights=[45, 10, 15, 15, 15])[0],
                "confidence": round(rng.uniform(0.3, 0.99), 2),
                "bbox": {
                    "x": rng.randint(0, 600),
                    "y": rng.randint(0, 400),
                    "width": rng.randint(30, 250),
                    "height": rng.randint(30, 250),
                },
            })
        events.append({
            "event_id": f"EVT_{i:04d}",
            "batch_id": f"BATCH_DEMO_{(i - 1) // 20 + 1:02d}",
            "media_id": f"IMG_{rng.randint(1, max(n // 2, 1)):04d}",
            "media_type": "image",
            "frame_index": 0,
            "model_version": "YOLO_v1_DEMO",
            "processed_at": (now - timedelta(days=rng.uniform(0, days))).isoformat(),
            "schema_version": 2,
            "detections": dets,
        })
    return events


def make_annotations(n: int = 20, seed: int = 7) -> list[dict]:
    rng = random.Random(seed)
    docs = []
    splits = ["train", "train", "train", "val", "test"]
    for i in range(1, n + 1):
        media_id = f"IMG_{i:04d}"
        group = f"batch_{rng.randint(1, 15)}"
        docs.append({
            "_id": media_id,
            "media_id": media_id,
            "filename": f"{group}/{i:06d}.jpg",
            "width": 1920,
            "height": 1080,
            "split": splits[i % len(splits)],
            "source_group": group,
            "source": "TACO_DEMO",
            "schema_version": 2,
            "annotations": [
                {
                    "category_id": rng.randint(0, 59),
                    "original_category": "Plastic film",
                    "class": rng.choice(config.CLASSES),
                    "bbox": {
                        "x": rng.randint(0, 800),
                        "y": rng.randint(0, 600),
                        "width": rng.randint(40, 300),
                        "height": rng.randint(40, 300),
                    },
                }
                for _ in range(rng.randint(1, 4))
            ],
        })
    return docs


def seed(db, n_events: int = 60, with_errors: bool = True) -> dict:
    events = make_events(n_events)
    if with_errors:
        events.append(dict(events[0]))
        events.append({
            "event_id": "EVT_BAD1",
            "batch_id": "BATCH_DEMO_ERR",
            "media_id": "IMG_X",
            "model_version": "YOLO_v1_DEMO",
            "processed_at": utcnow().isoformat(),
            "detections": [{
                "detection_id": "D1",
                "class": "banana",
                "confidence": 0.9,
                "bbox": {"x": 1, "y": 1, "width": 10, "height": 10},
            }],
        })
        events.append({"event_id": "EVT_BAD2", "media_id": "IMG_Y", "processed_at": "not-a-date"})
    result = ingest_service.ingest_many(db, events, source="seed_demo")

    inserted_ann = 0
    for a in make_annotations():
        doc = dict(a, created_at=utcnow())
        if not db.annotations.find_one({"media_id": doc["media_id"]}):
            db.annotations.insert_one(doc)
            inserted_ann += 1
    result["annotations"] = inserted_ann
    return result


def make_live_events(n: int = 5) -> list[dict]:
    """Evenements simules en direct clairement etiquetes DEMO."""
    rng = random.Random()
    now = utcnow()
    out = []
    for _ in range(n):
        eid = uuid.uuid4().hex[:8].upper()
        dets = [
            {
                "detection_id": f"DET_{eid}_{j:02d}",
                "class": rng.choices(config.CLASSES, weights=[45, 10, 15, 15, 15])[0],
                "confidence": round(rng.uniform(0.3, 0.99), 2),
                "bbox": {
                    "x": rng.randint(0, 600),
                    "y": rng.randint(0, 400),
                    "width": rng.randint(30, 250),
                    "height": rng.randint(30, 250),
                },
            }
            for j in range(1, rng.randint(0, 8) + 1)
        ]
        out.append({
            "event_id": f"EVT_LIVE_{eid}",
            "batch_id": "BATCH_LIVE_SIM",
            "media_id": f"IMG_LIVE_{rng.randint(1, 40):03d}",
            "media_type": "image",
            "frame_index": 0,
            "model_version": "YOLO_v1_DEMO",
            "processed_at": now.isoformat(),
            "schema_version": 2,
            "detections": dets,
        })
    return out
