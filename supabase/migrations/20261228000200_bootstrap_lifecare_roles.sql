-- Bootstrap the LifeCare migration and runtime roles on the existing Supabase project.
-- Passwords and the customer AES-256 key are generated inside PostgreSQL and placed in Vault.

DO $lifecare$
DECLARE
  migrator_password text := encode(gen_random_bytes(32), 'hex');
  app_password text := encode(gen_random_bytes(32), 'hex');
  phone_keyring text := jsonb_build_object('v1', encode(gen_random_bytes(32), 'base64'))::text;
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname IN ('lifecare_migrator', 'lifecare_app')) THEN
    RAISE EXCEPTION 'LifeCare database roles already exist; refusing to rotate or overwrite credentials.';
  END IF;
  IF EXISTS (SELECT 1 FROM vault.secrets WHERE name IN (
    'lifecare-migrator-db-password',
    'lifecare-app-db-password',
    'lifecare-customer-phone-keyring'
  )) THEN
    RAISE EXCEPTION 'LifeCare Vault secrets already exist; refusing to overwrite them.';
  END IF;

  EXECUTE format(
    'CREATE ROLE lifecare_migrator WITH LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS',
    migrator_password
  );
  EXECUTE format(
    'CREATE ROLE lifecare_app WITH LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS',
    app_password
  );

  PERFORM vault.create_secret(migrator_password, 'lifecare-migrator-db-password', 'LifeCare Alembic migration role password');
  PERFORM vault.create_secret(app_password, 'lifecare-app-db-password', 'LifeCare API runtime role password');
  PERFORM vault.create_secret(phone_keyring, 'lifecare-customer-phone-keyring', 'Versioned AES-256-GCM customer phone keyring; initial active version v1');
END
$lifecare$;

GRANT CONNECT ON DATABASE postgres TO lifecare_migrator, lifecare_app;

-- The application schema is private to the backend roles. The Supabase Data API roles
-- receive no table or sequence privileges on LifeCare's application tables.
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC, anon, authenticated, service_role;

GRANT USAGE, CREATE ON SCHEMA public TO lifecare_migrator;
GRANT USAGE ON SCHEMA public TO lifecare_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO lifecare_app;
GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO lifecare_app;

ALTER DEFAULT PRIVILEGES FOR ROLE lifecare_migrator IN SCHEMA public
  REVOKE ALL ON TABLES FROM PUBLIC, anon, authenticated, service_role;
ALTER DEFAULT PRIVILEGES FOR ROLE lifecare_migrator IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO lifecare_app;
ALTER DEFAULT PRIVILEGES FOR ROLE lifecare_migrator IN SCHEMA public
  REVOKE ALL ON SEQUENCES FROM PUBLIC, anon, authenticated, service_role;
ALTER DEFAULT PRIVILEGES FOR ROLE lifecare_migrator IN SCHEMA public
  GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO lifecare_app;
ALTER DEFAULT PRIVILEGES FOR ROLE lifecare_migrator
  REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE lifecare_migrator IN SCHEMA public
  REVOKE EXECUTE ON FUNCTIONS FROM anon, authenticated, service_role;
