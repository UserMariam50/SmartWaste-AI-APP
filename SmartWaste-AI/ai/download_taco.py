
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import requests  # noqa: E402
from PIL import Image  # noqa: E402
from tqdm import tqdm  # noqa: E402

from ai.config import ANNOTATIONS_JSON, ANNOTATIONS_URL, RAW_DIR, RAW_IMAGES_DIR  # noqa: E402

HEADERS = {"User-Agent": "SmartWaste-AI/1.0 (projet universitaire ISIMM)"}


def fetch_annotations(force: bool = False) -> dict:
    """Télécharge annotations.json (une seule fois) et enregistre la provenance."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    if force or not ANNOTATIONS_JSON.exists():
        print(f"Téléchargement de {ANNOTATIONS_URL}")
        r = requests.get(ANNOTATIONS_URL, headers=HEADERS, timeout=60)
        r.raise_for_status()
        ANNOTATIONS_JSON.write_bytes(r.content)
    raw = ANNOTATIONS_JSON.read_bytes()
    coco = json.loads(raw)
    source = {
        "dataset": "TACO (Trash Annotations in Context)",
        "website": "http://tacodataset.org",
        "repository": "https://github.com/pedropro/TACO",
        "annotations_url": ANNOTATIONS_URL,
        "annotations_sha256": hashlib.sha256(raw).hexdigest(),
        "acquired_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "licence_announced": "CC BY 4.0 (à confirmer : le champ licence des images est vide)",
        "n_images": len(coco["images"]),
        "n_annotations": len(coco["annotations"]),
        "n_categories": len(coco["categories"]),
    }
    (RAW_DIR / "SOURCE.json").write_text(json.dumps(source, indent=2, ensure_ascii=False), encoding="utf-8")
    return coco


def is_valid_image(path: Path) -> bool:
    try:
        with Image.open(path) as im:
            im.verify()
        return True
    except Exception:
        return False


def download_one(session: requests.Session, im: dict, use_640: bool, retries: int) -> tuple[str, str, str]:
    """Retourne (file_name, statut, détail). statut : ok | skipped | failed."""
    dest = RAW_IMAGES_DIR / im["file_name"]
    if dest.exists() and dest.stat().st_size > 0 and is_valid_image(dest):
        return im["file_name"], "skipped", ""
    dest.parent.mkdir(parents=True, exist_ok=True)

    urls = [im.get("flickr_640_url"), im.get("flickr_url")] if use_640 else [im.get("flickr_url"), im.get("flickr_640_url")]
    last_err = "aucune URL"
    for url in filter(None, urls):
        for attempt in range(1, retries + 1):
            try:
                r = session.get(url, headers=HEADERS, timeout=30)
                r.raise_for_status()
                tmp = dest.with_suffix(dest.suffix + ".part")
                tmp.write_bytes(r.content)
                if not is_valid_image(tmp):
                    tmp.unlink(missing_ok=True)
                    raise ValueError("fichier image corrompu")
                tmp.replace(dest)
                return im["file_name"], "ok", url
            except Exception as exc:  # noqa: BLE001 - on consigne et on réessaie
                last_err = f"{type(exc).__name__}: {exc}"
    return im["file_name"], "failed", last_err


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--limit", type=int, default=None, help="ne télécharger que N images (test)")
    ap.add_argument("--retries", type=int, default=3)
    ap.add_argument("--use-640", action="store_true",
                    help="privilégier les vignettes 640 px (téléchargement beaucoup plus léger)")
    ap.add_argument("--force-annotations", action="store_true")
    args = ap.parse_args()

    coco = fetch_annotations(args.force_annotations)
    images = coco["images"][: args.limit] if args.limit else coco["images"]
    print(f"{len(images)} image(s) à traiter -> {RAW_IMAGES_DIR}")

    counts = {"ok": 0, "skipped": 0, "failed": 0}
    failures: list[dict] = []
    with requests.Session() as session, ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(download_one, session, im, args.use_640, args.retries) for im in images]
        for fut in tqdm(as_completed(futures), total=len(futures), unit="img"):
            name, status, detail = fut.result()
            counts[status] += 1
            if status == "failed":
                failures.append({"file_name": name, "error": detail})

    report = {
        "date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "requested": len(images),
        **counts,
        "failed_files": failures,
    }
    (RAW_DIR / "download_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Terminé : {counts['ok']} téléchargées, {counts['skipped']} déjà présentes, {counts['failed']} échecs.")
    if failures:
        print("Échecs listés dans data/raw/download_report.json (relancez le script pour réessayer).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
