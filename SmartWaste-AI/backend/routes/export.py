from datetime import datetime

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from ..controllers import export_controller
from ..nosql.connection import get_db

router = APIRouter(prefix="/export", tags=["Export CSV"])


def _csv_response(generator, filename: str) -> StreamingResponse:
    return StreamingResponse(
        generator,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/events.csv")
def export_events(
    class_name: str | None = Query(None, alias="class"),
    min_confidence: float | None = Query(None, ge=0, le=1),
    media_id: str | None = None,
    model_version: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    alert_only: bool | None = None,
):
    gen = export_controller.export_events(
        get_db(), class_name, min_confidence, media_id, model_version, date_from, date_to, alert_only
    )
    return _csv_response(gen, "smartwaste_events.csv")


@router.get("/alerts.csv")
def export_alerts(
    status: str | None = Query(None, pattern="^(nouvelle|acquittée|faux_positif|open|acknowledged|false_positive)$"),
):
    return _csv_response(export_controller.export_alerts(get_db(), status), "smartwaste_alerts.csv")
