-- Remove blanket default DML grants from the LifeCare runtime role.
-- Alembic/system tables must not be mutable by the API. Explicit grants are
-- maintained by migration 0009 and any future application-table migration.
GRANT lifecare_migrator TO postgres;
SET ROLE lifecare_migrator;
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM lifecare_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM lifecare_app;
RESET ROLE;
REVOKE lifecare_migrator FROM postgres;