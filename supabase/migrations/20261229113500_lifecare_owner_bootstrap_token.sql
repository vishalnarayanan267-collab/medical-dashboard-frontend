DO $lifecare_bootstrap$
DECLARE
  bootstrap_token text := encode(gen_random_bytes(48), 'hex');
BEGIN
  IF EXISTS (SELECT 1 FROM vault.secrets WHERE name='lifecare-owner-bootstrap-token') THEN
    RAISE EXCEPTION 'LifeCare owner bootstrap token already exists; refusing to overwrite it.';
  END IF;
  PERFORM vault.create_secret(
    bootstrap_token,
    'lifecare-owner-bootstrap-token',
    'Temporary one-time LifeCare first Owner setup code; remove from Vercel after successful bootstrap.'
  );
END
$lifecare_bootstrap$;