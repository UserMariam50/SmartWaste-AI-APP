from fastapi import APIRouter, Depends, Query

from ..controllers import alerts_controller
from ..nosql.connection import get_db
from ..nosql.schemas import AlertStatusUpdate
from ..services.auth_service import require_admin

router = APIRouter(prefix="/alerts", tags=["Alertes"])


@router.get("")
def list_alerts(
    status: str | None = Query(None, pattern="^(nouvelle|acquittée|faux_positif|open|acknowledged|false_positive)$"),
    severity: str | None = Query(None, pattern="^(info|warning|critical)$"),
    rule: str | None = None,
    media_id: str | None = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=500),
):
    return alerts_controller.list_alerts(
        get_db(), status=status, severity=severity, rule=rule, media_id=media_id, skip=skip, limit=limit
    )


@router.patch("/{alert_id}/status")
def update_status(alert_id: str, body: AlertStatusUpdate, admin: dict = Depends(require_admin)):
    """Met a jour le statut d'une alerte (nouvelle, acquittee, faux_positif) — Admin requis."""
    if not body.reviewed_by:
        body.reviewed_by = admin.get("sub")
    return alerts_controller.update_alert_status(get_db(), alert_id, body)


@router.patch("/{alert_id}/ack")
def acknowledge(alert_id: str, _admin: dict = Depends(require_admin)):
    return alerts_controller.acknowledge_alert(get_db(), alert_id)


@router.post("/ack-all")
def acknowledge_all(_admin: dict = Depends(require_admin)):
    return alerts_controller.acknowledge_all(get_db())
