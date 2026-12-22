-- =============================================================================
-- Jeu de données minimal ET à résultats connus (pour tests T02/T03 et pour documenter Q1-Q8).
-- Chaque résultat attendu du catalogue est calculable à la main sur ces lignes
-- (voir docs/database/queries_catalog.md). À ne PAS mélanger avec les vraies données.
-- Prérequis : schema.sql + transactions.sql.   psql -d <base_de_test> -f fixture_small.sql
-- =============================================================================

INSERT INTO model_version (model_version_id, version, architecture, params) OVERRIDING SYSTEM VALUE VALUES
    (1, 'v_nano',  'yolo11n', '{"epochs": 100, "augmentation": false}'),
    (2, 'v_small', 'yolo11s', '{"epochs": 100, "augmentation": true}');

INSERT INTO import_batch (batch_id, source_name, statut, n_received, n_validated, n_persisted) OVERRIDING SYSTEM VALUE VALUES
    (1, 'lot-A', 'persiste', 2, 2, 2),
    (2, 'lot-B', 'persiste', 3, 3, 3),
    (3, 'lot-C', 'recu',     0, 0, 0);

INSERT INTO media (media_id, file_name, media_type, width, height, split, source_group) OVERRIDING SYSTEM VALUE VALUES
    (1, 'batch_1/a.jpg', 'image', 640, 480, 'test',  'batch_1'),
    (2, 'batch_1/b.jpg', 'image', 640, 480, 'test',  'batch_1'),
    (3, 'batch_2/c.jpg', 'image', 640, 480, 'val',   'batch_2'),
    (4, 'batch_2/d.jpg', 'image', 640, 480, 'val',   'batch_2'),
    (5, 'batch_2/e.jpg', 'image', 640, 480, 'train', 'batch_2'),
    (6, 'batch_3/f.jpg', 'image', 640, 480, 'train', 'batch_3');   -- aucune détection

-- Les compteurs media.nb_detections et les alertes sont créés par la fonction transactionnelle
-- (donc la fixture teste aussi register_media_detections).
SELECT register_media_detections(1, 1, 1, 'evt-1',
    '[{"class":"plastic","confidence":0.95},{"class":"plastic","confidence":0.85},{"class":"metal","confidence":0.60}]'::jsonb);
SELECT register_media_detections(2, 1, 1, 'evt-2',
    '[{"class":"plastic","confidence":0.40},{"class":"paper","confidence":0.70}]'::jsonb);
SELECT register_media_detections(3, 2, 2, 'evt-3',
    '[{"class":"plastic","confidence":0.92},{"class":"glass","confidence":0.88},{"class":"plastic","confidence":0.81},{"class":"other","confidence":0.30}]'::jsonb);
SELECT register_media_detections(4, 2, 2, 'evt-4',
    '[{"class":"metal","confidence":0.99}]'::jsonb);
SELECT register_media_detections(5, 1, 2, 'evt-5',
    '[{"class":"plastic","confidence":0.55}]'::jsonb);

-- Retours de l'opérateur sur 2 des 4 alertes (les 2 autres restent « nouvelle »)
UPDATE alert SET statut = 'acquittee',    reviewed_at = now()
 WHERE detection_id = (SELECT detection_id FROM detection WHERE event_id = 'evt-1' AND rang = 1);
UPDATE alert SET statut = 'faux_positif', reviewed_at = now()
 WHERE detection_id = (SELECT detection_id FROM detection WHERE event_id = 'evt-1' AND rang = 2);

-- Les identifiants ont été fournis explicitement : recaler les séquences
SELECT setval(pg_get_serial_sequence('media', 'media_id'),                   (SELECT MAX(media_id) FROM media));
SELECT setval(pg_get_serial_sequence('model_version', 'model_version_id'),   (SELECT MAX(model_version_id) FROM model_version));
SELECT setval(pg_get_serial_sequence('import_batch', 'batch_id'),            (SELECT MAX(batch_id) FROM import_batch));
