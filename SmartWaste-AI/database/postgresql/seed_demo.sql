-- =============================================================================
-- Données SYNTHÉTIQUES de volume (tests d'index, démonstrations). Jamais pour l'évaluation !
-- Tout est rattaché au lot « DEMO_SYNTHETIC » et à la version de modèle « demo_v0 »,
-- avec des media_id >= 1 000 000 : suppression simple avec cleanup_demo.sql.
--
--   psql -d smartwaste -v n=200000 -f database/postgresql/seed_demo.sql
-- (n = nombre de détections ; défaut 100000 ; ~5 détections par média)
-- Déterministe : setseed() fixe le générateur aléatoire.
-- =============================================================================
\if :{?n}
\else
  \set n 100000
\endif

SELECT setseed(0.42);

INSERT INTO model_version (version, architecture, params)
VALUES ('demo_v0', 'synthetic', '{"synthetic": true}')
ON CONFLICT (version) DO NOTHING;

INSERT INTO import_batch (source_name, statut) VALUES ('DEMO_SYNTHETIC', 'persiste');

-- médias synthétiques : un média pour 5 détections
INSERT INTO media (media_id, file_name, media_type, width, height, split, source_group)
OVERRIDING SYSTEM VALUE
SELECT 1000000 + g, 'demo/img_' || LPAD(g::text, 7, '0') || '.jpg', 'image', 1280, 960,
       (ARRAY['train', 'val', 'test'])[1 + (g % 3)], 'demo'
FROM generate_series(0, (:n / 5)) AS g
ON CONFLICT (media_id) DO NOTHING;

-- détections : événement = média, rang = numéro d'ordre dans le média
-- (random() est placé dans la liste du SELECT : évalué à CHAQUE ligne)
WITH params AS (
    SELECT (:n / 5 + 1) AS m,
           (SELECT model_version_id FROM model_version WHERE version = 'demo_v0') AS mv,
           (SELECT MAX(batch_id) FROM import_batch WHERE source_name = 'DEMO_SYNTHETIC') AS b
), gen AS (
    SELECT i, random() AS r, random() AS c FROM generate_series(0, :n - 1) AS i
)
INSERT INTO detection (event_id, rang, media_id, class_id, model_version_id, batch_id, confidence)
SELECT 'demo-' || (1000000 + (g.i % p.m)),
       (g.i / p.m + 1)::SMALLINT,
       1000000 + (g.i % p.m),
       CASE WHEN g.r < 0.60 THEN 0 WHEN g.r < 0.68 THEN 1 WHEN g.r < 0.85 THEN 2 WHEN g.r < 0.98 THEN 3 ELSE 4 END,
       p.mv, p.b,
       ROUND((0.05 + 0.94 * POWER(g.c, 0.6))::numeric, 4)
FROM gen g CROSS JOIN params p;

-- alertes : plastique avec confiance >= 0,80 ; statuts variés (50 % nouvelle, 30 % acquittée, 20 % faux positif)
INSERT INTO alert (detection_id, alert_type, statut)
SELECT d.detection_id, 'plastic_confidence',
       CASE WHEN random() < 0.5 THEN 'nouvelle' WHEN random() < 0.6 THEN 'acquittee' ELSE 'faux_positif' END
FROM detection d
JOIN model_version mv ON mv.model_version_id = d.model_version_id AND mv.version = 'demo_v0'
WHERE d.class_id = 0 AND d.confidence >= 0.80;

UPDATE detection d SET alert_sent = TRUE
WHERE EXISTS (SELECT 1 FROM alert a WHERE a.detection_id = d.detection_id);

UPDATE media m SET nb_detections = c.n
FROM (SELECT media_id, COUNT(*) AS n FROM detection WHERE media_id >= 1000000 GROUP BY media_id) c
WHERE c.media_id = m.media_id;

ANALYZE;
SELECT (SELECT COUNT(*) FROM detection) AS detections, (SELECT COUNT(*) FROM alert) AS alertes, (SELECT COUNT(*) FROM media) AS medias;
