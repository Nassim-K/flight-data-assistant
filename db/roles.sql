-- Read-only role used by the application. Re-run after (re)creating tables.
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'flights_ro') THEN
        CREATE ROLE flights_ro LOGIN PASSWORD 'flights_ro';
    END IF;
END $$;

GRANT CONNECT ON DATABASE flights TO flights_ro;
GRANT USAGE ON SCHEMA public TO flights_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO flights_ro;
