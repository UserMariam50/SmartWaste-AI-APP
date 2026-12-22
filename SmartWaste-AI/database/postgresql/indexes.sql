-- =============================================================================
-- SmartWaste AI - Index PostgreSQL (tâche M11)
-- Exécution : psql -d smartwaste -f database/postgresql/indexes.sql   (relançable)
--
-- Les clés primaires et contraintes UNIQUE créent déjà leurs propres index
-- (dont uq_detection_event_rang sur (event_id, rang) et media.file_name).
-- On ajoute ci-dessous les index utiles aux jointures et filtres du catalogue Q1-Q8.
--
-- Mesures avant/après : voir database/postgresql/benchmark.py et
-- docs/database/index_benchmark.md (EXPLAIN ANALYZE ; un index peut ne PAS être
-- utilisé sur une petite table : le planificateur préfère alors un balayage séquentiel).
-- =============================================================================

-- Exigés par le cahier des charges (§7.4)
CREATE INDEX IF NOT EXISTS idx_detection_media_id ON detection (media_id);      -- Q3, Q6, historique d'un média
CREATE INDEX IF NOT EXISTS idx_alert_statut       ON alert (statut);            -- Q4 (alertes non acquittées), Q8

-- Compléments pour les jointures / agrégations
CREATE INDEX IF NOT EXISTS idx_detection_batch_id ON detection (batch_id);      -- Q1
CREATE INDEX IF NOT EXISTS idx_detection_class_model ON detection (class_id, model_version_id);  -- Q2, Q7
CREATE INDEX IF NOT EXISTS idx_alert_detection_id ON alert (detection_id);      -- jointure alert -> detection (Q1, Q4, Q8)
CREATE INDEX IF NOT EXISTS idx_media_split        ON media (split);             -- extraction du jeu d'évaluation

-- Mettre à jour les statistiques du planificateur après un gros chargement
ANALYZE;
