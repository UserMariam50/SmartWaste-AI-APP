from fastapi import APIRouter, Depends, File, Query, UploadFile

from ..controllers import admin_controller
from ..nosql.connection import get_db
from ..services.auth_service import require_admin
from ..services.yolo_service import yolo_service

router = APIRouter(tags=["Administration & IA"])


@router.get("/model")
def model_info():
    return yolo_service.info


@router.post("/predict", status_code=201)
async def predict(
    file: UploadFile = File(...),
    media_id: str | None = None,
    batch_id: str = Query("BATCH_LIVE_API"),
    media_type: str = Query("image", pattern="^(image|video)$"),
    frame_index: int = Query(0, ge=0),
):
    return await admin_controller.predict_image(
        get_db(),
        file,
        media_id=media_id,
        batch_id=batch_id,
        media_type=media_type,
        frame_index=frame_index,
    )


@router.get("/quarantine")
def list_quarantine(
    status: str = Query("pending", pattern="^(pending|retried|discarded)$"),
    limit: int = Query(50, ge=1, le=500),
    _admin: dict = Depends(require_admin),
):
    return admin_controller.list_quarantine(get_db(), status=status, limit=limit)


@router.post("/quarantine/{qid}/retry")
def retry_quarantine(qid: str, _admin: dict = Depends(require_admin)):
    return admin_controller.retry_quarantine(get_db(), qid)


@router.post("/quarantine/{qid}/discard")
def discard_quarantine(qid: str, _admin: dict = Depends(require_admin)):
    return admin_controller.discard_quarantine(get_db(), qid)


@router.get("/logs")
def list_logs(
    level: str | None = Query(None, pattern="^(DEBUG|INFO|WARNING|ERROR|CRITICAL)$"),
    batch_id: str | None = None,
    limit: int = Query(100, ge=1, le=1000),
    _admin: dict = Depends(require_admin),
):
    return admin_controller.list_logs(get_db(), level=level, batch_id=batch_id, limit=limit)


@router.post("/admin/backup")
def make_backup(_admin: dict = Depends(require_admin)):
    return admin_controller.make_backup(get_db())


@router.post("/admin/restore")
def restore_backup(path: str = Query(...), drop: bool = Query(True), _admin: dict = Depends(require_admin)):
    return admin_controller.restore_backup(get_db(), path=path, drop=drop)


@router.post("/admin/migrate-schema")
def migrate_schema(_admin: dict = Depends(require_admin)):
    """Evolution schema_version 1 -> 2 (CDC Section 8.4)."""
    return admin_controller.migrate_schema(get_db())


@router.post("/admin/simulate")
def simulate(n: int = Query(5, ge=1, le=200), _admin: dict = Depends(require_admin)):
    return admin_controller.simulate(get_db(), n=n)


@router.post("/admin/seed")
def seed_demo(n: int = Query(60, ge=1, le=1000), _admin: dict = Depends(require_admin)):
    return admin_controller.seed_demo(get_db(), n=n)


@router.get("/config")
def get_config():
    return admin_controller.get_config()


@router.get("/model/metrics")
def model_metrics():
    return admin_controller.model_metrics(get_db())
