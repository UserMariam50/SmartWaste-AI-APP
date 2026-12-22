"""Configuration centrale : chemins, graine aléatoire, classes, modèles.

Tous les scripts du dossier ai/ importent ce fichier, afin qu'un chemin ou un
paramètre ne soit défini qu'à un seul endroit.
"""
from __future__ import annotations

import os
from pathlib import Path

# --- Chemins -----------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
RAW_IMAGES_DIR = RAW_DIR / "images"
ANNOTATIONS_JSON = RAW_DIR / "annotations.json"
PROCESSED_DIR = DATA_DIR / "processed"
MODELS_DIR = ROOT / "ai" / "models"
EVAL_DIR = MODELS_DIR / "eval"
DATASET_YAML = ROOT / "ai" / "dataset.yaml"
REPORT_DIR = ROOT / "docs" / "report"

# --- Source des données (TACO) ----------------------------------------------
ANNOTATIONS_URL = (
    "https://raw.githubusercontent.com/pedropro/TACO/master/data/annotations.json"
)

# --- Reproductibilité --------------------------------------------------------
SEED = 42

# --- Classes -----------------------------------------------------------------
# L'indice dans cette liste = class_id YOLO = class_id de la table PostgreSQL
# waste_class. Ne jamais réordonner sans migrer les deux.
CLASSES = ["plastic", "glass", "metal", "paper", "other"]
CLASS_TO_ID = {name: i for i, name in enumerate(CLASSES)}
TARGET_CLASS = "plastic"  # classe cible principale du projet

# --- Découpage ---------------------------------------------------------------
SPLITS = ("train", "val", "test")
SPLIT_RATIOS = {"train": 0.70, "val": 0.15, "test": 0.15}

# --- Modèles YOLO (surchargeables par variables d'environnement) -------------
BASELINE_WEIGHTS = os.getenv("YOLO_BASELINE_WEIGHTS", "yolo11n.pt")
CANDIDATE_WEIGHTS = os.getenv("YOLO_CANDIDATE_WEIGHTS", "yolo11s.pt")
BASELINE_RUN = "yolo11n_baseline"
CANDIDATE_RUN = "yolo11s_candidate"

# Seuil d'alerte initial (cahier des charges, §11.2) : ajusté sur la validation.
INITIAL_ALERT_THRESHOLD = 0.80


def best_weights(run_name: str) -> Path:
    """Chemin standard Ultralytics du meilleur poids d'un entraînement."""
    return MODELS_DIR / run_name / "weights" / "best.pt"
