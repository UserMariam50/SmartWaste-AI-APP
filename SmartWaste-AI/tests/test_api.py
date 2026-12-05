"""Tests API FastAPI : auth Admin, endpoints NoSQL, alertes CDC, integration SQL, export CSV, YOLO mock."""
import csv
import io

from conftest import det, make_event


def test_health(client):
    r = client.get("/health").json()
    assert r["status"] == "ok"
    assert r["nosql"]["database"] == "smartwaste_db"
    assert r["sql"]["status"] == "sql_disabled"


def test_auth_login_me_logout_et_protection(client):
    # Sans jeton : acces refuse sur routes protegees
    assert client.post("/admin/backup").status_code == 401
    assert client.get("/quarantine").status_code == 401
    assert client.get("/logs").status_code == 401
    assert client.delete("/events/EVT_T1").status_code == 401

    # Mauvais mot de passe -> 401
    bad = client.post("/auth/login", json={"username": "admin", "password": "wrong"})
    assert bad.status_code == 401

    # Connexion valide
    ok = client.post("/auth/login", json={"username": "admin", "password": "test-admin-secret-2026"})
    assert ok.status_code == 200
    token = ok.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me = client.get("/auth/me", headers=headers)
    assert me.status_code == 200 and me.json()["username"] == "admin" and me.json()["role"] == "admin"

    # Logout revoque le jeton
    assert client.post("/auth/logout", headers=headers).status_code == 200
    assert client.get("/auth/me", headers=headers).status_code == 401


def test_creation_lecture_revue_et_suppression(client, admin_headers):
    r = client.post("/events", json=make_event())
    assert r.status_code == 201 and r.json()["status"] == "inserted"
    assert client.get("/events/EVT_T1").json()["media_id"] == "IMG_T1"
    assert client.get("/events/NOPE").status_code == 404

    # N3 : revue humaine (protegee Admin)
    rev = client.patch(
        "/events/EVT_T1/review",
        json={"reviewer": "mariem", "status": "validated"},
        headers=admin_headers,
    )
    assert rev.status_code == 200 and rev.json()["review"]["status"] == "validated"

    # N7 : high-confidence
    hi = client.get("/events/high-confidence", params={"threshold": 0.8}).json()
    assert hi["total"] == 1

    # N4 : suppression logique par defaut (protegee Admin)
    d = client.delete("/events/EVT_T1", headers=admin_headers)
    assert d.status_code == 200 and d.json()["mode"] == "soft"
    assert client.get("/events/EVT_T1").status_code == 404


def test_evenement_invalide_422_et_quarantaine(client, admin_headers):
    r = client.post("/events", json=make_event(detections=[det(1, "banana")]))
    assert r.status_code == 422
    assert client.get("/quarantine", headers=admin_headers).json()["total"] == 1


def test_doublon_idempotent(client):
    client.post("/events", json=make_event())
    assert client.post("/events", json=make_event()).json()["status"] == "duplicate"
    assert client.get("/events").json()["total"] == 1


def test_filtres_historique(client):
    client.post("/events", json=make_event("E1", "IMG_A", [det(1, "plastic", 0.9)], "2026-11-10T10:00:00"))
    client.post("/events", json=make_event("E2", "IMG_B", [det(1, "paper", 0.5)], "2026-11-15T10:00:00"))
    client.post("/events", json=make_event("E3", "IMG_C", [det(1, "glass", 0.95)], "2026-11-18T10:00:00"))
    ids = lambda **p: sorted(e["event_id"] for e in client.get("/events", params=p).json()["items"])
    assert ids() == ["E1", "E2", "E3"]
    assert ids(**{"class": "paper"}) == ["E2"]
    assert ids(min_confidence=0.9) == ["E1", "E3"]
    assert ids(media_id="IMG_A") == ["E1"]
    assert ids(date_from="2026-11-14T00:00:00", date_to="2026-11-16T00:00:00") == ["E2"]
    assert ids(alert_only="true") == ["E1"]
    assert ids(**{"class": "paper", "min_confidence": 0.9}) == []
    page = client.get("/events", params={"limit": 2, "skip": 0}).json()
    assert page["total"] == 3 and len(page["items"]) == 2


def test_alertes_cdc_statuts(client, admin_headers):
    client.post("/events", json=make_event(detections=[det(1, "plastic", 0.95)]))
    alerts = client.get("/alerts", params={"status": "nouvelle"}).json()
    assert alerts["total"] == 1
    aid = alerts["items"][0]["alert_id"]

    assert client.patch(f"/alerts/{aid}/ack").status_code == 401

    fp = client.patch(
        f"/alerts/{aid}/status",
        json={"status": "faux_positif"},
        headers=admin_headers,
    )
    assert fp.status_code == 200 and fp.json()["status"] == "faux_positif"

    client.patch(f"/alerts/{aid}/status", json={"status": "nouvelle"}, headers=admin_headers)
    assert client.patch(f"/alerts/{aid}/ack", headers=admin_headers).status_code == 200
    assert client.patch(f"/alerts/{aid}/ack", headers=admin_headers).status_code == 404
    assert client.get("/alerts", params={"status": "nouvelle"}).json()["total"] == 0


def test_stats_et_n5_n6(client):
    client.post("/events", json=make_event("E1", detections=[det(1, "plastic", 0.9), det(2, "paper", 0.6)]))
    assert client.get("/stats/summary").json()["detections"] == 2
    assert {r["class"] for r in client.get("/stats/by-class").json()} == {"plastic", "paper"}
    assert len(client.get("/stats/n5-by-class-model").json()) == 2
    assert sum(b["count"] for b in client.get("/stats/n6-confidence-buckets").json()) == 2
    assert len(client.get("/stats/timeline").json()) == 1


def test_integration_frontiere_sql(client):
    st_res = client.get("/integration/status").json()
    assert st_res["connected"] is False and st_res["owner"] == "Module SQL"
    rec = client.get("/integration/reconcile").json()
    assert rec["reconciliation"]["mode"] == "nosql_only_until_sql_connected"
    contract = client.get("/integration/contract").json()
    assert "event_id" in contract["shared_identifiers"]


def test_export_csv(client):
    client.post("/events", json=make_event("E1", detections=[det(1, "plastic", 0.9), det(2, "paper", 0.6)]))
    client.post("/events", json=make_event("E2", detections=[]))
    r = client.get("/export/events.csv")
    assert r.status_code == 200 and "text/csv" in r.headers["content-type"]
    rows = list(csv.DictReader(io.StringIO(r.text.lstrip("\ufeff"))))
    assert len(rows) == 3
    assert {"event_id", "batch_id", "class", "confidence", "bbox_x"} <= set(rows[0])
    filtered = client.get("/export/events.csv", params={"class": "paper"}).text.lstrip("\ufeff")
    assert len(list(csv.DictReader(io.StringIO(filtered)))) == 1


def test_annotations_crud(client, admin_headers):
    body = {
        "media_id": "IMG_1",
        "filename": "a.jpg",
        "width": 100,
        "height": 100,
        "split": "val",
        "source_group": "batch_1",
        "annotations": [{"class": "plastic", "bbox": {"x": 1, "y": 1, "width": 5, "height": 5}}],
    }
    assert client.post("/annotations", json=body, headers=admin_headers).status_code == 201
    assert client.post("/annotations", json=body, headers=admin_headers).status_code == 409
    body["annotations"][0]["class"] = "glass"
    assert client.put("/annotations/IMG_1", json=body, headers=admin_headers).status_code == 200
    assert client.get("/annotations/IMG_1").json()["annotations"][0]["class"] == "glass"
    assert client.delete("/annotations/IMG_1", headers=admin_headers).status_code == 200
    assert client.get("/annotations/IMG_1").status_code == 404


def test_predict_mock_deterministe(client):
    img = b"\x89PNG fake image bytes"
    r1 = client.post("/predict", files={"file": ("photo.png", img, "image/png")})
    r2 = client.post("/predict", files={"file": ("photo.png", img, "image/png")})
    assert r1.status_code == 201 and r1.json()["model"]["mock"] is True
    d1 = [(d["class"], d["confidence"]) for d in r1.json()["event"]["detections"]]
    d2 = [(d["class"], d["confidence"]) for d in r2.json()["event"]["detections"]]
    assert d1 == d2
    assert client.post("/predict", files={"file": ("x.txt", b"hello", "text/plain")}).status_code == 415


def test_logs_backup_et_restore(client, admin_headers, tmp_path, monkeypatch):
    client.post("/events", json=make_event())
    assert client.get("/logs", headers=admin_headers).json()["items"]
    from backend import config

    monkeypatch.setattr(config, "BACKUP_DIR", str(tmp_path))
    bk = client.post("/admin/backup", headers=admin_headers).json()
    assert bk["counts"]["frame_events"] == 1
    client.delete("/events/EVT_T1", params={"soft": "false"}, headers=admin_headers)
    assert client.get("/events").json()["total"] == 0
    rest = client.post("/admin/restore", params={"path": bk["path"]}, headers=admin_headers).json()
    assert rest["counts"]["frame_events"] == 1
    assert client.get("/events").json()["total"] == 1


def _seed(client, admin_headers, n=20):
    assert client.post("/admin/seed", params={"n": n}, headers=admin_headers).status_code == 200


def test_stats_data_science(client, admin_headers):
    _seed(client, admin_headers)
    cd = client.get("/stats/confidence-distribution").json()
    assert cd and all(0 <= r["bin_start"] < 1 for r in cd)
    assert sum(r["count"] for r in cd) == client.get("/stats/summary").json()["detections"]
    cm = client.get("/stats/class-metrics").json()
    assert all(0 <= r["std_confidence"] <= 0.5 and r["avg_area"] > 0 for r in cm)
    assert len(client.get("/stats/hourly").json()) == 24
    assert client.get("/stats/heatmap").json()
    assert client.get("/stats/detections-per-event").json()
    assert client.get("/stats/model-versions").json()[0]["model_version"] == "YOLO_v1_DEMO"
    assert client.get("/stats/annotations").json()["images"] > 0
    cons = client.get("/stats/consistency").json()
    assert cons["detection_count_mismatch"] == [] and 0 <= cons["coverage"] <= 1
    sample = client.get("/stats/detections-sample", params={"limit": 50}).json()
    assert len(sample) == 50 and {"class", "confidence", "area"} <= set(sample[0])


def test_simulation_config_metrics(client, admin_headers):
    r = client.post("/admin/simulate", params={"n": 8}, headers=admin_headers).json()
    assert r["inserted"] == 8
    cfg = client.get("/config").json()
    assert cfg["classes"] and cfg["alert_rules"]["density_threshold"] >= 1
    assert cfg["alert_rules"]["target_classes"] == ["plastic"]
    m = client.get("/model/metrics").json()
    assert "YOLOv8n (nano - reference)" in m["models"] and m["demo"] is True


def test_auth_revocation_persistante_et_bruteforce(client, db):
    from backend.services import auth_service

    # 1. Connexion + logout -> jti enregistre dans MongoDB (revoked_tokens)
    ok = client.post("/auth/login", json={"username": "admin", "password": "test-admin-secret-2026"})
    assert ok.status_code == 200
    headers = {"Authorization": f"Bearer {ok.json()['access_token']}"}
    assert client.post("/auth/logout", headers=headers).status_code == 200
    assert db.revoked_tokens.count_documents({}) == 1

    # Memes apres vidage du cache memoire (simulation redemarrage), le jeton reste revoque via MongoDB
    auth_service._REVOKED_JTIS.clear()
    assert client.get("/auth/me", headers=headers).status_code == 401

    # 2. Anti-bruteforce : 5 echecs -> 6e tentative bloquee en HTTP 429
    for _ in range(5):
        r = client.post("/auth/login", json={"username": "admin", "password": "wrong-password"})
        assert r.status_code == 401
    blocked = client.post("/auth/login", json={"username": "admin", "password": "test-admin-secret-2026"})
    assert blocked.status_code == 429


def test_quarantine_discard_et_filtre_batch(client, admin_headers):
    # Quarantaine + discard
    bad = client.post("/events", json=make_event(detections=[det(1, "invalid_class")]))
    assert bad.status_code == 422
    q_items = client.get("/quarantine", headers=admin_headers).json()["items"]
    assert len(q_items) == 1
    qid = q_items[0]["id"]
    assert client.post(f"/quarantine/{qid}/discard", headers=admin_headers).status_code == 200
    assert client.get("/quarantine", headers=admin_headers).json()["total"] == 0

    # Filtre batch_id sur GET /events
    client.post("/events", json=make_event("E_B1", "IMG_1", batch_id="BATCH_ALPHA"))
    client.post("/events", json=make_event("E_B2", "IMG_2", batch_id="BATCH_BETA"))
    res = client.get("/events", params={"batch_id": "BATCH_ALPHA"}).json()
    assert res["total"] == 1 and res["items"][0]["event_id"] == "E_B1"


def test_web_portal_et_summary_vide(client):
    # Base vide ne doit pas lever TypeError sur /stats/summary
    s = client.get("/stats/summary")
    assert s.status_code == 200 and s.json()["avg_confidence"] == 0.0

    # Portail Web SPA servi directement par FastAPI
    home = client.get("/")
    assert home.status_code == 200 and "SmartWaste AI" in home.text
    assert client.get("/static/styles.css").status_code == 200
    assert client.get("/static/i18n.js").status_code == 200
    assert client.get("/static/app.js").status_code == 200
