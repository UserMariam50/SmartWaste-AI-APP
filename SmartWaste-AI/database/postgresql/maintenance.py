"""Sauvegarde et restauration vérifiée de PostgreSQL (tâche M11, exigence SQL-07).

Multiplateforme (Windows / Linux / macOS) : s'appuie sur pg_dump / pg_restore, qui doivent être
dans le PATH (installés avec PostgreSQL). Le mot de passe est lu dans PGPASSWORD / DATABASE_URL,
jamais passé en argument.

Usage :
    python database/postgresql/maintenance.py backup                         # -> backups/smartwaste_AAAAMMJJ_HHMMSS.dump
    python database/postgresql/maintenance.py restore --file backups/x.dump --target smartwaste_restore
    python database/postgresql/maintenance.py verify  --target smartwaste_restore
    python database/postgresql/maintenance.py drill                          # sauvegarde + restauration + vérification

`verify` compare la base source et la base restaurée : nombre de lignes de chaque table ET empreinte
(md5) des clés/valeurs essentielles (media, detection, alert) -> « restauration vérifiée sur les données clés ».
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from database.postgresql.db import dsn  # noqa: E402

BACKUP_DIR = Path(__file__).resolve().parents[2] / "backups"
TABLES = ["waste_class", "media", "model_version", "import_batch", "detection", "alert", "eval_result"]
# empreintes sur les colonnes clés (ordre déterministe)
FINGERPRINTS = {
    "media": "SELECT md5(string_agg(media_id || ':' || file_name || ':' || nb_detections, ',' ORDER BY media_id)) FROM media",
    "detection": "SELECT md5(string_agg(detection_id || ':' || event_id || ':' || rang || ':' || class_id || ':' || confidence, ',' ORDER BY detection_id)) FROM detection",
    "alert": "SELECT md5(string_agg(alert_id || ':' || detection_id || ':' || statut, ',' ORDER BY alert_id)) FROM alert",
}


def conn_params(dbname: str | None = None) -> dict:
    p = {k: v for k, v in conninfo_to_dict(dsn()).items() if v}
    if dbname:
        p["dbname"] = dbname
    return p


def pg_env_args(dbname: str | None = None) -> tuple[list[str], dict]:
    """Arguments de connexion pour pg_dump / pg_restore + environnement (mot de passe via PGPASSWORD)."""
    import os

    p = conn_params(dbname)
    args = []
    for flag, key in (("-h", "host"), ("-p", "port"), ("-U", "user"), ("-d", "dbname")):
        if p.get(key):
            args += [flag, str(p[key])]
    env = dict(os.environ)
    if p.get("password"):
        env["PGPASSWORD"] = p["password"]
    return args, env


def need(tool: str) -> str:
    path = shutil.which(tool)
    if not path:
        raise SystemExit(f"{tool} introuvable dans le PATH : installez les outils clients PostgreSQL et ajoutez leur dossier bin au PATH.")
    return path


def backup(out: Path | None = None) -> Path:
    BACKUP_DIR.mkdir(exist_ok=True)
    out = out or BACKUP_DIR / f"smartwaste_{datetime.now():%Y%m%d_%H%M%S}.dump"
    args, env = pg_env_args()
    subprocess.run([need("pg_dump"), "-Fc", "--no-owner", *args, "-f", str(out)], check=True, env=env)
    print(f"Sauvegarde : {out} ({out.stat().st_size / 1024:.0f} Ko)")
    return out


def restore(file: Path, target: str) -> None:
    with psycopg.connect(make_conninfo(**conn_params("postgres")), autocommit=True) as c:
        c.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(target)))
        c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(target)))
    args, env = pg_env_args(target)
    subprocess.run([need("pg_restore"), "--no-owner", "--exit-on-error", *args, str(file)], check=True, env=env)
    print(f"Restauration de {file.name} dans la base « {target} » terminée.")


def verify(target: str) -> bool:
    ok = True
    with psycopg.connect(make_conninfo(**conn_params())) as src, psycopg.connect(make_conninfo(**conn_params(target))) as dst:
        print(f"{'table':14s} {'source':>10s} {'restaurée':>10s}")
        for t in TABLES:
            a = src.execute(sql.SQL("SELECT COUNT(*) FROM {}").format(sql.Identifier(t))).fetchone()[0]
            b = dst.execute(sql.SQL("SELECT COUNT(*) FROM {}").format(sql.Identifier(t))).fetchone()[0]
            flag = "OK" if a == b else "DIFFÉRENT"
            ok &= a == b
            print(f"{t:14s} {a:10d} {b:10d}  {flag}")
        for t, q in FINGERPRINTS.items():
            a, b = src.execute(q).fetchone()[0], dst.execute(q).fetchone()[0]
            ok &= a == b
            print(f"empreinte {t:10s} {'identique' if a == b else 'DIFFÉRENTE'}")
    print("RESTAURATION VÉRIFIÉE" if ok else "ÉCHEC DE LA VÉRIFICATION")
    return ok


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("backup")
    r = sub.add_parser("restore")
    r.add_argument("--file", required=True, type=Path)
    r.add_argument("--target", default="smartwaste_restore")
    v = sub.add_parser("verify")
    v.add_argument("--target", default="smartwaste_restore")
    d = sub.add_parser("drill")
    d.add_argument("--target", default="smartwaste_restore")
    a = ap.parse_args()

    if a.cmd == "backup":
        backup()
    elif a.cmd == "restore":
        restore(a.file, a.target)
    elif a.cmd == "verify":
        return 0 if verify(a.target) else 1
    else:
        f = backup()
        restore(f, a.target)
        return 0 if verify(a.target) else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
