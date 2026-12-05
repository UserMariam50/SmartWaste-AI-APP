"""Controleur Annotations de reference (collection MongoDB annotations)."""
from fastapi import HTTPException
from pymongo.errors import DuplicateKeyError

from ..nosql.schemas import AnnotationDoc
from ..timeutil import utcnow


def create_annotation(db, body: AnnotationDoc) -> dict:
    doc = body.model_dump(by_alias=True)
    doc["_id"] = body.media_id
    doc["created_at"] = utcnow()
    try:
        db.annotations.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(409, f"media_id '{body.media_id}' deja annote")
    return {"status": "inserted", "media_id": body.media_id}


def list_annotations(db, class_name: str | None = None, split: str | None = None, skip: int = 0, limit: int = 50) -> dict:
    q: dict = {}
    if class_name:
        q["annotations.class"] = class_name
    if split:
        q["split"] = split
    return {
        "total": db.annotations.count_documents(q),
        "items": list(db.annotations.find(q, {"_id": 0}).skip(skip).limit(limit)),
    }


def get_annotation(db, media_id: str) -> dict:
    doc = db.annotations.find_one({"media_id": media_id}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Annotation introuvable")
    return doc


def replace_annotation(db, media_id: str, body: AnnotationDoc) -> dict:
    if body.media_id != media_id:
        raise HTTPException(400, "media_id du corps different de celui de l'URL")
    doc = body.model_dump(by_alias=True)
    res = db.annotations.update_one({"media_id": media_id}, {"$set": doc})
    if res.matched_count == 0:
        raise HTTPException(404, "Annotation introuvable")
    return {"status": "updated", "media_id": media_id}


def delete_annotation(db, media_id: str) -> dict:
    res = db.annotations.delete_one({"media_id": media_id})
    if res.deleted_count == 0:
        raise HTTPException(404, "Annotation introuvable")
    return {"status": "deleted", "media_id": media_id}
