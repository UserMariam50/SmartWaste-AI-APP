# Catalogue de requêtes SQL (Q1 à Q8)

Chaque requête est numérotée avec **besoin**, **code**, **données** et **résultat attendu** (cahier des charges §7.3).

**Données** : `database/postgresql/fixture_small.sql` — 6 médias, 3 lots, 2 versions de modèle, 11 détections, 4 alertes (2 « nouvelle », 1 « acquittee », 1 « faux_positif »). Les résultats ci-dessous sont ceux **obtenus** sur cette fixture et **vérifiés par `tests/test_sql.py`** ; ils sont aussi calculables à la main.

Détail de la fixture : média 1 (3 dét., lot A, modèle nano) · média 2 (2, lot A, nano) · média 3 (4, lot B, small) · média 4 (1, lot B, small) · média 5 (1, lot B, nano) · média 6 (aucune).

Exécution : `psql -d smartwaste -f database/postgresql/queries.sql`

## Q1

- Besoin : nombre de détections et d'alertes par lot d'import.
- Type   : agrégation (LEFT JOIN pour garder les lots vides ; sous-requêtes pour éviter
-          le produit détection x alerte qui fausserait COUNT).

```sql
SELECT b.batch_id,
       b.source_name,
       b.statut,
       COUNT(d.detection_id)                                   AS nb_detections,
       COALESCE(SUM(a.nb_alertes), 0)                          AS nb_alertes
FROM import_batch b
LEFT JOIN detection d ON d.batch_id = b.batch_id
LEFT JOIN (SELECT detection_id, COUNT(*) AS nb_alertes FROM alert GROUP BY detection_id) a
       ON a.detection_id = d.detection_id
GROUP BY b.batch_id, b.source_name, b.statut
ORDER BY b.batch_id;
```

**Résultat obtenu (3 ligne(s))** :

| batch_id | source_name | statut | nb_detections | nb_alertes |
|---|---|---|---|---|
| 1 | lot-A | persiste | 5 | 2 |
| 2 | lot-B | persiste | 6 | 2 |
| 3 | lot-C | recu | 0 | 0 |

## Q2

- Besoin : nombre de détections par classe et par version du modèle.
- Type   : jointure + agrégation.

```sql
SELECT mv.version,
       wc.label                    AS classe,
       COUNT(*)                    AS nb_detections,
       ROUND(AVG(d.confidence), 3) AS confiance_moyenne
FROM detection d
JOIN waste_class   wc ON wc.class_id         = d.class_id
JOIN model_version mv ON mv.model_version_id = d.model_version_id
GROUP BY mv.version, wc.label
ORDER BY mv.version, nb_detections DESC, wc.label;
```

**Résultat obtenu (7 ligne(s))** :

| version | classe | nb_detections | confiance_moyenne |
|---|---|---|---|
| v_nano | plastic | 4 | 0.688 |
| v_nano | metal | 1 | 0.600 |
| v_nano | paper | 1 | 0.700 |
| v_small | plastic | 2 | 0.865 |
| v_small | glass | 1 | 0.880 |
| v_small | metal | 1 | 0.990 |
| v_small | other | 1 | 0.300 |

## Q3

- Besoin : médias contenant le plus de détections (10 premiers).
- Type   : jointure + agrégation. Départage des ex æquo par media_id (résultat déterministe).

```sql
SELECT m.media_id,
       m.file_name,
       COUNT(d.detection_id) AS nb_detections
FROM media m
JOIN detection d ON d.media_id = m.media_id
GROUP BY m.media_id, m.file_name
ORDER BY nb_detections DESC, m.media_id
LIMIT 10;
```

**Résultat obtenu (5 ligne(s))** :

| media_id | file_name | nb_detections |
|---|---|---|
| 3 | batch_2/c.jpg | 4 |
| 1 | batch_1/a.jpg | 3 |
| 2 | batch_1/b.jpg | 2 |
| 4 | batch_2/d.jpg | 1 |
| 5 | batch_2/e.jpg | 1 |

## Q4

- Besoin : alertes non acquittées (statut « nouvelle ») avec leur média et leur classe.
- Type   : jointure.

```sql
SELECT a.alert_id,
       a.alert_type,
       a.created_at,
       m.media_id,
       m.file_name,
       wc.label      AS classe,
       d.confidence
FROM alert a
JOIN detection   d  ON d.detection_id = a.detection_id
JOIN media       m  ON m.media_id     = d.media_id
JOIN waste_class wc ON wc.class_id    = d.class_id
WHERE a.statut = 'nouvelle'
ORDER BY a.created_at, a.alert_id;
```

**Résultat obtenu (2 ligne(s))** :

| alert_id | alert_type | created_at | media_id | file_name | classe | confidence |
|---|---|---|---|---|---|---|
| 3 | plastic_confidence | 2026-11-21 21:08:54 | 3 | batch_2/c.jpg | plastic | 0.9200 |
| 4 | plastic_confidence | 2026-11-21 21:08:54 | 3 | batch_2/c.jpg | plastic | 0.8100 |

## Q5

- Besoin : distribution de la confiance par tranches de 0,1 (tranche 9 = [0,9 ; 1,0]).
- Type   : agrégation. LEAST(…, 9) range la confiance exactement égale à 1,0 dans la dernière tranche.

```sql
SELECT LEAST(FLOOR(confidence * 10)::INT, 9)                                   AS tranche,
       TO_CHAR(LEAST(FLOOR(confidence * 10), 9) / 10.0, 'FM0.0') || ' - ' ||
       TO_CHAR(LEAST(FLOOR(confidence * 10), 9) / 10.0 + 0.1, 'FM0.0')         AS intervalle,
       COUNT(*)                                                                AS nb_detections
FROM detection
GROUP BY 1, 2
ORDER BY 1;
```

**Résultat obtenu (7 ligne(s))** :

| tranche | intervalle | nb_detections |
|---|---|---|
| 3 | 0.3 - 0.4 | 1 |
| 4 | 0.4 - 0.5 | 1 |
| 5 | 0.5 - 0.6 | 1 |
| 6 | 0.6 - 0.7 | 1 |
| 7 | 0.7 - 0.8 | 1 |
| 8 | 0.8 - 0.9 | 3 |
| 9 | 0.9 - 1.0 | 3 |

## Q6

- Besoin : médias sans aucune détection.
- Type   : sous-requête corrélée (NOT EXISTS ; plus sûr que NOT IN face aux valeurs NULL).

```sql
SELECT m.media_id, m.file_name, m.split
FROM media m
WHERE NOT EXISTS (SELECT 1 FROM detection d WHERE d.media_id = m.media_id)
ORDER BY m.media_id;
```

**Résultat obtenu (1 ligne(s))** :

| media_id | file_name | split |
|---|---|---|
| 6 | batch_3/f.jpg | train |

## Q7

- Besoin : part de chaque classe dans le total des détections.
- Type   : CTE (les 5 classes apparaissent, même à 0 détection).

```sql
WITH totaux AS (
    SELECT class_id, COUNT(*) AS n
    FROM detection
    GROUP BY class_id
), total_global AS (
    SELECT COALESCE(SUM(n), 0) AS t FROM totaux
)
SELECT wc.label                                         AS classe,
       COALESCE(t.n, 0)                                 AS nb_detections,
       CASE WHEN g.t = 0 THEN 0
            ELSE ROUND(100.0 * COALESCE(t.n, 0) / g.t, 2) END AS part_pct
FROM waste_class wc
CROSS JOIN total_global g
LEFT JOIN totaux t ON t.class_id = wc.class_id
ORDER BY wc.class_id;
```

**Résultat obtenu (5 ligne(s))** :

| classe | nb_detections | part_pct |
|---|---|---|
| plastic | 6 | 54.55 |
| glass | 1 | 9.09 |
| metal | 2 | 18.18 |
| paper | 1 | 9.09 |
| other | 1 | 9.09 |

## Q8

- Besoin : taux de fausses alertes par version du modèle
-          = alertes classées « faux_positif » / alertes déclenchées.
- Type   : jointure + agrégation. NULLIF évite la division par zéro ;
-          nb_traitees (acquittée ou faux positif) montre la part réellement relue par l'opérateur.

```sql
SELECT mv.version,
       COUNT(a.alert_id)                                                    AS nb_alertes,
       COUNT(*) FILTER (WHERE a.statut = 'faux_positif')                    AS nb_faux_positifs,
       COUNT(*) FILTER (WHERE a.statut IN ('acquittee', 'faux_positif'))    AS nb_traitees,
       ROUND(100.0 * COUNT(*) FILTER (WHERE a.statut = 'faux_positif')
             / NULLIF(COUNT(a.alert_id), 0), 2)                             AS taux_faux_positifs_pct
FROM model_version mv
JOIN detection d ON d.model_version_id = mv.model_version_id
JOIN alert     a ON a.detection_id     = d.detection_id
GROUP BY mv.version
ORDER BY mv.version;
```

**Résultat obtenu (2 ligne(s))** :

| version | nb_alertes | nb_faux_positifs | nb_traitees | taux_faux_positifs_pct |
|---|---|---|---|---|
| v_nano | 2 | 1 | 2 | 50.00 |
| v_small | 2 | 0 | 0 | 0.00 |
