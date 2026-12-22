
from __future__ import annotations

import argparse
import json
import math
import platform
import random
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd  # noqa: E402

from ai.config import (  # noqa: E402
    BASELINE_RUN, BASELINE_WEIGHTS, CANDIDATE_RUN, CANDIDATE_WEIGHTS, CLASSES, MODELS_DIR, PROCESSED_DIR, SEED,
)
from ai.prepare_dataset import write_dataset_yaml  # noqa: E402

# Augmentation « candidate » : plus agressive que les valeurs par défaut d'Ultralytics
CANDIDATE_AUG = dict(
    mosaic=1.0, mixup=0.15, close_mosaic=10,
    hsv_h=0.02, hsv_s=0.7, hsv_v=0.4,
    degrees=10.0, translate=0.1, scale=0.6, shear=2.0, perspective=0.0005,
    fliplr=0.5, flipud=0.0, erasing=0.4,
    cos_lr=True,
)
# Désactivation complète de l'augmentation (référence stricte, option --no-aug)
NO_AUG = dict(
    mosaic=0.0, mixup=0.0, hsv_h=0.0, hsv_s=0.0, hsv_v=0.0, degrees=0.0, translate=0.0,
    scale=0.0, shear=0.0, perspective=0.0, fliplr=0.0, flipud=0.0, erasing=0.0, close_mosaic=0,
)


# --------------------------------------------------------------------------
# Pondération des classes par « repeat factor sampling » (RFS, Gupta et al. 2019)
# --------------------------------------------------------------------------
def repeat_factor_list(train_dir: Path, label_dir: Path, threshold: float = 0.3,
                       seed: int = SEED) -> tuple[list[Path], dict]:
    """Construit la liste d'images d'entraînement avec répétition des images rares.

    Ultralytics n'a pas de poids de classe natif. On sur-échantillonne donc les
    images contenant des classes rares : pour chaque classe c, f(c) = part des
    images qui la contiennent ; r(c) = max(1, sqrt(t / f(c))) ; une image est
    répétée selon le max des r(c) de ses classes (arrondi stochastique, graine
    fixée). Seul le jeu d'ENTRAÎNEMENT est concerné : val et test restent intacts.
    """
    images = sorted(p for p in train_dir.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"})
    img_classes: dict[Path, set[int]] = {}
    for p in images:
        lab = label_dir / f"{p.stem}.txt"
        ids = set()
        if lab.exists():
            for line in lab.read_text().splitlines():
                if line.strip():
                    ids.add(int(line.split()[0]))
        img_classes[p] = ids
    n = len(images)
    freq = Counter(c for ids in img_classes.values() for c in ids)
    r_c = {c: max(1.0, math.sqrt(threshold / (freq[c] / n))) for c in freq}
    rng = random.Random(seed)
    out: list[Path] = []
    for p in images:
        r = max((r_c[c] for c in img_classes[p]), default=1.0)
        reps = int(r) + (1 if rng.random() < (r - int(r)) else 0)
        out.extend([p] * max(reps, 1))
    info = {"n_images": n, "n_after_rfs": len(out), "threshold": threshold,
            "repeat_factor_per_class": {CLASSES[c]: round(v, 3) for c, v in sorted(r_c.items())}}
    return out, info


# --------------------------------------------------------------------------
def environment_info() -> dict:
    info = {"python": platform.python_version(), "platform": platform.platform()}
    try:
        import torch
        import ultralytics
        info.update(torch=torch.__version__, ultralytics=ultralytics.__version__,
                    cuda_available=torch.cuda.is_available())
        if torch.cuda.is_available():
            info["gpu"] = torch.cuda.get_device_name(0)
    except Exception as exc:  # noqa: BLE001
        info["error"] = str(exc)
    try:
        info["git_commit"] = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                                            text=True, cwd=PROCESSED_DIR.parent, check=False).stdout.strip() or None
    except Exception:  # noqa: BLE001
        info["git_commit"] = None
    return info


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--preset", choices=["baseline", "candidate"], required=True)
    ap.add_argument("--epochs", type=int, default=100)
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--batch", type=int, default=16, help="-1 = automatique selon la mémoire GPU")
    ap.add_argument("--patience", type=int, default=30)
    ap.add_argument("--workers", type=int, default=4, help="mettre 0 sous Windows en cas de blocage")
    ap.add_argument("--device", default=None, help="0 (GPU), cpu, ... (défaut : automatique)")
    ap.add_argument("--weights", default=None, help="poids de départ (défaut selon le preset)")
    ap.add_argument("--name", default=None, help="nom du run (défaut selon le preset)")
    ap.add_argument("--no-aug", action="store_true", help="désactiver toute augmentation (baseline stricte)")
    ap.add_argument("--no-rfs", action="store_true", help="candidate sans pondération des classes")
    ap.add_argument("--tune", type=int, default=0, help="nombre d'itérations de réglage d'hyper-paramètres")
    ap.add_argument("--hyp-file", default=None, help="YAML d'hyper-paramètres (sortie de --tune)")
    ap.add_argument("--fraction", type=float, default=1.0, help="part du jeu d'entraînement utilisée (test rapide)")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args()

    from ultralytics import YOLO

    if not (PROCESSED_DIR / "images" / "train").exists():
        print("data/processed introuvable : lancez d'abord `python ai/prepare_dataset.py`.")
        return 1

    cand = args.preset == "candidate"
    weights = args.weights or (CANDIDATE_WEIGHTS if cand else BASELINE_WEIGHTS)
    name = args.name or (CANDIDATE_RUN if cand else BASELINE_RUN) + ("_noaug" if args.no_aug else "")

    data_yaml = write_dataset_yaml()
    rfs_info = None
    if cand and not args.no_rfs:
        files, rfs_info = repeat_factor_list(PROCESSED_DIR / "images" / "train", PROCESSED_DIR / "labels" / "train")
        txt = PROCESSED_DIR / "train_rfs.txt"
        txt.write_text("\n".join(p.resolve().as_posix() for p in files) + "\n", encoding="utf-8")
        data_yaml = write_dataset_yaml(PROCESSED_DIR / "dataset_rfs.yaml", train="train_rfs.txt")
        print("Repeat factor sampling :", rfs_info)

    train_args: dict = dict(
        data=str(data_yaml), epochs=args.epochs, imgsz=args.imgsz, batch=args.batch,
        patience=args.patience, workers=args.workers, seed=args.seed, deterministic=True, fraction=args.fraction,
        project=str(MODELS_DIR.resolve()), name=name, exist_ok=True, plots=True,
    )
    if args.device is not None:
        train_args["device"] = args.device
    if cand:
        train_args.update(CANDIDATE_AUG)
    if args.no_aug:
        train_args.update(NO_AUG)

    if args.tune and cand:
        print(f"Réglage d'hyper-paramètres : {args.tune} itérations (peut durer plusieurs heures sur Colab).")
        tuner = YOLO(weights)
        tuner.tune(data=str(data_yaml), epochs=30, iterations=args.tune, optimizer="AdamW",
                   plots=False, save=False, val=False, imgsz=args.imgsz, seed=args.seed,
                   project=str(MODELS_DIR.resolve()), name=f"{name}_tune", exist_ok=True)
        best = MODELS_DIR / f"{name}_tune" / "best_hyperparameters.yaml"
        if best.exists():
            args.hyp_file = str(best)
    if args.hyp_file:
        import yaml
        hyp = yaml.safe_load(Path(args.hyp_file).read_text())
        train_args.update({k: v for k, v in hyp.items() if k not in {"data", "epochs", "project", "name"}})
        print(f"Hyper-paramètres chargés depuis {args.hyp_file}")

    model = YOLO(weights)
    t0 = time.time()
    if args.resume:
        model = YOLO(str(MODELS_DIR / name / "weights" / "last.pt"))
        model.train(resume=True)
    else:
        model.train(**train_args)
    duration = time.time() - t0

    run_dir = MODELS_DIR / name
    manifest = pd.read_csv(PROCESSED_DIR / "split_manifest.csv") if (PROCESSED_DIR / "split_manifest.csv").exists() else None
    config = {
        "run": name, "preset": args.preset, "start_weights": weights,
        "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "duration_seconds": round(duration, 1),
        "train_args": {k: v for k, v in train_args.items() if k != "project"},
        "rfs": rfs_info,
        "images_per_split": None if manifest is None else manifest["split"].value_counts().to_dict(),
        "environment": environment_info(),
        "best_weights": str((run_dir / "weights" / "best.pt").relative_to(MODELS_DIR.parent.parent)),
    }
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "run_config.json").write_text(json.dumps(config, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print(f"\nTerminé en {duration/60:.1f} min. Poids : {run_dir / 'weights' / 'best.pt'}")
    print(f"Évaluez ensuite : python ai/evaluate.py --run {name} --split val")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
