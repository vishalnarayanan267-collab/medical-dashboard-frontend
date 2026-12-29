-- Create a unique JWT signing key for the staging API in Supabase Vault.
DO $lifecare_jwt$
DECLARE
  jwt_secret text := encode(gen_random_bytes(48), 'hex');
BEGIN
  IF EXISTS (SELECT 1 FROM vault.secrets WHERE name='lifecare-jwt-signing-secret') THEN
    RAISE EXCEPTION 'LifeCare JWT secret already exists; refusing to overwrite it.';
  END IF;
  PERFORM vault.create_secret(jwt_secret, 'lifecare-jwt-signing-secret', 'LifeCare staging API JWT signing secret');
END
$lifecare_jwt$;