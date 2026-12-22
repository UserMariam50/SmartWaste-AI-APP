
from __future__ import annotations

import json
from pathlib import Path, PurePosixPath

import pandas as pd

from ai.config import CLASS_TO_ID, CLASSES, SEED, SPLIT_RATIOS, SPLITS

# --------------------------------------------------------------------------
# Regroupement 60 catégories -> 5 classes
# --------------------------------------------------------------------------
# Clés = noms EXACTS du champ "name" de annotations.json (fautes d'origine
# comprises : « Plastic glooves », « Food Can »). None = catégorie exclue.
#
# Règle : on classe selon le MATÉRIAU dominant. Les objets mixtes ou ambigus et
# les catégories non exploitables sont exclus et comptés dans le rapport.
#   - Cigarette (667) et Unlabeled litter (517) : exclues (cf. cahier des charges)
#   - Carded blister pack (carton + plastique) et Plastified paper bag
#     (papier + plastique) : matériau mixte -> exclues
CATEGORY_TO_CLASS: dict[str, str | None] = {
    # --- plastic ---
    "Other plastic bottle": "plastic",
    "Clear plastic bottle": "plastic",
    "Plastic bottle cap": "plastic",
    "Disposable plastic cup": "plastic",
    "Other plastic cup": "plastic",
    "Foam cup": "plastic",
    "Plastic lid": "plastic",
    "Other plastic": "plastic",
    "Plastic film": "plastic",
    "Six pack rings": "plastic",
    "Garbage bag": "plastic",
    "Other plastic wrapper": "plastic",
    "Single-use carrier bag": "plastic",
    "Polypropylene bag": "plastic",
    "Crisp packet": "plastic",
    "Spread tub": "plastic",
    "Tupperware": "plastic",
    "Disposable food container": "plastic",
    "Foam food container": "plastic",
    "Other plastic container": "plastic",
    "Plastic glooves": "plastic",
    "Plastic utensils": "plastic",
    "Squeezable tube": "plastic",
    "Plastic straw": "plastic",
    "Styrofoam piece": "plastic",
    # --- glass ---
    "Glass bottle": "glass",
    "Broken glass": "glass",
    "Glass cup": "glass",
    "Glass jar": "glass",
    # --- metal ---
    "Aluminium foil": "metal",
    "Aluminium blister pack": "metal",
    "Metal bottle cap": "metal",
    "Food Can": "metal",
    "Aerosol": "metal",
    "Drink can": "metal",
    "Metal lid": "metal",
    "Pop tab": "metal",
    "Scrap metal": "metal",
    # --- paper ---
    "Toilet tube": "paper",
    "Other carton": "paper",
    "Egg carton": "paper",
    "Drink carton": "paper",
    "Corrugated carton": "paper",
    "Meal carton": "paper",
    "Pizza box": "paper",
    "Paper cup": "paper",
    "Magazine paper": "paper",
    "Tissues": "paper",
    "Wrapping paper": "paper",
    "Normal paper": "paper",
    "Paper bag": "paper",
    "Paper straw": "paper",
    # --- other ---
    "Battery": "other",
    "Food waste": "other",
    "Rope & strings": "other",
    "Shoe": "other",
    # --- exclues ---
    "Carded blister pack": None,
    "Plastified paper bag": None,
    "Unlabeled litter": None,
    "Cigarette": None,
}

# Rejets possibles (valeurs de la colonne `reason` du tableau des rejets)
REASON_ORPHAN_IMAGE = "orphan_unknown_image"
REASON_ORPHAN_CATEGORY = "orphan_unknown_category"
REASON_MISSING_FILE = "missing_image_file"
REASON_BAD_SIZE = "invalid_box_non_positive_size"
REASON_OUTSIDE = "invalid_box_outside_image"
REASON_TOO_SMALL = "box_too_small"
REASON_EXCLUDED = "category_excluded_from_grouping"
REASON_DUPLICATE = "duplicate_same_class_iou"


# --------------------------------------------------------------------------
# Lecture
# --------------------------------------------------------------------------
def load_coco(path: str | Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def group_from_filename(file_name: str) -> str:
    """Groupe d'origine = dossier « batch_N » du nom de fichier TACO.

    Toutes les images d'un même lot (scènes proches) restent dans le même
    sous-ensemble pour éviter la fuite de données (cahier des charges §10.1).
    """
    parts = PurePosixPath(file_name.replace("\\", "/")).parts
    return parts[0] if len(parts) > 1 else "unknown"


def coco_to_frames(coco: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Retourne (images_df, annotations_df) à partir du JSON COCO brut."""
    cat_name = {c["id"]: c["name"] for c in coco["categories"]}
    unknown = sorted(set(cat_name.values()) - set(CATEGORY_TO_CLASS))
    if unknown:
        raise ValueError(
            "Catégories absentes de CATEGORY_TO_CLASS : %s. "
            "Complétez le regroupement dans ai/taco_utils.py." % unknown
        )

    images = pd.DataFrame(
        [
            {
                "image_id": im["id"],
                "file_name": im["file_name"],
                "width": im["width"],
                "height": im["height"],
                "source_group": group_from_filename(im["file_name"]),
                "url": im.get("flickr_url"),
                "url_640": im.get("flickr_640_url"),
            }
            for im in coco["images"]
        ]
    )
    rows = []
    for a in coco["annotations"]:
        x, y, w, h = a["bbox"]
        name = cat_name.get(a["category_id"])
        rows.append(
            {
                "ann_id": a["id"],
                "image_id": a["image_id"],
                "category_id": a["category_id"],
                "category_name": name,
                "class_name": CATEGORY_TO_CLASS.get(name) if name else None,
                "x": float(x),
                "y": float(y),
                "w": float(w),
                "h": float(h),
            }
        )
    anns = pd.DataFrame(rows)
    return images, anns


# --------------------------------------------------------------------------
# Géométrie
# --------------------------------------------------------------------------
def iou_xywh(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ax2, ay2 = a[0] + a[2], a[1] + a[3]
    bx2, by2 = b[0] + b[2], b[1] + b[3]
    iw = min(ax2, bx2) - max(a[0], b[0])
    ih = min(ay2, by2) - max(a[1], b[1])
    if iw <= 0 or ih <= 0:
        return 0.0
    inter = iw * ih
    union = a[2] * a[3] + b[2] * b[3] - inter
    return inter / union if union > 0 else 0.0


def check_box(
    x: float, y: float, w: float, h: float, img_w: float, img_h: float,
    min_side: float = 2.0, min_kept_ratio: float = 0.9,
) -> tuple[str, tuple[float, float, float, float] | None]:
    """Valide (et répare si possible) une boîte COCO [x, y, w, h] en pixels.

    Retourne (statut, boîte_corrigée) avec statut dans :
      - "valid"      : boîte conforme, inchangée
      - "repaired"   : boîte légèrement hors image, recadrée (>= 90 % de l'aire
                       d'origine conservée)
      - un code REASON_* : boîte rejetée (boîte_corrigée = None)
    Les 7 boîtes invalides de TACO débordent de ~1 px : elles sont « repaired ».
    """
    if not all(map(_finite, (x, y, w, h))) or w <= 0 or h <= 0:
        return REASON_BAD_SIZE, None
    eps = 1e-6  # tolérance d'arrondi flottant
    inside = x >= -eps and y >= -eps and x + w <= img_w + eps and y + h <= img_h + eps
    if inside:
        nx, ny, nw, nh = x, y, w, h
    else:
        x2, y2 = min(x + w, img_w), min(y + h, img_h)
        nx, ny = max(x, 0.0), max(y, 0.0)
        nw, nh = x2 - nx, y2 - ny
        if nw <= 0 or nh <= 0 or (nw * nh) / (w * h) < min_kept_ratio:
            return REASON_OUTSIDE, None
    if nw < min_side or nh < min_side:
        return REASON_TOO_SMALL, None
    return ("valid" if inside else "repaired"), (nx, ny, nw, nh)


def _finite(v: float) -> bool:
    return v == v and v not in (float("inf"), float("-inf"))


def to_yolo_line(class_id: int, box: tuple[float, float, float, float],
                 img_w: float, img_h: float) -> str:
    """Ligne YOLO « cls cx cy w h » (coordonnées normalisées dans [0, 1])."""
    x, y, w, h = box
    cx = min(max((x + w / 2) / img_w, 0.0), 1.0)
    cy = min(max((y + h / 2) / img_h, 0.0), 1.0)
    nw = min(max(w / img_w, 0.0), 1.0)
    nh = min(max(h / img_h, 0.0), 1.0)
    return f"{class_id} {cx:.6f} {cy:.6f} {nw:.6f} {nh:.6f}"


# --------------------------------------------------------------------------
# Indicateurs de qualité (mêmes définitions AVANT et APRÈS traitement)
# --------------------------------------------------------------------------
def quality_indicators(images: pd.DataFrame, anns: pd.DataFrame,
                       dup_iou: float = 0.95, class_col: str = "category_name") -> dict:
    """Mesure les indicateurs de qualité d'un jeu (brut ou nettoyé).

    class_col : colonne servant à détecter les doublons (catégorie d'origine
    avant traitement, classe regroupée après).
    """
    img_idx = images.set_index("image_id")
    inv = orphan_img = 0
    for r in anns.itertuples(index=False):
        if r.image_id not in img_idx.index:
            orphan_img += 1
            continue
        im = img_idx.loc[r.image_id]
        status, _ = check_box(r.x, r.y, r.w, r.h, im.width, im.height, min_side=0.0)
        if status not in ("valid",):
            inv += 1
    dup = count_duplicates(anns, dup_iou, class_col)
    with_ann = anns["image_id"].nunique() if len(anns) else 0
    return {
        "n_images": int(len(images)),
        "n_annotations": int(len(anns)),
        "invalid_boxes": int(inv),
        "orphan_annotations_unknown_image": int(orphan_img),
        "duplicate_annotations": int(dup),
        "images_without_annotation": int(len(images) - with_ann),
    }


def count_duplicates(anns: pd.DataFrame, dup_iou: float = 0.95,
                     class_col: str = "category_name") -> int:
    return len(find_duplicates(anns, dup_iou, class_col))


def find_duplicates(anns: pd.DataFrame, dup_iou: float = 0.95,
                    class_col: str = "category_name") -> list[int]:
    """ann_id des doublons : même image, même classe, IoU >= dup_iou.

    On garde l'annotation au plus petit ann_id et on signale les suivantes.
    """
    dups: list[int] = []
    if anns.empty:
        return dups
    for _, g in anns.sort_values("ann_id").groupby(["image_id", class_col], dropna=False):
        kept: list[tuple[float, float, float, float]] = []
        for r in g.itertuples(index=False):
            box = (r.x, r.y, r.w, r.h)
            if any(iou_xywh(box, k) >= dup_iou for k in kept):
                dups.append(int(r.ann_id))
            else:
                kept.append(box)
    return dups


# --------------------------------------------------------------------------
# Nettoyage complet (M03) + regroupement (M04)
# --------------------------------------------------------------------------
def clean_annotations(
    images: pd.DataFrame,
    anns: pd.DataFrame,
    available_files: set[str] | None = None,
    min_side: float = 2.0,
    dup_iou: float = 0.95,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Nettoie les annotations et applique le regroupement en 5 classes.

    Ordre des règles (chaque annotation est rejetée au PREMIER motif rencontré) :
      1. image inconnue / catégorie inconnue (annotations orphelines)
      2. fichier image absent du disque (`available_files`, None = pas de test)
      3. boîte invalide : réparée si débordement mineur, sinon rejetée
      4. catégorie hors regroupement (exclue)
      5. doublon (même image, même classe regroupée, IoU >= dup_iou)

    Retourne (annotations_conservées, rejets, images_conservées).
    `rejets` a les colonnes de `anns` + `reason`.
    """
    img_idx = images.set_index("image_id")
    kept_rows: list[dict] = []
    rejects: list[dict] = []
    repaired = 0

    for r in anns.to_dict("records"):
        reason = None
        if r["image_id"] not in img_idx.index:
            reason = REASON_ORPHAN_IMAGE
        elif pd.isna(r["category_name"]):
            reason = REASON_ORPHAN_CATEGORY
        else:
            im = img_idx.loc[r["image_id"]]
            if available_files is not None and im.file_name not in available_files:
                reason = REASON_MISSING_FILE
            else:
                status, box = check_box(r["x"], r["y"], r["w"], r["h"],
                                        im.width, im.height, min_side=min_side)
                if box is None:
                    reason = status
                else:
                    if status == "repaired":
                        repaired += 1
                    r = {**r, "x": box[0], "y": box[1], "w": box[2], "h": box[3],
                         "box_repaired": status == "repaired"}
                    if pd.isna(r["class_name"]):
                        reason = REASON_EXCLUDED
        if reason:
            rejects.append({**r, "reason": reason})
        else:
            kept_rows.append(r)

    kept = pd.DataFrame(kept_rows, columns=list(anns.columns) + ["box_repaired"])
    # doublons au niveau des classes regroupées
    dup_ids = set(find_duplicates(kept, dup_iou, class_col="class_name"))
    if dup_ids:
        mask = kept["ann_id"].isin(dup_ids)
        dup_rows = kept[mask].assign(reason=REASON_DUPLICATE)
        rejects.extend(dup_rows.to_dict("records"))
        kept = kept[~mask]
    kept = kept.reset_index(drop=True)
    rej = pd.DataFrame(rejects)
    if rej.empty:
        rej = pd.DataFrame(columns=list(anns.columns) + ["reason"])
    kept_images = images[images["image_id"].isin(kept["image_id"])].reset_index(drop=True)
    return kept, rej.reset_index(drop=True), kept_images


# --------------------------------------------------------------------------
# Découpage train / val / test par groupe d'origine (sans fuite)
# --------------------------------------------------------------------------
def group_split(
    images: pd.DataFrame,
    anns: pd.DataFrame,
    ratios: dict[str, float] | None = None,
    seed: int = SEED,
    n_trials: int = 20000,
) -> dict[str, str]:
    """Affecte chaque GROUPE (batch) entier à train, val ou test.

    Aucune image d'un même groupe n'est répartie sur deux sous-ensembles.
    Comme il n'y a que ~15 lots, on tire `n_trials` affectations aléatoires
    (graine fixée) et on garde celle qui minimise :
      - l'écart entre la part d'images obtenue et la part visée (70/15/15)
      - l'écart entre la distribution des classes de chaque sous-ensemble et
        celle du jeu complet (erreur relative -> la classe rare compte autant)
    Retourne {source_group: split}.
    """
    import numpy as np

    ratios = ratios or SPLIT_RATIOS
    groups = sorted(images["source_group"].unique())
    if len(groups) < len(SPLITS):
        raise ValueError(
            f"Seulement {len(groups)} groupe(s) d'origine : impossible de remplir "
            f"{len(SPLITS)} sous-ensembles sans fuite. Téléchargez plus d'images."
        )
    merged = anns.merge(images[["image_id", "source_group"]], on="image_id")
    n_cls = len(CLASSES)
    feat = np.zeros((len(groups), 1 + n_cls))
    for gi, g in enumerate(groups):
        feat[gi, 0] = (images["source_group"] == g).sum()
        sub = merged[merged["source_group"] == g]
        for ci, c in enumerate(CLASSES):
            feat[gi, 1 + ci] = (sub["class_name"] == c).sum()

    rng = np.random.default_rng(seed)
    probs = np.array([ratios[s] for s in SPLITS])
    assign = rng.choice(len(SPLITS), size=(n_trials, len(groups)), p=probs)
    total = feat.sum(axis=0)
    glob_share = total[1:] / max(total[1:].sum(), 1)
    target = np.array([ratios[s] for s in SPLITS])

    best_cost, best = np.inf, None
    for t in range(n_trials):
        cost = 0.0
        ok = True
        for k in range(len(SPLITS)):
            sel = assign[t] == k
            if not sel.any():
                ok = False
                break
            sums = feat[sel].sum(axis=0)
            cost += 3.0 * abs(sums[0] / total[0] - target[k])
            if sums[1:].sum() == 0 or (k > 0 and (sums[1:] == 0).any()):
                ok = False  # val/test doivent contenir toutes les classes
                break
            share = sums[1:] / sums[1:].sum()
            cost += np.mean(np.abs(share - glob_share) / np.maximum(glob_share, 0.01)) * 0.5
        if ok and cost < best_cost:
            best_cost, best = cost, assign[t].copy()
    if best is None:
        # repli : pas de contrainte « toutes les classes », seulement la taille
        best = assign[0]
    return {g: SPLITS[int(best[i])] for i, g in enumerate(groups)}


def split_summary(images: pd.DataFrame, anns: pd.DataFrame, split_of_group: dict[str, str]) -> pd.DataFrame:
    """Tableau récapitulatif : images et annotations par sous-ensemble et classe."""
    im = images.assign(split=images["source_group"].map(split_of_group))
    a = anns.merge(im[["image_id", "split"]], on="image_id")
    rows = []
    for s in SPLITS:
        row = {"split": s, "images": int((im["split"] == s).sum()),
               "groups": sum(1 for v in split_of_group.values() if v == s)}
        sub = a[a["split"] == s]
        for c in CLASSES:
            row[c] = int((sub["class_name"] == c).sum())
        row["annotations"] = int(len(sub))
        rows.append(row)
    return pd.DataFrame(rows)


def class_id(name: str) -> int:
    return CLASS_TO_ID[name]
