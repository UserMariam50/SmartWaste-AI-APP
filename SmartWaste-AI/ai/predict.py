from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Iterator

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ai.config import BASELINE_RUN, CANDIDATE_RUN, CLASSES, best_weights  # noqa: E402

VIDEO_EXT = {".mp4", ".avi", ".mov", ".mkv", ".webm"}


def default_weights() -> Path:
    """Candidate si elle existe, sinon la référence."""
    for run in (CANDIDATE_RUN, BASELINE_RUN):
        p = best_weights(run)
        if p.exists():
            return p
    raise FileNotFoundError("Aucun best.pt trouvé dans ai/models/. Entraînez un modèle (ai/train.py) "
                            "ou passez weights=... explicitement.")


class Detector:
    def __init__(self, weights: str | Path | None = None, imgsz: int = 640, device: str | None = None):
        from ultralytics import YOLO

        self.weights = Path(weights) if weights else default_weights()
        self.model = YOLO(str(self.weights))
        self.imgsz = imgsz
        self.device = device
        self.model_version = self.weights.parent.parent.name  # nom du run, ex. yolo11s_candidate

    def _detections(self, result) -> list[dict]:
        out = []
        b = result.boxes
        if b is None or len(b) == 0:
            return out
        order = b.conf.argsort(descending=True)
        for rank, i in enumerate(order.tolist(), start=1):
            cid = int(b.cls[i])
            out.append({
                "rank": rank,
                "class_id": cid,
                "class_name": CLASSES[cid] if cid < len(CLASSES) else str(cid),
                "confidence": round(float(b.conf[i]), 4),
                "bbox_xyxy": [round(float(v), 1) for v in b.xyxy[i].tolist()],
                "bbox_xywhn": [round(float(v), 6) for v in b.xywhn[i].tolist()],
            })
        return out

    def _predict(self, source, conf: float):
        kw = dict(conf=conf, imgsz=self.imgsz, verbose=False)
        if self.device is not None:
            kw["device"] = self.device
        return self.model.predict(source, **kw)

    def predict_image(self, source: str | Path, conf: float = 0.25, save_annotated: str | Path | None = None) -> dict:
        r = self._predict(str(source), conf)[0]
        if save_annotated:
            import cv2
            Path(save_annotated).parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(save_annotated), r.plot())
        h, w = r.orig_shape
        return {"source": str(source), "media_type": "image", "frame_index": 0, "width": w, "height": h,
                "model_version": self.model_version, "detections": self._detections(r)}

    def predict_video(self, source: str | Path, conf: float = 0.25, every_n: int = 5,
                      max_frames: int | None = None) -> Iterator[dict]:
        """Génère un résultat par trame échantillonnée (1 trame sur `every_n`)."""
        import cv2

        cap = cv2.VideoCapture(str(source))
        if not cap.isOpened():
            raise ValueError(f"Vidéo illisible : {source}")
        idx = done = 0
        try:
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                if idx % every_n == 0:
                    r = self._predict(frame, conf)[0]
                    h, w = r.orig_shape
                    yield {"source": str(source), "media_type": "video", "frame_index": idx, "width": w,
                           "height": h, "model_version": self.model_version, "detections": self._detections(r)}
                    done += 1
                    if max_frames and done >= max_frames:
                        break
                idx += 1
        finally:
            cap.release()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", required=True, help="image ou vidéo")
    ap.add_argument("--weights", default=None)
    ap.add_argument("--conf", type=float, default=0.25)
    ap.add_argument("--every-n", type=int, default=5, help="vidéo : 1 trame sur N")
    ap.add_argument("--max-frames", type=int, default=None)
    ap.add_argument("--save-annotated", action="store_true", help="image : enregistre l'image annotée à côté")
    ap.add_argument("--json", default=None, help="fichier de sortie JSON (sinon affichage)")
    ap.add_argument("--device", default=None)
    args = ap.parse_args()

    det = Detector(args.weights, device=args.device)
    src = Path(args.source)
    if src.suffix.lower() in VIDEO_EXT:
        results = list(det.predict_video(src, args.conf, args.every_n, args.max_frames))
    else:
        ann = src.with_name(src.stem + "_annotated.jpg") if args.save_annotated else None
        results = [det.predict_image(src, args.conf, ann)]
    text = json.dumps(results, indent=2, ensure_ascii=False)
    if args.json:
        Path(args.json).write_text(text, encoding="utf-8")
        print(f"{len(results)} résultat(s) -> {args.json}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
