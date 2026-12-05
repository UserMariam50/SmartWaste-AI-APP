"""Integration du modele YOLO (inference reelle ou simulation deterministe pour dev independant)."""
import hashlib
import io
import logging
import random
import uuid
from pathlib import Path

from .. import config
from ..timeutil import utcnow

logger = logging.getLogger("smartwaste.yolo")


class YoloService:
    def __init__(self):
        self._model = None
        self._loaded = False
        self.mock = True

    def _load(self):
        if self._loaded:
            return
        self._loaded = True
        path = Path(config.MODEL_PATH)
        if config.USE_MOCK_MODEL or not path.exists():
            logger.warning(
                "Modele YOLO en mode SIMULATION (mock=%s, poids=%s existe=%s)",
                config.USE_MOCK_MODEL,
                path,
                path.exists(),
            )
            self.mock = True
            return
        try:
            from ultralytics import YOLO

            self._model = YOLO(str(path))
            self.mock = False
            logger.info("Modele YOLO charge : %s", path)
        except Exception:
            logger.exception("Chargement YOLO impossible, bascule en simulation")
            self.mock = True

    @property
    def info(self) -> dict:
        self._load()
        return {
            "mock": self.mock,
            "model_path": config.MODEL_PATH,
            "model_version": "MOCK_SIMULATION" if self.mock else config.MODEL_VERSION,
        }

    def predict(
        self,
        image_bytes: bytes,
        media_id: str | None = None,
        batch_id: str = "BATCH_LIVE_API",
        media_type: str = "image",
        frame_index: int = 0,
    ) -> dict:
        self._load()
        event_id = f"EVT_{uuid.uuid4().hex[:8].upper()}"
        media_id = media_id or f"IMG_{uuid.uuid4().hex[:6].upper()}"
        detections = self._mock_detect(image_bytes) if self.mock else self._real_detect(image_bytes)
        for i, d in enumerate(detections, 1):
            d["detection_id"] = f"DET_{event_id[4:]}_{i:03d}"
        return {
            "event_id": event_id,
            "batch_id": batch_id,
            "media_id": media_id,
            "media_type": media_type,
            "frame_index": frame_index,
            "model_version": "MOCK_SIMULATION" if self.mock else config.MODEL_VERSION,
            "processed_at": utcnow().isoformat(),
            "schema_version": 2,
            "detections": detections,
        }

    def _mock_detect(self, image_bytes: bytes) -> list[dict]:
        rng = random.Random(int(hashlib.sha256(image_bytes).hexdigest(), 16))
        out = []
        for _ in range(rng.randint(0, 7)):
            out.append({
                "class": rng.choice(config.CLASSES),
                "confidence": round(rng.uniform(0.3, 0.99), 2),
                "bbox": {
                    "x": rng.randint(0, 600),
                    "y": rng.randint(0, 400),
                    "width": rng.randint(30, 250),
                    "height": rng.randint(30, 250),
                },
            })
        return out

    def _real_detect(self, image_bytes: bytes) -> list[dict]:
        from PIL import Image

        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        result = self._model.predict(img, conf=config.MODEL_CONF_THRESHOLD, verbose=False)[0]
        out = []
        for box, conf, cls in zip(
            result.boxes.xyxy.tolist(), result.boxes.conf.tolist(), result.boxes.cls.tolist()
        ):
            name = result.names[int(cls)]
            if name not in config.CLASSES:
                name = "other"
            x1, y1, x2, y2 = box
            out.append({
                "class": name,
                "confidence": round(float(conf), 4),
                "bbox": {
                    "x": max(0.0, x1),
                    "y": max(0.0, y1),
                    "width": max(1.0, x2 - x1),
                    "height": max(1.0, y2 - y1),
                },
            })
        return out


yolo_service = YoloService()
