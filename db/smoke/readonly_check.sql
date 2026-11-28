-- Read-only post-deploy check. Safe to run against production: it writes nothing.
\set ON_ERROR_STOP on

DO $$
DECLARE
    failed INTEGER;
BEGIN
    SELECT count(*) INTO failed FROM flyway_schema_history WHERE success = false;
    IF failed > 0 THEN
        RAISE EXCEPTION 'FAIL: % migration(s) recorded as failed in flyway_schema_history', failed;
    END IF;

    IF to_regclass('public.customers') IS NULL OR to_regclass('public.orders') IS NULL THEN
        RAISE EXCEPTION 'FAIL: expected core tables are missing';
    END IF;
END $$;

SELECT 'OK - schema version ' || max(version::int) || ', ' || count(*) || ' migrations applied' AS result
FROM flyway_schema_history
WHERE success = true AND version IS NOT NULL;
