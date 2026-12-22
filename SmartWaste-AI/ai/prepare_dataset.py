
from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd  # noqa: E402
from PIL import Image, ImageOps  # noqa: E402

from ai import taco_utils as tu  # noqa: E402
from ai.config import (  # noqa: E402
    ANNOTATIONS_JSON, CLASS_TO_ID, CLASSES, DATASET_YAML, PROCESSED_DIR, RAW_IMAGES_DIR, SEED, SPLITS,
)

SCHEMA_VERSION = 1  # version du format des documents `annotations` MongoDB


def write_dataset_yaml(path: Path = DATASET_YAML, root: Path = PROCESSED_DIR,
                       train: str = "images/train") -> Path:
    """Écrit le fichier dataset.yaml (chemin absolu : Ultralytics l'exige)."""
    lines = [
        "# Généré par ai/prepare_dataset.py - ne pas éditer à la main.",
        f"path: {Path(root).resolve().as_posix()}",
        f"train: {train}",
        "val: images/val",
        "test: images/test",
        "names:",
        *[f"  {i}: {n}" for i, n in enumerate(CLASSES)],
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def list_available_files() -> set[str]:
    if not RAW_IMAGES_DIR.exists():
        return set()
    return {p.relative_to(RAW_IMAGES_DIR).as_posix() for p in RAW_IMAGES_DIR.rglob("*")
            if p.suffix.lower() in {".jpg", ".jpeg", ".png"}}


def dims_compatible(actual: tuple[int, int], expected: tuple[int, int], tol: float = 0.01) -> bool:
    """Même proportions (à 1 % près) : l'image peut être une vignette, pas une version pivotée."""
    aw, ah = actual
    ew, eh = expected
    return abs(aw / ah - ew / eh) <= tol * (ew / eh)


def export_image(src: Path, dst: Path, max_side: int) -> tuple[int, int]:
    """Copie l'image en appliquant l'orientation EXIF et un redimensionnement optionnel.

    Les annotations TACO correspondent à l'image *redressée* : on « cuit » donc
    l'orientation dans le fichier. Retourne les dimensions finales (largeur, hauteur).
    """
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        if max_side and max(im.size) > max_side:
            im.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        dst.parent.mkdir(parents=True, exist_ok=True)
        im.save(dst, "JPEG", quality=95)
        return im.size


def actual_size(path: Path) -> tuple[int, int] | None:
    try:
        with Image.open(path) as im:
            return ImageOps.exif_transpose(im).size
    except Exception:
        return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="n'écrit aucune image (statistiques et split seulement)")
    ap.add_argument("--max-side", type=int, default=1280, help="côté max en pixels (0 = ne pas redimensionner)")
    ap.add_argument("--keep-empty", action="store_true",
                    help="garder les images sans annotation retenue (fond). Par défaut elles sont écartées.")
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--clean-output", action="store_true", help="vider data/processed avant d'écrire")
    args = ap.parse_args()

    if not ANNOTATIONS_JSON.exists():
        print("annotations.json introuvable : lancez d'abord `python ai/download_taco.py`.")
        return 1

    coco = tu.load_coco(ANNOTATIONS_JSON)
    images, anns = tu.coco_to_frames(coco)

    # ---- indicateurs AVANT traitement -------------------------------------
    before = tu.quality_indicators(images, anns, class_col="category_name")
    available = None if args.dry_run else list_available_files()
    missing_images = 0 if available is None else int((~images["file_name"].isin(available)).sum())
    before["images_missing_on_disk"] = missing_images

    # ---- nettoyage + regroupement -----------------------------------------
    kept, rejected, kept_images = tu.clean_annotations(images, anns, available_files=available)

    # ---- contrôle des dimensions réelles (images présentes) ----------------
    dim_mismatch: list[str] = []
    if available is not None:
        bad_ids = []
        for r in kept_images.itertuples(index=False):
            size = actual_size(RAW_IMAGES_DIR / r.file_name)
            if size is None or not dims_compatible(size, (r.width, r.height)):
                bad_ids.append(r.image_id)
                dim_mismatch.append(r.file_name)
        if bad_ids:
            extra = kept[kept["image_id"].isin(bad_ids)].assign(reason="image_dimension_mismatch")
            rejected = pd.concat([rejected, extra], ignore_index=True)
            kept = kept[~kept["image_id"].isin(bad_ids)].reset_index(drop=True)
            kept_images = kept_images[~kept_images["image_id"].isin(bad_ids)].reset_index(drop=True)

    if args.keep_empty:
        empty_ids = set(images["image_id"]) - set(kept["image_id"])
        if available is not None:
            empty_ids = {i for i in empty_ids if images.loc[images.image_id == i, "file_name"].iloc[0] in available}
        kept_images = pd.concat([kept_images, images[images["image_id"].isin(empty_ids)]], ignore_index=True)
    images_dropped_no_ann = int(len(images) - len(kept_images)) - missing_images
    if kept.empty:
        print("Aucune annotation conservée (images absentes ?). Lancez download_taco.py ou utilisez --dry-run.")
        return 1

    # ---- découpage par groupe d'origine (aucune fuite) --------------------
    split_of_group = tu.group_split(kept_images, kept, seed=args.seed)
    kept_images = kept_images.assign(split=kept_images["source_group"].map(split_of_group))
    summary = tu.split_summary(kept_images, kept, split_of_group)
    leak = (kept_images.groupby("source_group")["split"].nunique() > 1).any()
    assert not leak, "Fuite : un groupe d'origine est réparti sur plusieurs sous-ensembles"

    # ---- indicateurs APRÈS traitement -------------------------------------
    after = tu.quality_indicators(kept_images, kept, class_col="class_name")

    # ---- écriture ----------------------------------------------------------
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    if args.clean_output and not args.dry_run:
        for sub in ("images", "labels"):
            shutil.rmtree(PROCESSED_DIR / sub, ignore_errors=True)

    final_sizes: dict[int, tuple[int, int]] = {}
    if not args.dry_run:
        for im in kept_images.itertuples(index=False):
            dst = PROCESSED_DIR / "images" / im.split / (Path(im.file_name).parent.name + "_" + Path(im.file_name).stem + ".jpg")
            final_sizes[im.image_id] = export_image(RAW_IMAGES_DIR / im.file_name, dst, args.max_side)

    # étiquettes YOLO (coordonnées normalisées par les dimensions du JSON : les
    # proportions sont identiques à celles de l'image exportée)
    by_img = {k: g for k, g in kept.groupby("image_id")}
    for im in kept_images.itertuples(index=False):
        stem = Path(im.file_name).parent.name + "_" + Path(im.file_name).stem
        lines = []
        if im.image_id in by_img:
            for a in by_img[im.image_id].itertuples(index=False):
                lines.append(tu.to_yolo_line(CLASS_TO_ID[a.class_name], (a.x, a.y, a.w, a.h), im.width, im.height))
        if not args.dry_run:
            lab = PROCESSED_DIR / "labels" / im.split / f"{stem}.txt"
            lab.parent.mkdir(parents=True, exist_ok=True)
            lab.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")

    manifest = kept_images.assign(
        media_id=kept_images["image_id"],
        yolo_name=[Path(f).parent.name + "_" + Path(f).stem for f in kept_images["file_name"]],
        n_annotations=kept_images["image_id"].map(kept.groupby("image_id").size()).fillna(0).astype(int),
    )[["media_id", "file_name", "yolo_name", "width", "height", "split", "source_group", "n_annotations", "url"]]
    manifest.sort_values("media_id").to_csv(PROCESSED_DIR / "split_manifest.csv", index=False)
    kept.drop(columns=["category_id"], errors="ignore").to_csv(PROCESSED_DIR / "annotations_clean.csv", index=False)
    rejected.to_csv(PROCESSED_DIR / "rejected_annotations.csv", index=False)

    # documents MongoDB (un par image) : _id = media_id, schéma v1
    with open(PROCESSED_DIR / "annotations_docs.jsonl", "w", encoding="utf-8") as f:
        for im in kept_images.sort_values("image_id").itertuples(index=False):
            g = by_img.get(im.image_id)
            doc = {
                "_id": int(im.image_id),
                "file_name": im.file_name,
                "split": im.split,
                "source_group": im.source_group,
                "width": int(im.width),
                "height": int(im.height),
                "annotations": [] if g is None else [
                    {"category_original": a.category_name, "class": a.class_name,
                     "bbox": [round(a.x, 2), round(a.y, 2), round(a.w, 2), round(a.h, 2)]}
                    for a in g.itertuples(index=False)
                ],
                "schema_version": SCHEMA_VERSION,
            }
            f.write(json.dumps(doc, ensure_ascii=False) + "\n")

    if not args.dry_run:
        write_dataset_yaml()

    # ---- rapport -----------------------------------------------------------
    reasons = rejected["reason"].value_counts().to_dict() if len(rejected) else {}
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dry_run": args.dry_run,
        "seed": args.seed,
        "max_side": args.max_side,
        "before": before,
        "after": after,
        "annotations": {
            "imported": int(len(anns)),
            "rejected": int(len(rejected)),
            "kept": int(len(kept)),
            "rejection_reasons": reasons,
            "boxes_repaired": int(kept["box_repaired"].sum()),
        },
        "images": {
            "in_json": int(len(images)),
            "missing_on_disk": missing_images,
            "dropped_without_kept_annotation": images_dropped_no_ann,
            "dimension_mismatch": dim_mismatch,
            "kept": int(len(kept_images)),
        },
        "class_distribution": {c: int((kept["class_name"] == c).sum()) for c in CLASSES},
        "split_of_group": split_of_group,
        "split_summary": summary.to_dict("records"),
    }
    (PROCESSED_DIR / "quality_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n=== Rapport de qualité ===")
    print(f"Annotations : importées {len(anns)} | rejetées {len(rejected)} | conservées {len(kept)} "
          f"(dont {report['annotations']['boxes_repaired']} boîtes réparées)")
    for k, v in reasons.items():
        print(f"   rejet {k:38s} {v}")
    print(f"Images      : {len(images)} dans le JSON | {missing_images} absentes | "
          f"{images_dropped_no_ann} sans annotation retenue | {len(kept_images)} conservées")
    print("\nDistribution des classes :", report["class_distribution"])
    print("\n" + summary.to_string(index=False))
    print(f"\nSorties dans {PROCESSED_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
