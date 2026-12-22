

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from ai.config import (  # noqa: E402
    BASELINE_RUN, CANDIDATE_RUN, CLASSES, DATASET_YAML, EVAL_DIR, MODELS_DIR, PROCESSED_DIR, REPORT_DIR,
    TARGET_CLASS, best_weights,
)

IOU_MATCH = 0.5
THRESHOLDS = np.round(np.arange(0.05, 0.96, 0.01), 2)
SIZE_BUCKETS = [("petit (<1 % de l'image)", 0.0, 0.01), ("moyen (1-10 %)", 0.01, 0.10), ("grand (>10 %)", 0.10, 1.01)]
LIGHT_BUCKETS = [("sombre (<80)", 0, 80), ("normale (80-160)", 80, 160), ("claire (>160)", 160, 256)]


# --------------------------------------------------------------------------
# Géométrie et appariement
# --------------------------------------------------------------------------
def xywh_to_xyxy(a: np.ndarray) -> np.ndarray:
    out = np.empty_like(a, dtype=float)
    out[:, 0] = a[:, 0] - a[:, 2] / 2
    out[:, 1] = a[:, 1] - a[:, 3] / 2
    out[:, 2] = a[:, 0] + a[:, 2] / 2
    out[:, 3] = a[:, 1] + a[:, 3] / 2
    return out


def iou_matrix(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """IoU entre deux jeux de boîtes (cx, cy, w, h) normalisées.

    Les coordonnées normalisées donnent le même IoU qu'en pixels (une mise à
    l'échelle par axe multiplie intersection et union par le même facteur).
    """
    if len(a) == 0 or len(b) == 0:
        return np.zeros((len(a), len(b)))
    A, B = xywh_to_xyxy(a), xywh_to_xyxy(b)
    iw = np.minimum(A[:, None, 2], B[None, :, 2]) - np.maximum(A[:, None, 0], B[None, :, 0])
    ih = np.minimum(A[:, None, 3], B[None, :, 3]) - np.maximum(A[:, None, 1], B[None, :, 1])
    inter = np.clip(iw, 0, None) * np.clip(ih, 0, None)
    union = (a[:, 2] * a[:, 3])[:, None] + (b[:, 2] * b[:, 3])[None, :] - inter
    return np.where(union > 0, inter / np.maximum(union, 1e-12), 0.0)


def match_image(gt: np.ndarray, pred: np.ndarray, iou_thr: float = IOU_MATCH):
    """Appariement glouton par confiance décroissante, même classe, IoU >= seuil.

    gt   : (n, 5) [cls, cx, cy, w, h]      pred : (m, 6) [cls, conf, cx, cy, w, h]
    Retourne (tp_flags aligné sur pred trié par conf décroissante, pred trié,
              gt_conf : confiance de la prédiction qui a apparié chaque GT, ou -1).
    """
    order = np.argsort(-pred[:, 1]) if len(pred) else np.array([], dtype=int)
    pred = pred[order]
    tp = np.zeros(len(pred), dtype=bool)
    gt_conf = -np.ones(len(gt))
    used = np.zeros(len(gt), dtype=bool)
    for c in set(pred[:, 0].astype(int)) if len(pred) else []:
        pi = np.where(pred[:, 0] == c)[0]
        gi = np.where(gt[:, 0] == c)[0] if len(gt) else np.array([], dtype=int)
        if len(gi) == 0:
            continue
        ious = iou_matrix(pred[pi, 2:6], gt[gi, 1:5])
        for k, p in enumerate(pi):  # pi est déjà trié par confiance décroissante
            cand = np.where(~used[gi] & (ious[k] >= iou_thr))[0]
            if len(cand):
                j = cand[np.argmax(ious[k, cand])]
                used[gi[j]] = True
                tp[p] = True
                gt_conf[gi[j]] = pred[p, 1]
    return tp, pred, gt_conf


def prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    return {"tp": int(tp), "fp": int(fp), "fn": int(fn),
            "precision": round(p, 4), "recall": round(r, 4), "f1": round(f1, 4)}


# --------------------------------------------------------------------------
# Données
# --------------------------------------------------------------------------
def load_gt(split: str) -> dict[str, np.ndarray]:
    gt = {}
    for lab in sorted((PROCESSED_DIR / "labels" / split).glob("*.txt")):
        rows = [list(map(float, ln.split())) for ln in lab.read_text().splitlines() if ln.strip()]
        gt[lab.stem] = np.array(rows).reshape(-1, 5)
    return gt


def brightness(path: Path) -> float:
    with Image.open(path) as im:
        small = im.convert("L").resize((64, 64))
    return float(np.asarray(small).mean())


def predict_split(weights: Path, split: str, imgsz: int, device: str | None):
    """Inférence sur tout un sous-ensemble à conf très basse (balayage de seuils ensuite)."""
    from ultralytics import YOLO

    model = YOLO(str(weights))
    files = sorted((PROCESSED_DIR / "images" / split).glob("*.jpg"))
    preds: dict[str, np.ndarray] = {}
    times = []
    kw = dict(conf=0.001, iou=0.6, imgsz=imgsz, max_det=300, verbose=False, stream=True)
    if device is not None:
        kw["device"] = device
    for f, r in zip(files, model.predict([str(f) for f in files], **kw)):
        b = r.boxes
        if b is None or len(b) == 0:
            preds[f.stem] = np.zeros((0, 6))
        else:
            preds[f.stem] = np.column_stack([b.cls.cpu().numpy(), b.conf.cpu().numpy(), b.xywhn.cpu().numpy()])
        times.append(r.speed["inference"])
    return preds, {"inference_ms_per_image_mean": round(float(np.mean(times)), 2),
                   "inference_ms_per_image_median": round(float(np.median(times)), 2)}


# --------------------------------------------------------------------------
# Calcul des métriques à seuil
# --------------------------------------------------------------------------
def collect(gt: dict[str, np.ndarray], preds: dict[str, np.ndarray]):
    """Apparie toutes les images une seule fois (conf >= 0,001)."""
    recs = {"pred_conf": [], "pred_cls": [], "pred_tp": [], "pred_img": [],
            "gt_cls": [], "gt_conf": [], "gt_area": [], "gt_img": []}
    for stem, g in gt.items():
        p = preds.get(stem, np.zeros((0, 6)))
        tp, p_sorted, gt_conf = match_image(g, p)
        recs["pred_conf"] += list(p_sorted[:, 1]); recs["pred_cls"] += list(p_sorted[:, 0].astype(int))
        recs["pred_tp"] += list(tp); recs["pred_img"] += [stem] * len(p_sorted)
        recs["gt_cls"] += list(g[:, 0].astype(int)); recs["gt_conf"] += list(gt_conf)
        recs["gt_area"] += list(g[:, 3] * g[:, 4]); recs["gt_img"] += [stem] * len(g)
    return {k: np.array(v) for k, v in recs.items()}


def metrics_at(rec: dict, thr: float, cls: int | None = None) -> dict:
    pm = rec["pred_conf"] >= thr
    gm = np.ones(len(rec["gt_cls"]), dtype=bool)
    if cls is not None:
        pm &= rec["pred_cls"] == cls
        gm = rec["gt_cls"] == cls
    tp = int((pm & rec["pred_tp"]).sum())
    fp = int((pm & ~rec["pred_tp"]).sum())
    fn = int(gm.sum()) - int((gm & (rec["gt_conf"] >= thr)).sum())
    return prf(tp, fp, fn)


def best_threshold(rec: dict, cls: int | None) -> tuple[float, dict]:
    scored = [(metrics_at(rec, float(t), cls), float(t)) for t in THRESHOLDS]
    m, t = max(scored, key=lambda s: (s[0]["f1"], s[1]))
    return t, m


def image_level_plastic(rec: dict, gt: dict, thr: float) -> dict:
    """Alerte « image » : au moins une détection plastic >= seuil. Mesure les fausses alertes
    sur les images SANS plastique annoté (TACO n'a pas d'image sans déchet)."""
    pid = CLASSES.index(TARGET_CLASS)
    has_gt = {s: bool((g[:, 0] == pid).any()) if len(g) else False for s, g in gt.items()}
    alert = {s: False for s in gt}
    for conf, c, s in zip(rec["pred_conf"], rec["pred_cls"], rec["pred_img"]):
        if c == pid and conf >= thr:
            alert[s] = True
    tp = sum(alert[s] and has_gt[s] for s in gt)
    fp = sum(alert[s] and not has_gt[s] for s in gt)
    fn = sum((not alert[s]) and has_gt[s] for s in gt)
    n_neg = sum(not v for v in has_gt.values())
    out = prf(tp, fp, fn)
    out.update(images_without_plastic=int(n_neg),
               false_alert_rate_on_images_without_plastic=round(fp / n_neg, 4) if n_neg else None)
    return out


def bucket_recall(rec: dict, values: np.ndarray, buckets, thr: float) -> list[dict]:
    rows = []
    for label, lo, hi in buckets:
        m = (values >= lo) & (values < hi)
        n = int(m.sum())
        hit = int((m & (rec["gt_conf"] >= thr)).sum())
        rows.append({"bucket": label, "n_objects": n, "recall": round(hit / n, 4) if n else None})
    return rows


# --------------------------------------------------------------------------
def evaluate(run: str, split: str, imgsz: int, device: str | None, threshold: float | None) -> dict:
    from ultralytics import YOLO

    weights = best_weights(run)
    if not weights.exists():
        raise FileNotFoundError(f"Poids introuvables : {weights}")
    EVAL_DIR.mkdir(parents=True, exist_ok=True)

    # 1) métriques Ultralytics (mAP, P, R, F1 au point F1 max)
    kw = dict(data=str(DATASET_YAML), split=split, imgsz=imgsz, conf=0.001, iou=0.6, plots=True,
              project=str(EVAL_DIR.resolve()), name=f"{run}_{split}", exist_ok=True, verbose=False)
    if device is not None:
        kw["device"] = device
    m = YOLO(str(weights)).val(**kw)
    per_class = []
    for k, ci in enumerate(m.box.ap_class_index):
        per_class.append({"class": m.names[int(ci)], "precision": round(float(m.box.p[k]), 4),
                          "recall": round(float(m.box.r[k]), 4), "f1": round(float(m.box.f1[k]), 4),
                          "ap50": round(float(m.box.ap50[k]), 4), "ap50_95": round(float(m.box.ap[k]), 4)})
    ultra = {"map50": round(float(m.box.map50), 4), "map50_95": round(float(m.box.map), 4),
             "precision": round(float(m.box.mp), 4), "recall": round(float(m.box.mr), 4),
             "f1": round(float(np.mean(m.box.f1)), 4), "per_class": per_class,
             "plots_dir": str((EVAL_DIR / f"{run}_{split}").relative_to(EVAL_DIR.parent.parent.parent))}

    # 2) métriques à seuil fixé
    gt = load_gt(split)
    preds, speed = predict_split(weights, split, imgsz, device)
    rec = collect(gt, preds)
    pid = CLASSES.index(TARGET_CLASS)
    thr_file = MODELS_DIR / run / "threshold.json"

    if split == "val":
        thr_plastic, _ = best_threshold(rec, pid)
        thr_all, _ = best_threshold(rec, None)
        thr_file.write_text(json.dumps({"plastic": thr_plastic, "all_classes": thr_all, "chosen_on": "val",
                                        "chosen_at": datetime.now(timezone.utc).isoformat(timespec="seconds")},
                                       indent=2), encoding="utf-8")
        thresholds = {"plastic": thr_plastic, "all_classes": thr_all}
    else:
        if threshold is not None:
            thresholds = {"plastic": threshold, "all_classes": threshold}
        elif thr_file.exists():
            t = json.loads(thr_file.read_text())
            thresholds = {"plastic": t["plastic"], "all_classes": t["all_classes"]}
        else:
            raise SystemExit(f"Lancez d'abord `--split val` pour choisir θ (fichier {thr_file} absent), "
                             "ou passez --threshold explicitement.")

    t_all, t_pl = thresholds["all_classes"], thresholds["plastic"]
    at_threshold = {
        "threshold_all_classes": t_all,
        "overall": metrics_at(rec, t_all, None),
        "per_class": {c: metrics_at(rec, t_all, i) for i, c in enumerate(CLASSES)},
        "plastic_threshold": t_pl,
        "plastic": metrics_at(rec, t_pl, pid),
        "image_level_plastic_alert": image_level_plastic(rec, gt, t_pl),
        "sweep_plastic": [{"threshold": float(t), **metrics_at(rec, float(t), pid)} for t in THRESHOLDS[::5]],
    }

    # 3) analyse d'erreurs (taille, luminosité) au seuil global
    bright = {s: brightness(PROCESSED_DIR / "images" / split / f"{s}.jpg") for s in gt}
    gt_bright = np.array([bright[s] for s in rec["gt_img"]])
    per_img = []
    for s in gt:
        pm = (rec["pred_img"] == s) & (rec["pred_conf"] >= t_all)
        fp = int((pm & ~rec["pred_tp"]).sum())
        gm = rec["gt_img"] == s
        fn = int(gm.sum()) - int((gm & (rec["gt_conf"] >= t_all)).sum())
        per_img.append({"image": f"{s}.jpg", "fp": fp, "fn": fn})
    per_img.sort(key=lambda d: -(d["fp"] + d["fn"]))
    errors = {
        "recall_by_object_size": bucket_recall(rec, rec["gt_area"], SIZE_BUCKETS, t_all),
        "recall_by_brightness": bucket_recall(rec, gt_bright, LIGHT_BUCKETS, t_all),
        "worst_images": per_img[:10],
        "note": "L'occultation n'est pas annotée dans TACO : non mesurable ici (limite assumée).",
    }

    result = {
        "run": run, "split": split, "weights": str(weights), "imgsz": imgsz, "iou_match": IOU_MATCH,
        "n_images": len(gt), "n_objects": int(len(rec["gt_cls"])), "evaluated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "ultralytics": ultra, "speed": speed, "at_threshold": at_threshold, "error_analysis": errors,
    }
    out = EVAL_DIR / f"{run}_{split}.json"
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[{run} / {split}] mAP50={ultra['map50']}  mAP50-95={ultra['map50_95']}  "
          f"P={at_threshold['overall']['precision']}  R={at_threshold['overall']['recall']}  F1={at_threshold['overall']['f1']} "
          f"(θ={t_all})  -> {out}")
    return result


# --------------------------------------------------------------------------
# Rapport comparatif
# --------------------------------------------------------------------------
def _load(run: str, split: str) -> dict | None:
    p = EVAL_DIR / f"{run}_{split}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _delta(a: float, b: float) -> str:
    d = b - a
    return f"{d:+.3f}"


def build_report(baseline: str = BASELINE_RUN, candidate: str = CANDIDATE_RUN) -> Path:
    b, c = _load(baseline, "test"), _load(candidate, "test")
    bv, cv = _load(baseline, "val"), _load(candidate, "val")
    if not (b and c):
        raise SystemExit("Il faut les JSON `test` des deux modèles (lancez evaluate.py --run ... --split test).")
    L: list[str] = []
    add = L.append
    add("# Rapport d'évaluation des modèles — SmartWaste AI\n")
    add(f"*Généré le {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} par `ai/evaluate.py --compare`.*\n")
    add("## 1. Protocole\n")
    add(f"- **Question** : un détecteur plus élaboré (`{c['run']}` : YOLO small, augmentation, pondération des classes) "
        f"fait-il mieux que la référence (`{b['run']}` : YOLO nano, paramètres par défaut) ?")
    add("- **Même protocole pour les deux** : mêmes images (découpage par lot d'origine, sans fuite), même graine, "
        f"même taille d'image ({b['imgsz']} px), appariement IoU ≥ {b['iou_match']}.")
    add(f"- **Jeu de test** : {b['n_images']} images, {b['n_objects']} objets. Le seuil d'alerte θ est choisi sur la "
        "validation uniquement ; le test n'est utilisé que pour la mesure finale.")
    add("- Aucun score minimal n'est imposé : la comparaison est rapportée telle quelle.\n")

    add("## 2. Résultats globaux sur le jeu de test\n")
    add("| Métrique | Référence (nano) | Candidate (small) | Écart |")
    add("|---|---|---|---|")
    rows = [("mAP@0,5", b["ultralytics"]["map50"], c["ultralytics"]["map50"]),
            ("mAP@0,5:0,95", b["ultralytics"]["map50_95"], c["ultralytics"]["map50_95"]),
            ("Précision (point F1 max)", b["ultralytics"]["precision"], c["ultralytics"]["precision"]),
            ("Rappel (point F1 max)", b["ultralytics"]["recall"], c["ultralytics"]["recall"]),
            ("F1 (point F1 max)", b["ultralytics"]["f1"], c["ultralytics"]["f1"]),
            ("Précision à θ (choisi sur val)", b["at_threshold"]["overall"]["precision"], c["at_threshold"]["overall"]["precision"]),
            ("Rappel à θ", b["at_threshold"]["overall"]["recall"], c["at_threshold"]["overall"]["recall"]),
            ("F1 à θ", b["at_threshold"]["overall"]["f1"], c["at_threshold"]["overall"]["f1"])]
    for name, x, y in rows:
        add(f"| {name} | {x:.3f} | {y:.3f} | {_delta(x, y)} |")
    add(f"\nθ global : référence {b['at_threshold']['threshold_all_classes']}, candidate {c['at_threshold']['threshold_all_classes']}. "
        f"Vitesse d'inférence moyenne : {b['speed']['inference_ms_per_image_mean']} ms/image (nano) contre "
        f"{c['speed']['inference_ms_per_image_mean']} ms/image (small).\n")

    add("## 3. Résultats par classe (test, AP@0,5)\n")
    add("| Classe | Référence | Candidate | Écart |")
    add("|---|---|---|---|")
    bc = {d["class"]: d for d in b["ultralytics"]["per_class"]}
    cc = {d["class"]: d for d in c["ultralytics"]["per_class"]}
    for cl in CLASSES:
        if cl in bc and cl in cc:
            add(f"| {cl} | {bc[cl]['ap50']:.3f} | {cc[cl]['ap50']:.3f} | {_delta(bc[cl]['ap50'], cc[cl]['ap50'])} |")
    add("")

    add(f"## 4. Classe cible « {TARGET_CLASS} » et alertes\n")
    add("| Mesure (test, à θ_plastic choisi sur val) | Référence | Candidate |")
    add("|---|---|---|")
    bp, cp = b["at_threshold"], c["at_threshold"]
    add(f"| θ_plastic | {bp['plastic_threshold']} | {cp['plastic_threshold']} |")
    for k, lab in (("precision", "Précision (objets)"), ("recall", "Rappel (objets)"), ("f1", "F1 (objets)")):
        add(f"| {lab} | {bp['plastic'][k]:.3f} | {cp['plastic'][k]:.3f} |")
    bi, ci = bp["image_level_plastic_alert"], cp["image_level_plastic_alert"]
    add(f"| Fausses alertes sur images sans plastique | {bi['false_alert_rate_on_images_without_plastic']} "
        f"({bi['fp']}/{bi['images_without_plastic']}) | {ci['false_alert_rate_on_images_without_plastic']} "
        f"({ci['fp']}/{ci['images_without_plastic']}) |")
    add("\n> Limite : TACO ne contient pas d'image sans déchet. Les « images sans plastique » sont des images contenant "
        "d'autres déchets (verre, métal, papier) : le taux ci-dessus est un indicateur de confusion plastique/non-plastique, "
        "pas un taux de fausses alertes sur de vrais fonds propres.\n")

    add("## 5. Analyse d'erreurs (test, rappel à θ global)\n")
    for tag, res in (("Référence", b), ("Candidate", c)):
        add(f"**{tag} — par taille d'objet** : " + " ; ".join(
            f"{r['bucket']} : {r['recall']} (n={r['n_objects']})" for r in res["error_analysis"]["recall_by_object_size"]))
        add(f"\n**{tag} — par luminosité** : " + " ; ".join(
            f"{r['bucket']} : {r['recall']} (n={r['n_objects']})" for r in res["error_analysis"]["recall_by_brightness"]))
        add(f"\n**{tag} — images les plus problématiques** : " + ", ".join(
            f"{w['image']} (FP {w['fp']}, FN {w['fn']})" for w in res["error_analysis"]["worst_images"][:5]) + "\n")
    add("_L'occultation n'étant pas annotée dans TACO, elle n'est pas analysée quantitativement._\n")

    add("## 6. Conclusion (générée à partir des chiffres)\n")
    d50 = c["ultralytics"]["map50"] - b["ultralytics"]["map50"]
    d5095 = c["ultralytics"]["map50_95"] - b["ultralytics"]["map50_95"]
    df1 = cp["overall"]["f1"] - bp["overall"]["f1"]
    if d50 > 0.01 and d5095 > 0.005:
        verdict = "La méthode candidate fait **mieux** que la référence sur le test"
    elif d50 < -0.01 and d5095 < -0.005:
        verdict = "La méthode candidate fait **moins bien** que la référence sur le test"
    else:
        verdict = "La méthode candidate et la référence sont **comparables** (écart non significatif) sur le test"
    add(f"{verdict} : ΔmAP@0,5 = {d50:+.3f}, ΔmAP@0,5:0,95 = {d5095:+.3f}, ΔF1(θ) = {df1:+.3f}. "
        f"Le candidat est plus lent à l'inférence ({c['speed']['inference_ms_per_image_mean']} ms contre "
        f"{b['speed']['inference_ms_per_image_mean']} ms par image).\n")
    add("**Limites** : une seule graine par modèle (pas d'intervalle de confiance) ; jeu de test restreint "
        f"({b['n_images']} images issues de seulement quelques lots d'origine) ; classe `other` très rare ; "
        "aucune image sans déchet ; les écarts faibles ne doivent pas être interprétés comme une supériorité établie.\n")

    add("## 7. Reproductibilité\n")
    for tag, run in (("Référence", baseline), ("Candidate", candidate)):
        cfg_path = MODELS_DIR / run / "run_config.json"
        if cfg_path.exists():
            cfg = json.loads(cfg_path.read_text())
            env = cfg.get("environment", {})
            add(f"- **{tag}** (`{run}`) : poids de départ `{cfg['start_weights']}`, graine {cfg['train_args'].get('seed')}, "
                f"{cfg['train_args'].get('epochs')} epochs, imgsz {cfg['train_args'].get('imgsz')}, durée {cfg['duration_seconds']} s ; "
                f"Python {env.get('python')}, torch {env.get('torch')}, ultralytics {env.get('ultralytics')}, "
                f"GPU {env.get('gpu', 'aucun / non détecté')}.")
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    out = REPORT_DIR / "evaluation_report.md"
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"Rapport écrit : {out}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", help="nom du run (dossier dans ai/models)")
    ap.add_argument("--split", choices=["val", "test"], default="val")
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--device", default=None)
    ap.add_argument("--threshold", type=float, default=None, help="forcer θ (sinon lu dans threshold.json)")
    ap.add_argument("--compare", action="store_true", help="générer docs/report/evaluation_report.md")
    ap.add_argument("--baseline", default=BASELINE_RUN)
    ap.add_argument("--candidate", default=CANDIDATE_RUN)
    args = ap.parse_args()
    if args.compare:
        build_report(args.baseline, args.candidate)
        return 0
    if not args.run:
        ap.error("--run est requis (ou --compare)")
    evaluate(args.run, args.split, args.imgsz, args.device, args.threshold)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
