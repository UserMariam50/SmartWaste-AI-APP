"""Scripts d'insertion des données dans PostgreSQL (livrable M09/M10).

Usage (la base et le schéma doivent exister : voir database/postgresql/README.md) :
    python database/postgresql/load_data.py init       # schema.sql + transactions.sql + indexes.sql
    python database/postgresql/load_data.py media      # data/processed/split_manifest.csv -> media (+ lot d'import)
    python database/postgresql/load_data.py models     # ai/models/*/run_config.json -> model_version
    python database/postgresql/load_data.py eval       # ai/models/eval/*.json -> eval_result
    python database/postgresql/load_data.py all        # init + media + models + eval

Tous les chargements sont IDEMPOTENTS (UPSERT) : on peut les relancer sans doublon.
media_id = identifiant TACO de l'image (partagé avec MongoDB, `_id` des documents annotations).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pandas as pd  # noqa: E402
from psycopg.types.json import Jsonb  # noqa: E402

from ai.config import EVAL_DIR, MODELS_DIR, PROCESSED_DIR  # noqa: E402
from database.postgresql.db import connect, run_script  # noqa: E402


def init(conn) -> None:
    for f in ("schema.sql", "transactions.sql", "indexes.sql"):
        run_script(conn, f)
    print("Schéma, fonction transactionnelle et index créés.")


def load_media(conn) -> int:
    manifest = PROCESSED_DIR / "split_manifest.csv"
    if not manifest.exists():
        raise SystemExit("data/processed/split_manifest.csv absent : lancez ai/prepare_dataset.py.")
    df = pd.read_csv(manifest)
    data_version = hashlib.sha256(manifest.read_bytes()).hexdigest()[:16]

    # un seul lot par version de données : rejouer le chargement réutilise le lot existant
    existing = conn.execute(
        "SELECT batch_id FROM import_batch WHERE source_name = 'TACO-initial-import' AND data_version = %s ORDER BY batch_id",
        (data_version,),
    ).fetchone()
    if existing:
        batch_id = existing[0]
        conn.execute("UPDATE import_batch SET statut = 'recu', n_received = %s, updated_at = now() WHERE batch_id = %s",
                     (len(df), batch_id))
    else:
        batch_id = conn.execute(
            """INSERT INTO import_batch (source_name, statut, data_version, n_received)
               VALUES ('TACO-initial-import', 'recu', %s, %s) RETURNING batch_id""",
            (data_version, len(df)),
        ).fetchone()[0]

    rows = [
        (int(r.media_id), r.file_name, "image", int(r.width), int(r.height), r.split, r.source_group,
         None if pd.isna(r.url) else r.url)
        for r in df.itertuples(index=False)
    ]
    with conn.cursor() as cur:
        cur.executemany(
            """INSERT INTO media (media_id, file_name, media_type, width, height, split, source_group, source_url)
               OVERRIDING SYSTEM VALUE VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (media_id) DO UPDATE SET
                   file_name = EXCLUDED.file_name, width = EXCLUDED.width, height = EXCLUDED.height,
                   split = EXCLUDED.split, source_group = EXCLUDED.source_group, source_url = EXCLUDED.source_url""",
            rows,
        )
    # la séquence doit dépasser les identifiants TACO insérés explicitement
    conn.execute("SELECT setval(pg_get_serial_sequence('media', 'media_id'), (SELECT MAX(media_id) FROM media))")
    conn.execute(
        """UPDATE import_batch SET statut = 'persiste', n_validated = %s, n_persisted = %s, updated_at = now()
           WHERE batch_id = %s""",
        (len(rows), len(rows), batch_id),
    )
    print(f"{len(rows)} médias chargés (lot d'import {batch_id}, data_version {data_version}).")
    return len(rows)


def load_models(conn) -> int:
    n = 0
    for cfg_path in sorted(MODELS_DIR.glob("*/run_config.json")):
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        arch = Path(cfg.get("start_weights", "")).stem or None
        params = {"train_args": cfg.get("train_args"), "rfs": cfg.get("rfs"),
                  "environment": cfg.get("environment"), "preset": cfg.get("preset")}
        conn.execute(
            """INSERT INTO model_version (version, architecture, trained_at, params, weights_path)
               VALUES (%s, %s, %s, %s, %s)
               ON CONFLICT (version) DO UPDATE SET architecture = EXCLUDED.architecture,
                   trained_at = EXCLUDED.trained_at, params = EXCLUDED.params, weights_path = EXCLUDED.weights_path""",
            (cfg["run"], arch, cfg.get("finished_at"), Jsonb(params), cfg.get("best_weights")),
        )
        n += 1
    print(f"{n} version(s) de modèle chargée(s).")
    return n


def _metric_rows(res: dict) -> list[tuple[str, float, str]]:
    """Aplatit un JSON d'évaluation en lignes (métrique, valeur, sous-ensemble)."""
    split = res["split"]
    u, t = res["ultralytics"], res["at_threshold"]
    rows = [(k, u[k], split) for k in ("map50", "map50_95", "precision", "recall", "f1")]
    rows += [("threshold", t["threshold_all_classes"], split)]
    rows += [(f"{k}_at_threshold", t["overall"][k], split) for k in ("precision", "recall", "f1")]
    rows += [("inference_ms_per_image", res["speed"]["inference_ms_per_image_mean"], split)]
    for d in u["per_class"]:
        sub = f"{split}|{d['class']}"
        rows += [(k, d[k], sub) for k in ("ap50", "ap50_95", "precision", "recall", "f1")]
    pl = t["plastic"]
    sub = f"{split}|plastic"
    rows += [("threshold", t["plastic_threshold"], sub)]
    rows += [(f"{k}_at_threshold", pl[k], sub) for k in ("precision", "recall", "f1")]
    fa = t["image_level_plastic_alert"].get("false_alert_rate_on_images_without_plastic")
    if fa is not None:
        rows += [("false_alert_rate_images_without_plastic", fa, sub)]
    return rows


def load_eval(conn) -> int:
    n = 0
    for p in sorted(EVAL_DIR.glob("*_*.json")):
        res = json.loads(p.read_text(encoding="utf-8"))
        if "ultralytics" not in res:
            continue
        mv = conn.execute(
            """INSERT INTO model_version (version) VALUES (%s)
               ON CONFLICT (version) DO UPDATE SET version = EXCLUDED.version RETURNING model_version_id""",
            (res["run"],),
        ).fetchone()[0]
        with conn.cursor() as cur:
            cur.executemany(
                """INSERT INTO eval_result (model_version_id, metric_name, metric_value, subset)
                   VALUES (%s, %s, %s, %s)
                   ON CONFLICT (model_version_id, metric_name, subset)
                   DO UPDATE SET metric_value = EXCLUDED.metric_value, computed_at = now()""",
                [(mv, name, float(val), sub) for name, val, sub in _metric_rows(res)],
            )
        n += 1
    print(f"{n} fichier(s) d'évaluation chargé(s).")
    return n


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["init", "media", "models", "eval", "all"])
    step = ap.parse_args().step
    with connect() as conn:  # COMMIT final, ROLLBACK si exception
        if step in ("init", "all"):
            init(conn)
        if step in ("media", "all"):
            load_media(conn)
        if step in ("models", "all"):
            load_models(conn)
        if step in ("eval", "all"):
            load_eval(conn)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
