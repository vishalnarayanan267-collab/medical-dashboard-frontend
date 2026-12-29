SET ROLE lifecare_migrator;
-- Running upgrade 0009_lifecare_app_grants -> 0010_supabase_rls_runtime

ALTER TABLE "companies" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "users" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "memberships" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "user_sessions" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "auth_rate_limits" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "alembic_version" ENABLE ROW LEVEL SECURITY;

CREATE POLICY lifecare_backend_access ON "companies"
            FOR ALL TO lifecare_app
            USING (current_user = 'lifecare_app')
            WITH CHECK (current_user = 'lifecare_app');

CREATE POLICY lifecare_backend_access ON "users"
            FOR ALL TO lifecare_app
            USING (current_user = 'lifecare_app')
            WITH CHECK (current_user = 'lifecare_app');

CREATE POLICY lifecare_backend_access ON "memberships"
            FOR ALL TO lifecare_app
            USING (current_user = 'lifecare_app')
            WITH CHECK (current_user = 'lifecare_app');

CREATE POLICY lifecare_backend_access ON "user_sessions"
            FOR ALL TO lifecare_app
            USING (current_user = 'lifecare_app')
            WITH CHECK (current_user = 'lifecare_app');

CREATE POLICY lifecare_backend_access ON "auth_rate_limits"
            FOR ALL TO lifecare_app
            USING (current_user = 'lifecare_app')
            WITH CHECK (current_user = 'lifecare_app');

CREATE POLICY lifecare_migrator_metadata ON "alembic_version"
        FOR ALL TO lifecare_migrator
        USING (current_user = 'lifecare_migrator')
        WITH CHECK (current_user = 'lifecare_migrator');

ALTER POLICY tenant_company_scope ON "staff_profiles"
            USING (company_id = NULLIF((SELECT current_setting('app.current_company_id', true)), '')::uuid)
            WITH CHECK (company_id = NULLIF((SELECT current_setting('app.current_company_id', true)), '')::uuid);

ALTER POLICY tenant_company_scope ON "customers"
            USING (company_id = NULLIF((SELECT current_setting('app.current_company_id', true)), '')::uuid)
            WITH CHECK (company_id = NULLIF((SELECT current_setting('app.current_company_id', true)), '')::uuid);

ALTER POLICY tenant_company_scope ON "financial_years"
            USING (company_id = NULLIF((SELECT current_setting('app.current_company_id', true)), '')::uuid)
            WITH CHECK (company_id = NULLIF((SELECT current_setting('app.current_company_id', true)), '')::uuid);

ALTER POLICY tenant_company_scope ON "imports"
            USING (company_id = NULLIF((SELECT current_setting('app.current_company_id', true)), '')::uuid)
            WITH CHECK (company_id = NULLIF((SELECT current_setting('app.current_company_id', true)), '')::uuid);

ALTER POLICY tenant_company_scope ON "audit_events"
            USING (company_id = NULLIF((SELECT current_setting('app.current_company_id', true)), '')::uuid)
            WITH CHECK (company_id = NULLIF((SELECT current_setting('app.current_company_id', true)), '')::uuid);

ALTER POLICY tenant_company_scope ON "tasks"
            USING (company_id = NULLIF((SELECT current_setting('app.current_company_id', true)), '')::uuid)
            WITH CHECK (company_id = NULLIF((SELECT current_setting('app.current_company_id', true)), '')::uuid);

ALTER POLICY tenant_company_scope ON "reminder_drafts"
            USING (company_id = NULLIF((SELECT current_setting('app.current_company_id', true)), '')::uuid)
            WITH CHECK (company_id = NULLIF((SELECT current_setting('app.current_company_id', true)), '')::uuid);

ALTER POLICY tenant_company_scope ON "expenses"
            USING (company_id = NULLIF((SELECT current_setting('app.current_company_id', true)), '')::uuid)
            WITH CHECK (company_id = NULLIF((SELECT current_setting('app.current_company_id', true)), '')::uuid);

ALTER POLICY tenant_company_scope ON "reporting_facts"
            USING (company_id = NULLIF((SELECT current_setting('app.current_company_id', true)), '')::uuid)
            WITH CHECK (company_id = NULLIF((SELECT current_setting('app.current_company_id', true)), '')::uuid);

ALTER POLICY tenant_import_rows_scope ON "import_rows"
        USING (
        EXISTS (
            SELECT 1 FROM "imports"
            WHERE "imports"."id" = "import_rows"."import_id"
              AND "imports"."company_id" =
                  NULLIF((SELECT current_setting('app.current_company_id', true)), '')::uuid
        )
    )
        WITH CHECK (
        EXISTS (
            SELECT 1 FROM "imports"
            WHERE "imports"."id" = "import_rows"."import_id"
              AND "imports"."company_id" =
                  NULLIF((SELECT current_setting('app.current_company_id', true)), '')::uuid
        )
    );

UPDATE alembic_version SET version_num='0010_supabase_rls_runtime' WHERE alembic_version.version_num = '0009_lifecare_app_grants';
RESET ROLE;
