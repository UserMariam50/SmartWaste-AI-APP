"""Mesure avant/après des index (tâche M11, exigence SQL-05).

Protocole : pour chaque requête, 10 répétitions de EXPLAIN (ANALYZE) SANS l'index (supprimé dans
une transaction ANNULÉE à la fin : rien n'est modifié durablement) puis AVEC l'index ; on rapporte
médiane / min / max du temps d'exécution et si le plan utilise un index. Un index peut ne pas
être utilisé (requête peu sélective, petite table) : le commentaire du résultat doit l'expliquer.

Prérequis : base chargée avec un volume réaliste, par exemple
    psql -d smartwaste -v n=200000 -f database/postgresql/seed_demo.sql
Usage :
    python database/postgresql/benchmark.py [--runs 10] [--out docs/database/index_benchmark.md]
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from database.postgresql.db import connect  # noqa: E402

BENCHMARKS = [
    ("B1 - détections d'un média (idx_detection_media_id)", ["idx_detection_media_id"],
     "SELECT * FROM detection WHERE media_id = (SELECT MAX(media_id) FROM media) - 7"),
    ("B2 - alertes « faux_positif » (idx_alert_statut)", ["idx_alert_statut"],
     "SELECT alert_id FROM alert WHERE statut = 'faux_positif'"),
    ("B3 - Q4 : alertes « nouvelle » avec média et classe (idx_alert_statut + jointures)",
     ["idx_alert_statut", "idx_alert_detection_id"],
     """SELECT a.alert_id, m.file_name, wc.label FROM alert a
        JOIN detection d ON d.detection_id = a.detection_id JOIN media m ON m.media_id = d.media_id
        JOIN waste_class wc ON wc.class_id = d.class_id WHERE a.statut = 'nouvelle'"""),
    ("B4 - Q2 : détections par classe et version (idx_detection_class_model)", ["idx_detection_class_model"],
     """SELECT mv.version, wc.label, COUNT(*) FROM detection d
        JOIN waste_class wc ON wc.class_id = d.class_id JOIN model_version mv ON mv.model_version_id = d.model_version_id
        GROUP BY mv.version, wc.label"""),
    ("B5 - détections d'un lot d'import (idx_detection_batch_id)", ["idx_detection_batch_id"],
     "SELECT COUNT(*) FROM detection WHERE batch_id = (SELECT MAX(batch_id) FROM import_batch)"),
]


def uses_index(node: dict) -> bool:
    if "Index" in node.get("Node Type", ""):
        return True
    return any(uses_index(c) for c in node.get("Plans", []))


def explain(conn, sql: str, runs: int) -> tuple[list[float], bool]:
    times, idx = [], False
    for _ in range(runs):
        plan = conn.execute("EXPLAIN (ANALYZE, FORMAT JSON) " + sql).fetchone()[0][0]
        times.append(plan["Execution Time"])
        idx = uses_index(plan["Plan"])
    return times, idx


def fmt(times: list[float]) -> str:
    return f"{statistics.median(times):.2f} / {min(times):.2f} / {max(times):.2f}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=int, default=10)
    ap.add_argument("--out", default=None, help="fichier Markdown de sortie")
    args = ap.parse_args()

    lines = ["| Requête | Sans index (méd./min/max ms) | Plan | Avec index (méd./min/max ms) | Plan | Gain (médiane) |",
             "|---|---|---|---|---|---|"]
    with connect() as conn:
        n = conn.execute("SELECT COUNT(*) FROM detection").fetchone()[0]
        n_alert = conn.execute("SELECT COUNT(*) FROM alert").fetchone()[0]
        if n < 10000:
            print(f"Seulement {n} détections : chargez un volume réaliste (seed_demo.sql) sinon les mesures sont peu parlantes.")
        conn.execute("ANALYZE")
        for title, indexes, sql in BENCHMARKS:
            conn.execute("SAVEPOINT bench")
            for ix in indexes:
                conn.execute(f"DROP INDEX IF EXISTS {ix}")  # noms fixes ci-dessus, aucune donnée externe
            without, idx_without = explain(conn, sql, args.runs)
            conn.execute("ROLLBACK TO SAVEPOINT bench")      # les index reviennent
            with_ix, idx_with = explain(conn, sql, args.runs)
            gain = statistics.median(without) / statistics.median(with_ix) if statistics.median(with_ix) else float("nan")
            lines.append(f"| {title} | {fmt(without)} | {'index' if idx_without else 'séquentiel'} | "
                         f"{fmt(with_ix)} | {'index' if idx_with else 'séquentiel'} | ×{gain:.1f} |")
        conn.rollback()  # rien n'est conservé

    header = [f"# Mesure des index ({n} détections, {n_alert} alertes, {args.runs} répétitions par mesure)\n",
              "Temps = `Execution Time` d'`EXPLAIN (ANALYZE)` en ms (cache chaud). « Plan » : le planificateur a-t-il "
              "réellement utilisé un index ? Un gain ×1,0 avec plan « séquentiel » signifie que l'index n'est pas utilisé "
              "(requête peu sélective : lire toute la table est moins cher que passer par l'index).\n"]
    text = "\n".join(header + lines) + "\n"
    print(text)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"-> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
