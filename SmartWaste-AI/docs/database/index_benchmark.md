# Mesure des index (200000 détections, 37368 alertes, 10 répétitions par mesure)

Temps = `Execution Time` d'`EXPLAIN (ANALYZE)` en ms (cache chaud). « Plan » : le planificateur a-t-il réellement utilisé un index ? Un gain ×1,0 avec plan « séquentiel » signifie que l'index n'est pas utilisé (requête peu sélective : lire toute la table est moins cher que passer par l'index).

| Requête | Sans index (méd./min/max ms) | Plan | Avec index (méd./min/max ms) | Plan | Gain (médiane) |
|---|---|---|---|---|---|
| B1 - détections d'un média (idx_detection_media_id) | 13.82 / 12.43 / 16.41 | index | 0.02 / 0.02 / 0.05 | index | ×789.7 |
| B2 - alertes « faux_positif » (idx_alert_statut) | 2.70 / 2.54 / 3.07 | séquentiel | 1.43 / 1.37 / 1.72 | index | ×1.9 |
| B3 - Q4 : alertes « nouvelle » avec média et classe (idx_alert_statut + jointures) | 62.69 / 59.17 / 89.65 | séquentiel | 65.86 / 61.85 / 77.12 | séquentiel | ×1.0 |
| B4 - Q2 : détections par classe et version (idx_detection_class_model) | 62.50 / 60.32 / 75.21 | séquentiel | 64.06 / 59.61 / 77.53 | séquentiel | ×1.0 |
| B5 - détections d'un lot d'import (idx_detection_batch_id) | 23.76 / 22.28 / 25.31 | séquentiel | 25.61 / 24.16 / 32.23 | séquentiel | ×0.9 |

## Lecture des résultats (à adapter à vos propres mesures)

- **B1 — `idx_detection_media_id`** : requête très sélective (quelques lignes parmi 200 000). Le planificateur passe d'un balayage séquentiel complet à un accès par index : gain de plusieurs centaines de fois. C'est le cas d'école de l'index sur une clé étrangère de jointure.
- **B2 — `idx_alert_statut`** : gain modeste. Sans index, la table `alert` est petite (≈ 37 000 lignes) et le balayage séquentiel reste rapide ; avec l'index, le planificateur choisit un accès par index car « faux_positif » ne représente qu'environ 20 % des alertes.
- **B3 (Q4), B4 (Q2), B5 — index non utilisés ou sans gain** : ces requêtes lisent une **grande fraction ou la totalité** de la table (agrégation sur toutes les détections ; un seul lot contient toutes les lignes ; « nouvelle » ≈ 50 % des alertes). Dans ce cas un balayage séquentiel est moins coûteux que des allers-retours via l'index : **le planificateur a raison de ne pas l'utiliser**, et l'index n'apporte rien (il coûte même un peu d'espace et ralentit les écritures).
- **Conclusion pour le jury** : un index n'est utile que si la requête est *sélective*. On le démontre ici par la mesure (`EXPLAIN ANALYZE`), pas par principe. Les index de B3 à B5 sont conservés car la sélectivité change avec des données réelles (par exemple peu d'alertes « nouvelle » en exploitation) ; à réévaluer sur les données finales.
- **Limites** : données synthétiques (`seed_demo.sql`), cache chaud, une seule machine, 10 répétitions.

Reproduire : `psql -d smartwaste -v n=200000 -f database/postgresql/seed_demo.sql` puis `python database/postgresql/benchmark.py --out docs/database/index_benchmark.md` (puis `cleanup_demo.sql`).
