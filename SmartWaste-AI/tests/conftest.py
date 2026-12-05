import os
import sys
from pathlib import Path

# Mode memoire : aucun serveur MongoDB requis pour les tests
os.environ["MONGO_URI"] = "mongomock://"
os.environ["MONGO_DB"] = "smartwaste_db"
os.environ["USE_MOCK_MODEL"] = "true"
os.environ["SEED_DEMO_ON_START"] = "false"
os.environ["LOG_FILE"] = str(Path(__file__).parent / "_test.log")
os.environ["AUTH_REQUIRED"] = "true"
os.environ["ADMIN_USERNAME"] = "admin"
os.environ["ADMIN_PASSWORD"] = "test-admin-secret-2026"
os.environ["AUTH_SECRET_KEY"] = "test-hmac-secret-key-for-pytest"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from backend.nosql.connection import get_db, init_db  # noqa: E402
from backend.services.auth_service import reset_auth_state  # noqa: E402


@pytest.fixture()
def db():
    reset_auth_state()
    d = get_db()
    for name in d.list_collection_names():
        d[name].drop()
    init_db(d)
    return d


@pytest.fixture()
def client(db):
    from fastapi.testclient import TestClient

    from backend.app import app

    with TestClient(app) as c:
        yield c


@pytest.fixture()
def admin_headers(client):
    r = client.post("/auth/login", json={"username": "admin", "password": "test-admin-secret-2026"})
    assert r.status_code == 200
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def make_event(
    event_id="EVT_T1",
    media_id="IMG_T1",
    detections=None,
    processed_at="2026-11-19T10:30:00",
    media_type="image",
    frame_index=0,
    batch_id="BATCH_TEST",
):
    if detections is None:
        detections = [{
            "detection_id": f"{event_id}_D1",
            "class": "plastic",
            "confidence": 0.92,
            "bbox": {"x": 120, "y": 80, "width": 200, "height": 150},
        }]
    return {
        "event_id": event_id,
        "batch_id": batch_id,
        "media_id": media_id,
        "media_type": media_type,
        "frame_index": frame_index,
        "model_version": "YOLO_v1",
        "processed_at": processed_at,
        "schema_version": 2,
        "detections": detections,
    }


def det(i, cls="plastic", conf=0.9):
    return {
        "detection_id": f"D{i}",
        "class": cls,
        "confidence": conf,
        "bbox": {"x": 1, "y": 1, "width": 10, "height": 10},
    }
