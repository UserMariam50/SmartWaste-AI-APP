-- Supprime les données synthétiques créées par seed_demo.sql (et seulement celles-ci).
-- psql -d smartwaste -f database/postgresql/cleanup_demo.sql
BEGIN;
DELETE FROM alert WHERE detection_id IN (
    SELECT d.detection_id FROM detection d JOIN model_version mv USING (model_version_id) WHERE mv.version = 'demo_v0');
DELETE FROM detection WHERE model_version_id IN (SELECT model_version_id FROM model_version WHERE version = 'demo_v0');
DELETE FROM media WHERE media_id >= 1000000 AND source_group = 'demo';
DELETE FROM import_batch WHERE source_name = 'DEMO_SYNTHETIC';
DELETE FROM model_version WHERE version = 'demo_v0';
COMMIT;
ANALYZE;
