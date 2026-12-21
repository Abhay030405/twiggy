-- Create separate migration and runtime logins. Run once as the administrator:
--   psql -v ON_ERROR_STOP=1 -v migrator_password=... -v runtime_password=... -f roles.sql
-- The migrator owns the schema. The runtime role can read and write rows, never DDL.
CREATE ROLE twiggy_migrator LOGIN NOCREATEDB NOCREATEROLE PASSWORD :'migrator_password';
CREATE ROLE twiggy_runtime LOGIN NOCREATEDB NOCREATEROLE PASSWORD :'runtime_password';

SELECT format('REVOKE ALL ON DATABASE %I FROM PUBLIC', current_database()) \gexec
SELECT format(
    'GRANT CONNECT ON DATABASE %I TO twiggy_migrator, twiggy_runtime', current_database()
) \gexec

REVOKE ALL ON SCHEMA public FROM PUBLIC;
ALTER SCHEMA public OWNER TO twiggy_migrator;
GRANT USAGE ON SCHEMA public TO twiggy_runtime;

ALTER DEFAULT PRIVILEGES FOR ROLE twiggy_migrator IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO twiggy_runtime;
ALTER DEFAULT PRIVILEGES FOR ROLE twiggy_migrator IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO twiggy_runtime;
