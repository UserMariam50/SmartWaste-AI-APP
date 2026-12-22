"""Tests de la préparation des données (M03-M05) : géométrie, nettoyage, regroupement, découpage, YOLO.

Lancer :  pytest tests/test_data_prep.py -v     (aucune dépendance à PostgreSQL ni aux images)
"""
from __future__ import annotations

import pandas as pd
import pytest

from ai import taco_utils as tu
from ai.config import CLASSES


# ----------------------------------------------------------------------------- regroupement
def test_mapping_covers_60_categories_into_valid_classes():
    assert len(tu.CATEGORY_TO_CLASS) == 60
    assert set(filter(None, tu.CATEGORY_TO_CLASS.values())) == set(CLASSES)
    excluded = [k for k, v in tu.CATEGORY_TO_CLASS.items() if v is None]
    assert {"Cigarette", "Unlabeled litter"} <= set(excluded)
    assert len(excluded) == 4


def test_unknown_category_is_refused():
    coco = {"images": [], "annotations": [], "categories": [{"id": 0, "name": "Catégorie inconnue", "supercategory": "x"}]}
    with pytest.raises(ValueError, match="CATEGORY_TO_CLASS"):
        tu.coco_to_frames(coco)


def test_group_from_filename():
    assert tu.group_from_filename("batch_7/000123.jpg") == "batch_7"
    assert tu.group_from_filename("000123.jpg") == "unknown"


# ----------------------------------------------------------------------------- boîtes
@pytest.mark.parametrize("box, expected", [
    ((10, 10, 50, 40), "valid"),
    ((-1.0, 5, 30, 30), "repaired"),                      # léger débordement : réparé
    ((0, 0, 100, 80), "valid"),                           # bord exact
    ((10, 10, 0, 40), tu.REASON_BAD_SIZE),
    ((10, 10, -5, 40), tu.REASON_BAD_SIZE),
    ((float("nan"), 10, 5, 5), tu.REASON_BAD_SIZE),
    ((95, 5, 50, 20), tu.REASON_OUTSIDE),                 # >10 % hors image : rejeté
    ((200, 200, 10, 10), tu.REASON_OUTSIDE),
    ((10, 10, 1, 1), tu.REASON_TOO_SMALL),
])
def test_check_box(box, expected):
    status, fixed = tu.check_box(*box, img_w=100, img_h=80)
    assert status == expected
    if expected in ("valid", "repaired"):
        x, y, w, h = fixed
        assert x >= 0 and y >= 0 and x + w <= 100 + 1e-9 and y + h <= 80 + 1e-9


def test_repair_keeps_most_of_the_box():
    _, fixed = tu.check_box(-1.0, 5, 30, 30, 100, 80)
    assert fixed == (0.0, 5, 29.0, 30)


def test_to_yolo_line_is_normalized():
    line = tu.to_yolo_line(2, (10, 20, 30, 40), 100, 200)
    cls, cx, cy, w, h = line.split()
    assert cls == "2"
    assert (float(cx), float(cy), float(w), float(h)) == pytest.approx((0.25, 0.2, 0.3, 0.2))


# ----------------------------------------------------------------------------- nettoyage
def make_frames():
    images = pd.DataFrame([
        {"image_id": 1, "file_name": "batch_1/a.jpg", "width": 100, "height": 80, "source_group": "batch_1", "url": None, "url_640": None},
        {"image_id": 2, "file_name": "batch_1/b.jpg", "width": 100, "height": 80, "source_group": "batch_1", "url": None, "url_640": None},
        {"image_id": 3, "file_name": "batch_2/c.jpg", "width": 100, "height": 80, "source_group": "batch_2", "url": None, "url_640": None},
    ])
    rows = [
        # id, image, catégorie, x, y, w, h
        (1, 1, "Plastic film", 10, 10, 30, 30),
        (2, 1, "Plastic film", 10.2, 10.2, 30, 30),        # doublon (IoU > 0.95) de 1
        (3, 1, "Clear plastic bottle", 10.2, 10.2, 30, 30),  # même classe regroupée (plastic) -> doublon aussi
        (4, 1, "Drink can", 50, 50, 20, 20),
        (5, 2, "Cigarette", 5, 5, 10, 10),                # catégorie exclue
        (6, 2, "Glass bottle", -1.0, 0, 20, 20),          # réparée
        (7, 2, "Glass bottle", 0, 0, 0, 20),              # invalide
        (8, 99, "Drink can", 1, 1, 5, 5),                 # image inconnue (orpheline)
        (9, 3, "Cigarette", 5, 5, 10, 10),                # image 3 : uniquement des exclues
    ]
    anns = pd.DataFrame([{"ann_id": i, "image_id": im, "category_id": 0, "category_name": c,
                          "class_name": tu.CATEGORY_TO_CLASS[c], "x": x, "y": y, "w": w, "h": h}
                         for i, im, c, x, y, w, h in rows])
    return images, anns


def test_clean_annotations_rules_and_counts():
    images, anns = make_frames()
    kept, rejected, kept_images = tu.clean_annotations(images, anns)
    reasons = dict(zip(rejected["ann_id"], rejected["reason"]))
    assert reasons == {2: tu.REASON_DUPLICATE, 3: tu.REASON_DUPLICATE, 5: tu.REASON_EXCLUDED, 7: tu.REASON_BAD_SIZE,
                       8: tu.REASON_ORPHAN_IMAGE, 9: tu.REASON_EXCLUDED}
    assert sorted(kept["ann_id"]) == [1, 4, 6]
    assert len(kept) + len(rejected) == len(anns)                  # rien ne disparaît sans trace
    assert bool(kept.loc[kept.ann_id == 6, "box_repaired"].iloc[0])
    assert sorted(kept_images["image_id"]) == [1, 2]               # l'image 3 n'a plus d'annotation
    after = tu.quality_indicators(kept_images, kept, class_col="class_name")
    assert after["invalid_boxes"] == 0 and after["duplicate_annotations"] == 0 and after["orphan_annotations_unknown_image"] == 0


def test_clean_flags_missing_files():
    images, anns = make_frames()
    kept, rejected, _ = tu.clean_annotations(images, anns, available_files={"batch_1/a.jpg"})
    assert set(rejected.loc[rejected.reason == tu.REASON_MISSING_FILE, "ann_id"]) == {5, 6, 7, 9}
    assert sorted(kept["ann_id"]) == [1, 4]


def test_before_indicators_detect_problems():
    images, anns = make_frames()
    before = tu.quality_indicators(images, anns)
    assert before["invalid_boxes"] == 2 and before["orphan_annotations_unknown_image"] == 1


# ----------------------------------------------------------------------------- découpage sans fuite
def synthetic_dataset(n_groups=12, per_group=20):
    imgs, anns, ann_id = [], [], 0
    for g in range(n_groups):
        for k in range(per_group):
            iid = g * per_group + k
            imgs.append({"image_id": iid, "file_name": f"batch_{g}/{k}.jpg", "width": 100, "height": 80,
                         "source_group": f"batch_{g}", "url": None, "url_640": None})
            for c in range(1 + (iid % 3)):
                ann_id += 1
                anns.append({"ann_id": ann_id, "image_id": iid, "category_id": 0, "category_name": "x",
                             "class_name": CLASSES[(iid + c + g) % len(CLASSES)], "x": 1, "y": 1, "w": 10, "h": 10})
    return pd.DataFrame(imgs), pd.DataFrame(anns)


def test_group_split_has_no_leakage_and_is_deterministic():
    images, anns = synthetic_dataset()
    a = tu.group_split(images, anns, seed=42, n_trials=2000)
    b = tu.group_split(images, anns, seed=42, n_trials=2000)
    assert a == b                                                  # reproductible
    assert set(a.values()) == {"train", "val", "test"}             # trois sous-ensembles non vides
    assert set(a) == set(images["source_group"])                   # un sous-ensemble par groupe, donc jamais deux
    summary = tu.split_summary(images, anns, a).set_index("split")
    assert summary["images"].sum() == len(images)
    assert summary.loc["train", "images"] > summary.loc["val", "images"]


def test_group_split_refuses_too_few_groups():
    images, anns = synthetic_dataset(n_groups=2)
    with pytest.raises(ValueError, match="groupe"):
        tu.group_split(images, anns)
