-- =============================================================================
-- Comptes à droits limités (cahier des charges §7.4 « compte applicatif aux droits limités »)
-- Exécuter en superutilisateur, UNE fois, avec le mot de passe passé en variable psql
-- (jamais écrit dans le dépôt) :
--
--   psql -d smartwaste -v app_password='un_mot_de_passe_long' -v ro_password='autre_mot_de_passe' \
--        -f database/postgresql/roles.sql
--
--  smartwaste_app : lit/écrit les données métier ; ne peut ni créer/supprimer de tables, ni
--                   supprimer des détections, ni toucher aux référentiels de classes.
--  smartwaste_ro  : lecture seule (tableau de bord, analyses).
-- =============================================================================
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'smartwaste_app') THEN
        CREATE ROLE smartwaste_app LOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'smartwaste_ro') THEN
        CREATE ROLE smartwaste_ro LOGIN;
    END IF;
END $$;

ALTER ROLE smartwaste_app PASSWORD :'app_password';
ALTER ROLE smartwaste_ro  PASSWORD :'ro_password';

REVOKE ALL ON ALL TABLES IN SCHEMA public FROM smartwaste_app, smartwaste_ro;
GRANT USAGE ON SCHEMA public TO smartwaste_app, smartwaste_ro;

-- lecture seule
GRANT SELECT ON ALL TABLES IN SCHEMA public TO smartwaste_ro;

-- application : lecture partout ; écriture limitée aux tables métier (pas de DELETE, pas de DDL)
GRANT SELECT ON ALL TABLES IN SCHEMA public TO smartwaste_app;
GRANT INSERT, UPDATE ON media, import_batch, detection, alert, eval_result, model_version TO smartwaste_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO smartwaste_app;
GRANT EXECUTE ON FUNCTION register_media_detections(INTEGER, INTEGER, BIGINT, TEXT, JSONB, INTEGER, NUMERIC, INTEGER)
      TO smartwaste_app;
