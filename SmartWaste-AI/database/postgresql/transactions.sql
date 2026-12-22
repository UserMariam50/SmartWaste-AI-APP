-- =============================================================================
-- SmartWaste AI - Transaction « enregistrer les détections d'un média » (tâche M11, exigence SQL-04)
--
-- Une SEULE transaction fait :
--   1. insertion des détections (idempotente grâce à UNIQUE (event_id, rang) + ON CONFLICT)
--   2. création des alertes (plastique >= seuil ; alerte « quantité » optionnelle)
--   3. mise à jour du compteur media.nb_detections (RECOMPTÉ, jamais incrémenté :
--      rejouer le même événement ne fausse donc pas le compteur)
--
-- Une fonction PL/pgSQL s'exécute dans la transaction de l'appelant : si une instruction
-- échoue (confiance > 1, classe inconnue, média inexistant...), TOUT est annulé et la
-- base reste inchangée (test T03).
--
-- Appel (SQL) :
--   SELECT * FROM register_media_detections(
--       12, 1, 5, 'evt-12-0',
--       '[{"class":"plastic","confidence":0.93},{"class":"metal","confidence":0.55}]'::jsonb);
--
-- Appel (Python, requête paramétrée) : voir database/postgresql/db.py -> register_detections()
-- =============================================================================

CREATE OR REPLACE FUNCTION register_media_detections(
    p_media_id           INTEGER,
    p_model_version_id   INTEGER,
    p_batch_id           BIGINT,
    p_event_id           TEXT,
    p_detections         JSONB,                    -- [{"class": "plastic", "confidence": 0.93, "rank": 1}, ...]
    p_frame_index        INTEGER DEFAULT 0,
    p_alert_threshold    NUMERIC DEFAULT 0.80,     -- seuil plastique (cahier des charges §11.2)
    p_quantity_threshold INTEGER DEFAULT NULL      -- alerte « quantité » si nb détections > seuil (NULL = désactivée)
)
RETURNS TABLE (out_detections INTEGER, out_alerts INTEGER)
LANGUAGE plpgsql
AS $$
DECLARE
    v_found   INTEGER;
BEGIN
    IF p_detections IS NULL OR jsonb_typeof(p_detections) <> 'array' THEN
        RAISE EXCEPTION 'p_detections doit être un tableau JSON' USING ERRCODE = '22023';
    END IF;

    -- 1. détections (LEFT JOIN : une classe inconnue donne class_id NULL -> erreur NOT NULL,
    --    au lieu d'être ignorée silencieusement)
    INSERT INTO detection (event_id, rang, media_id, class_id, model_version_id, batch_id, frame_index, confidence)
    SELECT p_event_id,
           COALESCE((d.elem ->> 'rank')::SMALLINT, d.ord::SMALLINT),
           p_media_id,
           wc.class_id,
           p_model_version_id,
           p_batch_id,
           p_frame_index,
           (d.elem ->> 'confidence')::NUMERIC
    FROM jsonb_array_elements(p_detections) WITH ORDINALITY AS d (elem, ord)
    LEFT JOIN waste_class wc ON wc.label = d.elem ->> 'class'
    ON CONFLICT (event_id, rang) DO NOTHING;

    -- 2a. alertes « plastique avec confiance >= seuil »
    INSERT INTO alert (detection_id, alert_type)
    SELECT d.detection_id, 'plastic_confidence'
    FROM detection d
    JOIN waste_class wc ON wc.class_id = d.class_id
    WHERE d.event_id = p_event_id
      AND wc.label = 'plastic'
      AND d.confidence >= p_alert_threshold
    ON CONFLICT (detection_id, alert_type) DO NOTHING;

    -- 2b. alerte « quantité » (rattachée à la détection de rang 1)
    IF p_quantity_threshold IS NOT NULL THEN
        INSERT INTO alert (detection_id, alert_type)
        SELECT d.detection_id, 'quantity'
        FROM detection d
        WHERE d.event_id = p_event_id
          AND d.rang = (SELECT MIN(rang) FROM detection WHERE event_id = p_event_id)
          AND (SELECT COUNT(*) FROM detection WHERE event_id = p_event_id) > p_quantity_threshold
        ON CONFLICT (detection_id, alert_type) DO NOTHING;
    END IF;

    UPDATE detection d
       SET alert_sent = TRUE
     WHERE d.event_id = p_event_id
       AND EXISTS (SELECT 1 FROM alert a WHERE a.detection_id = d.detection_id);

    -- 3. compteur du média : recomptage (idempotent)
    UPDATE media m
       SET nb_detections = (SELECT COUNT(*) FROM detection x WHERE x.media_id = m.media_id)
     WHERE m.media_id = p_media_id;
    GET DIAGNOSTICS v_found = ROW_COUNT;
    IF v_found = 0 THEN
        RAISE EXCEPTION 'media_id % inexistant', p_media_id USING ERRCODE = '23503';
    END IF;

    RETURN QUERY
    SELECT (SELECT COUNT(*)::INTEGER FROM detection WHERE event_id = p_event_id),
           (SELECT COUNT(*)::INTEGER FROM alert a JOIN detection d ON d.detection_id = a.detection_id
             WHERE d.event_id = p_event_id);
END;
$$;

COMMENT ON FUNCTION register_media_detections IS
    'Enregistre détections + alertes + compteur du média en une transaction ; idempotent par (event_id, rang).';
