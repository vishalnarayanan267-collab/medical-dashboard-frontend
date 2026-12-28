-- Scope company row policies to the backend runtime role explicitly.
-- Keep Alembic history policy limited to the separate migration role.
SET ROLE lifecare_migrator;
ALTER POLICY tenant_company_scope ON "staff_profiles" TO lifecare_app;
ALTER POLICY tenant_company_scope ON "customers" TO lifecare_app;
ALTER POLICY tenant_company_scope ON "financial_years" TO lifecare_app;
ALTER POLICY tenant_company_scope ON "imports" TO lifecare_app;
ALTER POLICY tenant_company_scope ON "audit_events" TO lifecare_app;
ALTER POLICY tenant_company_scope ON "tasks" TO lifecare_app;
ALTER POLICY tenant_company_scope ON "reminder_drafts" TO lifecare_app;
ALTER POLICY tenant_company_scope ON "expenses" TO lifecare_app;
ALTER POLICY tenant_company_scope ON "reporting_facts" TO lifecare_app;
ALTER POLICY tenant_import_rows_scope ON "import_rows" TO lifecare_app;
UPDATE alembic_version
SET version_num = '0012_scope_tenant_policies'
WHERE version_num = '0011_foreign_key_indexes';
RESET ROLE;
