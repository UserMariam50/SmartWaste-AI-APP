-- =============================================================================
-- Démonstration du test T03 : « une erreur en cours d'opération laisse la base inchangée »
-- Prérequis : schema.sql, transactions.sql et un jeu minimal (fixture_small.sql).
-- Exécution : psql -d smartwaste -f database/postgresql/transaction_demo.sql
-- (pas de ON_ERROR_STOP : l'erreur est VOLONTAIRE)
-- =============================================================================
\echo '--- État avant ---'
SELECT (SELECT COUNT(*) FROM detection) AS detections,
       (SELECT COUNT(*) FROM alert)     AS alertes,
       (SELECT nb_detections FROM media WHERE media_id = 6) AS compteur_media_6;

BEGIN;
-- 1er élément valide, 2e élément invalide (confiance 1.5 > 1) : l'appel entier échoue.
SELECT * FROM register_media_detections(
    6, 1, 1, 'evt-demo-T03',
    '[{"class":"plastic","confidence":0.95},{"class":"metal","confidence":1.5}]'::jsonb);
ROLLBACK;   -- la transaction est déjà en état « abandonné » ; ROLLBACK la termine proprement

\echo '--- État après (doit être IDENTIQUE à l''état avant) ---'
SELECT (SELECT COUNT(*) FROM detection) AS detections,
       (SELECT COUNT(*) FROM alert)     AS alertes,
       (SELECT nb_detections FROM media WHERE media_id = 6) AS compteur_media_6;

\echo '--- Cas nominal : tout est enregistré puis validé ---'
BEGIN;
SELECT * FROM register_media_detections(
    6, 1, 1, 'evt-demo-ok',
    '[{"class":"plastic","confidence":0.95},{"class":"metal","confidence":0.60}]'::jsonb);
COMMIT;
SELECT media_id, nb_detections FROM media WHERE media_id = 6;
