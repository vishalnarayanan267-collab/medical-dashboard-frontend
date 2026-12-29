-- Supabase project baseline hardening.
-- Preserve the DDL event trigger that turns on RLS for public tables while
-- removing its unnecessary SECURITY DEFINER execution context and API access.

ALTER FUNCTION public.rls_auto_enable() SECURITY INVOKER;

REVOKE ALL PRIVILEGES ON FUNCTION public.rls_auto_enable() FROM PUBLIC;
REVOKE ALL PRIVILEGES ON FUNCTION public.rls_auto_enable() FROM anon;
REVOKE ALL PRIVILEGES ON FUNCTION public.rls_auto_enable() FROM authenticated;
REVOKE ALL PRIVILEGES ON FUNCTION public.rls_auto_enable() FROM service_role;
