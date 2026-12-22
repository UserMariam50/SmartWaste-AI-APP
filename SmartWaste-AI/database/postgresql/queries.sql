-- =============================================================================
-- SmartWaste AI - Catalogue de requêtes Q1 à Q8 (tâche M10)
-- Chaque requête : besoin, type, code. Les données et résultats attendus (sur
-- fixture_small.sql) sont dans docs/database/queries_catalog.md et vérifiés par
-- tests/test_sql.py. Les marqueurs « -- @Qn » servent au découpage par les tests.
-- Exécution : psql -d smartwaste -f database/postgresql/queries.sql
-- =============================================================================


-- @Q1
-- Besoin : nombre de détections et d'alertes par lot d'import.
-- Type   : agrégation (LEFT JOIN pour garder les lots vides ; sous-requêtes pour éviter
--          le produit détection x alerte qui fausserait COUNT).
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


-- @Q2
-- Besoin : nombre de détections par classe et par version du modèle.
-- Type   : jointure + agrégation.
SELECT mv.version,
       wc.label                    AS classe,
       COUNT(*)                    AS nb_detections,
       ROUND(AVG(d.confidence), 3) AS confiance_moyenne
FROM detection d
JOIN waste_class   wc ON wc.class_id         = d.class_id
JOIN model_version mv ON mv.model_version_id = d.model_version_id
GROUP BY mv.version, wc.label
ORDER BY mv.version, nb_detections DESC, wc.label;


-- @Q3
-- Besoin : médias contenant le plus de détections (10 premiers).
-- Type   : jointure + agrégation. Départage des ex æquo par media_id (résultat déterministe).
SELECT m.media_id,
       m.file_name,
       COUNT(d.detection_id) AS nb_detections
FROM media m
JOIN detection d ON d.media_id = m.media_id
GROUP BY m.media_id, m.file_name
ORDER BY nb_detections DESC, m.media_id
LIMIT 10;


-- @Q4
-- Besoin : alertes non acquittées (statut « nouvelle ») avec leur média et leur classe.
-- Type   : jointure.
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


-- @Q5
-- Besoin : distribution de la confiance par tranches de 0,1 (tranche 9 = [0,9 ; 1,0]).
-- Type   : agrégation. LEAST(…, 9) range la confiance exactement égale à 1,0 dans la dernière tranche.
SELECT LEAST(FLOOR(confidence * 10)::INT, 9)                                   AS tranche,
       TO_CHAR(LEAST(FLOOR(confidence * 10), 9) / 10.0, 'FM0.0') || ' - ' ||
       TO_CHAR(LEAST(FLOOR(confidence * 10), 9) / 10.0 + 0.1, 'FM0.0')         AS intervalle,
       COUNT(*)                                                                AS nb_detections
FROM detection
GROUP BY 1, 2
ORDER BY 1;


-- @Q6
-- Besoin : médias sans aucune détection.
-- Type   : sous-requête corrélée (NOT EXISTS ; plus sûr que NOT IN face aux valeurs NULL).
SELECT m.media_id, m.file_name, m.split
FROM media m
WHERE NOT EXISTS (SELECT 1 FROM detection d WHERE d.media_id = m.media_id)
ORDER BY m.media_id;


-- @Q7
-- Besoin : part de chaque classe dans le total des détections.
-- Type   : CTE (les 5 classes apparaissent, même à 0 détection).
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


-- @Q8
-- Besoin : taux de fausses alertes par version du modèle
--          = alertes classées « faux_positif » / alertes déclenchées.
-- Type   : jointure + agrégation. NULLIF évite la division par zéro ;
--          nb_traitees (acquittée ou faux positif) montre la part réellement relue par l'opérateur.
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
