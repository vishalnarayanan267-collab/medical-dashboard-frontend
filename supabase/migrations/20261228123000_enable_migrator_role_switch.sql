-- The Supabase bootstrap administrator may temporarily SET ROLE to the migration owner.
-- The application runtime role is not granted membership in the migration role.
GRANT lifecare_migrator TO postgres WITH SET TRUE;
