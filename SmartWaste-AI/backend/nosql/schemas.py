"""Contrats d'echange JSON et modeles de validation Pydantic (Partie Mariem / CDC Sections 8 et 9)."""
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .. import config

ALERT_STATUSES = ("nouvelle", "acquittée", "faux_positif")
ALERT_RULES = (
    "TARGET_CLASS_CONFIDENCE",
    "VIDEO_PERSISTENCE",
    "HIGH_DENSITY",
    "HAZARD_CLASS",
    "LOW_CONFIDENCE",
)


def _to_naive_utc(dt: datetime) -> datetime:
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


class BBox(BaseModel):
    x: float = Field(ge=0)
    y: float = Field(ge=0)
    width: float = Field(gt=0)
    height: float = Field(gt=0)


class Detection(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    detection_id: str = Field(min_length=1)
    class_name: str = Field(alias="class")
    confidence: float = Field(ge=0, le=1)
    bbox: BBox

    @field_validator("class_name")
    @classmethod
    def _known_class(cls, v: str) -> str:
        if v not in config.CLASSES:
            raise ValueError(f"classe inconnue '{v}' (attendu : {config.CLASSES})")
        return v


class FrameEvent(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    event_id: str = Field(min_length=1)
    batch_id: str = Field(default="BATCH_DEFAULT", min_length=1)
    media_id: str = Field(min_length=1)
    media_type: Literal["image", "video"] = "image"
    frame_index: int = Field(default=0, ge=0)
    model_version: str = Field(min_length=1)
    processed_at: datetime
    detections: list[Detection] = []
    schema_version: int = Field(default=2, ge=1)

    @field_validator("processed_at")
    @classmethod
    def _utc(cls, v: datetime) -> datetime:
        return _to_naive_utc(v)

    @model_validator(mode="after")
    def _unique_detection_ids(self):
        ids = [d.detection_id for d in self.detections]
        if len(ids) != len(set(ids)):
            raise ValueError("detection_id en double dans le meme evenement")
        return self


class AnnotationItem(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    category_id: int | None = None
    original_category: str | None = None
    class_name: str = Field(alias="class")
    bbox: BBox

    @field_validator("class_name")
    @classmethod
    def _known_class(cls, v: str) -> str:
        if v not in config.CLASSES:
            raise ValueError(f"classe inconnue '{v}'")
        return v


class AnnotationDoc(BaseModel):
    media_id: str = Field(min_length=1)
    filename: str
    width: int = Field(ge=1)
    height: int = Field(ge=1)
    split: Literal["train", "val", "test"] = "train"
    source_group: str = "default"
    source: str = "TACO"
    schema_version: int = Field(default=2, ge=1)
    annotations: list[AnnotationItem] = []


class ReviewPayload(BaseModel):
    """N3 - Ajout d'une correction ou d'une revue humaine sur un evenement."""

    reviewer: str = Field(min_length=1)
    status: Literal["validated", "corrected", "rejected"] = "validated"
    comment: str | None = None
    corrected_class: str | None = None

    @field_validator("corrected_class")
    @classmethod
    def _valid_corrected_class(cls, v: str | None) -> str | None:
        if v is not None and v not in config.CLASSES:
            raise ValueError(f"classe corrigee inconnue '{v}'")
        return v


class AlertStatusUpdate(BaseModel):
    """Mise a jour du statut d'une alerte selon CDC Section 7.2 et 11.2."""

    status: Literal["nouvelle", "acquittée", "faux_positif"]
    reviewed_by: str | None = None
    comment: str | None = None
