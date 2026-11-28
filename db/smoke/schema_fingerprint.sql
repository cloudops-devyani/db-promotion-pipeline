-- Prints one line per column of the public schema, sorted. Used to detect manual changes (drift):
-- the output from a real environment is diffed against a database freshly built from the repo.
SELECT table_name || '.' || column_name || ' ' || data_type || ' nullable=' || is_nullable
       || ' default=' || coalesce(regexp_replace(column_default, 'nextval\(.*\)', 'nextval'), 'none')
FROM information_schema.columns
WHERE table_schema = 'public' AND table_name <> 'flyway_schema_history'
UNION ALL
SELECT 'index ' || indexname FROM pg_indexes
WHERE schemaname = 'public'
UNION ALL
SELECT 'constraint ' || conrelid::regclass || ' ' || contype || ' ' || regexp_replace(pg_get_constraintdef(oid), '\s+', ' ', 'g')
FROM pg_constraint
WHERE connamespace = 'public'::regnamespace
ORDER BY 1;
