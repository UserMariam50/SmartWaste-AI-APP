"""Sauvegarde / restauration MongoDB en JSON (MR12). Fonctionne avec MongoDB et mongomock."""
import os
from datetime import datetime

from bson import json_util

from .. import config
from ..timeutil import utcnow

COLLECTIONS = ["annotations", "frame_events", "alerts", "processing_logs", "quarantine"]


def backup(db, backup_dir: str | None = None) -> dict:
    root = backup_dir or config.BACKUP_DIR
    target = os.path.join(root, utcnow().strftime("%Y%m%d_%H%M%S"))
    os.makedirs(target, exist_ok=True)
    counts = {}
    for name in COLLECTIONS:
        n = 0
        with open(os.path.join(target, f"{name}.jsonl"), "w", encoding="utf-8") as f:
            for doc in db[name].find({}):
                f.write(json_util.dumps(doc) + "\n")
                n += 1
        counts[name] = n
    return {"path": target, "counts": counts}


def restore(db, path: str, drop: bool = True) -> dict:
    counts = {}
    for name in COLLECTIONS:
        file = os.path.join(path, f"{name}.jsonl")
        if not os.path.exists(file):
            continue
        if drop:
            db[name].delete_many({})
        docs = []
        with open(file, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    docs.append(json_util.loads(line))
        if docs:
            db[name].insert_many(docs)
        counts[name] = len(docs)
    return {"path": path, "counts": counts}
