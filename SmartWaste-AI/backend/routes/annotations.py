from fastapi import APIRouter, Depends, Query

from ..controllers import annotations_controller
from ..nosql.connection import get_db
from ..nosql.schemas import AnnotationDoc
from ..services.auth_service import require_admin

router = APIRouter(prefix="/annotations", tags=["Annotations (NoSQL)"])


@router.post("", status_code=201)
def create_annotation(body: AnnotationDoc, _admin: dict = Depends(require_admin)):
    return annotations_controller.create_annotation(get_db(), body)


@router.get("")
def list_annotations(
    class_name: str | None = Query(None, alias="class"),
    split: str | None = Query(None, pattern="^(train|val|test)$"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=500),
):
    return annotations_controller.list_annotations(get_db(), class_name=class_name, split=split, skip=skip, limit=limit)


@router.get("/{media_id}")
def get_annotation(media_id: str):
    return annotations_controller.get_annotation(get_db(), media_id)


@router.put("/{media_id}")
def replace_annotations(media_id: str, body: AnnotationDoc, _admin: dict = Depends(require_admin)):
    return annotations_controller.replace_annotation(get_db(), media_id, body)


@router.delete("/{media_id}")
def delete_annotation(media_id: str, _admin: dict = Depends(require_admin)):
    return annotations_controller.delete_annotation(get_db(), media_id)
