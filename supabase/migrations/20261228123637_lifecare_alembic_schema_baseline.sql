SET ROLE lifecare_migrator;
CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL, 
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- Running upgrade  -> 0001_lifecare_core

CREATE TABLE companies (
    id UUID NOT NULL, 
    name VARCHAR(160) NOT NULL, 
    slug VARCHAR(80) NOT NULL, 
    is_active BOOLEAN DEFAULT true NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_companies PRIMARY KEY (id), 
    CONSTRAINT uq_companies_slug UNIQUE (slug)
);

CREATE TABLE users (
    id UUID NOT NULL, 
    email_normalized VARCHAR(254) NOT NULL, 
    password_hash VARCHAR(255) NOT NULL, 
    display_name VARCHAR(160) NOT NULL, 
    is_active BOOLEAN DEFAULT true NOT NULL, 
    is_owner BOOLEAN DEFAULT false NOT NULL, 
    password_changed_at TIMESTAMP WITH TIME ZONE, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_users PRIMARY KEY (id), 
    CONSTRAINT uq_users_email_normalized UNIQUE (email_normalized), 
    CONSTRAINT ck_users_ck_users_email_not_empty CHECK (length(email_normalized) > 3)
);

CREATE TABLE memberships (
    id UUID NOT NULL, 
    user_id UUID NOT NULL, 
    company_id UUID NOT NULL, 
    role VARCHAR(20) NOT NULL, 
    is_active BOOLEAN DEFAULT true NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_memberships PRIMARY KEY (id), 
    CONSTRAINT uq_memberships_user_id_company_id UNIQUE (user_id, company_id), 
    CONSTRAINT ck_memberships_ck_memberships_valid_role CHECK (role in ('owner', 'admin', 'reviewer', 'staff')), 
    CONSTRAINT fk_memberships_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_memberships_company_id_companies FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE RESTRICT
);

CREATE TABLE staff_profiles (
    id UUID NOT NULL, 
    company_id UUID NOT NULL, 
    user_id UUID, 
    employee_code VARCHAR(40) NOT NULL, 
    full_name VARCHAR(160) NOT NULL, 
    designation VARCHAR(120) NOT NULL, 
    responsibilities TEXT, 
    is_active BOOLEAN DEFAULT true NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_staff_profiles PRIMARY KEY (id), 
    CONSTRAINT uq_staff_profiles_user_id UNIQUE (user_id), 
    CONSTRAINT uq_staff_profiles_company_id_employee_code UNIQUE (company_id, employee_code), 
    CONSTRAINT uq_staff_profiles_company_id_id UNIQUE (company_id, id), 
    CONSTRAINT fk_staff_profiles_company_id_companies FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_staff_profiles_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE RESTRICT
);

CREATE TABLE financial_years (
    id UUID NOT NULL, 
    company_id UUID NOT NULL, 
    label VARCHAR(9) NOT NULL, 
    start_date DATE NOT NULL, 
    end_date DATE NOT NULL, 
    is_closed BOOLEAN DEFAULT false NOT NULL, 
    CONSTRAINT pk_financial_years PRIMARY KEY (id), 
    CONSTRAINT uq_financial_years_company_id_label UNIQUE (company_id, label), 
    CONSTRAINT uq_financial_years_company_id_id UNIQUE (company_id, id), 
    CONSTRAINT ck_financial_years_ck_financial_years_valid_date_range CHECK (end_date > start_date), 
    CONSTRAINT ck_financial_years_ck_financial_years_fy_starts_april_first CHECK (extract(month from start_date) = 4 and extract(day from start_date) = 1), 
    CONSTRAINT ck_financial_years_ck_financial_years_fy_ends_march_31 CHECK (extract(month from end_date) = 3 and extract(day from end_date) = 31), 
    CONSTRAINT fk_financial_years_company_id_companies FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE RESTRICT
);

CREATE TABLE customers (
    id UUID NOT NULL, 
    company_id UUID NOT NULL, 
    customer_code VARCHAR(80) NOT NULL, 
    name VARCHAR(200) NOT NULL, 
    phone_ciphertext BYTEA, 
    phone_key_version VARCHAR(40), 
    is_active BOOLEAN DEFAULT true NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_customers PRIMARY KEY (id), 
    CONSTRAINT uq_customers_company_id_customer_code UNIQUE (company_id, customer_code), 
    CONSTRAINT uq_customers_company_id_id UNIQUE (company_id, id), 
    CONSTRAINT fk_customers_company_id_companies FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE RESTRICT
);

CREATE INDEX ix_customers_company_name ON customers (company_id, name);

CREATE TABLE imports (
    id UUID NOT NULL, 
    company_id UUID NOT NULL, 
    financial_year_id UUID NOT NULL, 
    report_type VARCHAR(50) NOT NULL, 
    file_sha256 VARCHAR(64) NOT NULL, 
    source_filename VARCHAR(255) NOT NULL, 
    uploaded_by_user_id UUID NOT NULL, 
    status VARCHAR(20) DEFAULT 'uploaded' NOT NULL, 
    row_count INTEGER DEFAULT '0' NOT NULL, 
    validation_summary JSONB DEFAULT '{}'::jsonb NOT NULL, 
    accepted_by_user_id UUID, 
    accepted_at TIMESTAMP WITH TIME ZONE, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_imports PRIMARY KEY (id), 
    CONSTRAINT fk_imports_company_id_companies FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_imports_company_id_financial_years FOREIGN KEY(company_id, financial_year_id) REFERENCES financial_years (company_id, id) ON DELETE RESTRICT, 
    CONSTRAINT uq_imports_company_id_report_type_financial_year_id_file_sha256 UNIQUE (company_id, report_type, financial_year_id, file_sha256), 
    CONSTRAINT ck_imports_ck_imports_valid_status CHECK (status in ('uploaded', 'validated', 'accepted', 'rejected', 'failed')), 
    CONSTRAINT ck_imports_ck_imports_sha256_length CHECK (length(file_sha256) = 64), 
    CONSTRAINT fk_imports_uploaded_by_user_id_users FOREIGN KEY(uploaded_by_user_id) REFERENCES users (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_imports_accepted_by_user_id_users FOREIGN KEY(accepted_by_user_id) REFERENCES users (id) ON DELETE RESTRICT
);

CREATE INDEX ix_imports_company_status ON imports (company_id, status);

CREATE TABLE import_rows (
    id UUID NOT NULL, 
    import_id UUID NOT NULL, 
    source_row_number INTEGER NOT NULL, 
    normalized_data JSONB NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_import_rows PRIMARY KEY (id), 
    CONSTRAINT uq_import_rows_import_id_source_row_number UNIQUE (import_id, source_row_number), 
    CONSTRAINT ck_import_rows_ck_import_rows_positive_source_row CHECK (source_row_number > 0), 
    CONSTRAINT fk_import_rows_import_id_imports FOREIGN KEY(import_id) REFERENCES imports (id) ON DELETE RESTRICT
);

CREATE INDEX ix_import_rows_import ON import_rows (import_id);

CREATE TABLE audit_events (
    id UUID NOT NULL, 
    company_id UUID, 
    actor_user_id UUID, 
    action VARCHAR(100) NOT NULL, 
    resource_type VARCHAR(80) NOT NULL, 
    resource_id VARCHAR(80), 
    outcome VARCHAR(20) NOT NULL, 
    request_id VARCHAR(36) NOT NULL, 
    metadata_json JSONB DEFAULT '{}'::jsonb NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_audit_events PRIMARY KEY (id), 
    CONSTRAINT fk_audit_events_company_id_companies FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_audit_events_actor_user_id_users FOREIGN KEY(actor_user_id) REFERENCES users (id) ON DELETE RESTRICT
);

CREATE INDEX ix_audit_company_time ON audit_events (company_id, created_at);

CREATE INDEX ix_audit_actor_time ON audit_events (actor_user_id, created_at);

CREATE TABLE tasks (
    id UUID NOT NULL, 
    company_id UUID NOT NULL, 
    title VARCHAR(200) NOT NULL, 
    description TEXT, 
    assigned_staff_profile_id UUID, 
    created_by_user_id UUID NOT NULL, 
    due_date DATE, 
    status VARCHAR(20) DEFAULT 'open' NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_tasks PRIMARY KEY (id), 
    CONSTRAINT fk_tasks_company_id_staff_profiles FOREIGN KEY(company_id, assigned_staff_profile_id) REFERENCES staff_profiles (company_id, id) ON DELETE RESTRICT, 
    CONSTRAINT ck_tasks_ck_tasks_valid_status CHECK (status in ('open', 'in_progress', 'done', 'cancelled')), 
    CONSTRAINT fk_tasks_company_id_companies FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_tasks_created_by_user_id_users FOREIGN KEY(created_by_user_id) REFERENCES users (id) ON DELETE RESTRICT
);

CREATE INDEX ix_tasks_company_due ON tasks (company_id, due_date);

CREATE TABLE reminder_drafts (
    id UUID NOT NULL, 
    company_id UUID NOT NULL, 
    customer_id UUID NOT NULL, 
    created_by_user_id UUID NOT NULL, 
    approved_by_user_id UUID, 
    message_template_key VARCHAR(80) NOT NULL, 
    status VARCHAR(20) DEFAULT 'draft' NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    approved_at TIMESTAMP WITH TIME ZONE, 
    CONSTRAINT pk_reminder_drafts PRIMARY KEY (id), 
    CONSTRAINT fk_reminder_drafts_company_id_customers FOREIGN KEY(company_id, customer_id) REFERENCES customers (company_id, id) ON DELETE RESTRICT, 
    CONSTRAINT ck_reminder_drafts_ck_reminder_drafts_valid_status CHECK (status in ('draft', 'approved', 'cancelled')), 
    CONSTRAINT fk_reminder_drafts_company_id_companies FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_reminder_drafts_created_by_user_id_users FOREIGN KEY(created_by_user_id) REFERENCES users (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_reminder_drafts_approved_by_user_id_users FOREIGN KEY(approved_by_user_id) REFERENCES users (id) ON DELETE RESTRICT
);

CREATE INDEX ix_reminders_company_status ON reminder_drafts (company_id, status);

INSERT INTO alembic_version (version_num) VALUES ('0001_lifecare_core') RETURNING alembic_version.version_num;

-- Running upgrade 0001_lifecare_core -> 0002_user_sessions

ALTER TABLE memberships ADD CONSTRAINT uq_memberships_company_id_id UNIQUE (company_id, id);

CREATE TABLE user_sessions (
    id UUID NOT NULL, 
    user_id UUID NOT NULL, 
    company_id UUID NOT NULL, 
    membership_id UUID NOT NULL, 
    refresh_token_hash VARCHAR(64) NOT NULL, 
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    revoked_at TIMESTAMP WITH TIME ZONE, 
    last_used_at TIMESTAMP WITH TIME ZONE, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_user_sessions PRIMARY KEY (id), 
    CONSTRAINT fk_user_sessions_user_id_memberships FOREIGN KEY(user_id, company_id) REFERENCES memberships (user_id, company_id) ON DELETE CASCADE, 
    CONSTRAINT fk_user_sessions_company_id_memberships FOREIGN KEY(company_id, membership_id) REFERENCES memberships (company_id, id) ON DELETE CASCADE, 
    CONSTRAINT uq_user_sessions_refresh_token_hash UNIQUE (refresh_token_hash)
);

CREATE INDEX ix_user_sessions_user_id ON user_sessions (user_id);

CREATE INDEX ix_user_sessions_company_id ON user_sessions (company_id);

CREATE INDEX ix_user_sessions_expires_at ON user_sessions (expires_at);

UPDATE alembic_version SET version_num='0002_user_sessions' WHERE alembic_version.version_num = '0001_lifecare_core';

-- Running upgrade 0002_user_sessions -> 0003_expenses

CREATE TABLE expenses (
    id UUID NOT NULL, 
    company_id UUID NOT NULL, 
    staff_profile_id UUID, 
    submitted_by_user_id UUID NOT NULL, 
    category VARCHAR(60) NOT NULL, 
    description TEXT NOT NULL, 
    amount NUMERIC(12, 2) NOT NULL, 
    expense_date DATE NOT NULL, 
    status VARCHAR(20) DEFAULT 'submitted' NOT NULL, 
    approved_by_user_id UUID, 
    approved_at TIMESTAMP WITH TIME ZONE, 
    decision_note VARCHAR(500), 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_expenses PRIMARY KEY (id), 
    CONSTRAINT ck_expenses_ck_expenses_positive_amount CHECK (amount > 0), 
    CONSTRAINT ck_expenses_ck_expenses_valid_status CHECK (status in ('submitted', 'approved', 'rejected')), 
    CONSTRAINT fk_expenses_company_id_companies FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_expenses_company_id_staff_profiles FOREIGN KEY(company_id, staff_profile_id) REFERENCES staff_profiles (company_id, id) ON DELETE RESTRICT, 
    CONSTRAINT fk_expenses_submitted_by_user_id_users FOREIGN KEY(submitted_by_user_id) REFERENCES users (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_expenses_approved_by_user_id_users FOREIGN KEY(approved_by_user_id) REFERENCES users (id) ON DELETE RESTRICT
);

CREATE INDEX ix_expenses_company_date ON expenses (company_id, expense_date);

CREATE INDEX ix_expenses_company_status ON expenses (company_id, status);

UPDATE alembic_version SET version_num='0003_expenses' WHERE alembic_version.version_num = '0002_user_sessions';

-- Running upgrade 0003_expenses -> 0004_auth_rate_limits

CREATE TABLE auth_rate_limits (
    key_hash VARCHAR(64) NOT NULL, 
    bucket_type VARCHAR(20) NOT NULL, 
    window_started_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    attempts INTEGER DEFAULT '0' NOT NULL, 
    blocked_until TIMESTAMP WITH TIME ZONE, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_auth_rate_limits PRIMARY KEY (key_hash), 
    CONSTRAINT ck_auth_rate_limits_ck_auth_rate_limits_non_negative_attempts CHECK (attempts >= 0)
);

CREATE INDEX ix_auth_rate_limits_updated_at ON auth_rate_limits (updated_at);

UPDATE alembic_version SET version_num='0004_auth_rate_limits' WHERE alembic_version.version_num = '0003_expenses';

-- Running upgrade 0004_auth_rate_limits -> 0005_tenant_rls

ALTER TABLE "staff_profiles" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "staff_profiles" FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_company_scope ON "staff_profiles"
            FOR ALL
            USING (company_id = NULLIF(current_setting('app.current_company_id', true), '')::uuid)
            WITH CHECK (company_id = NULLIF(current_setting('app.current_company_id', true), '')::uuid);

ALTER TABLE "customers" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "customers" FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_company_scope ON "customers"
            FOR ALL
            USING (company_id = NULLIF(current_setting('app.current_company_id', true), '')::uuid)
            WITH CHECK (company_id = NULLIF(current_setting('app.current_company_id', true), '')::uuid);

ALTER TABLE "financial_years" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "financial_years" FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_company_scope ON "financial_years"
            FOR ALL
            USING (company_id = NULLIF(current_setting('app.current_company_id', true), '')::uuid)
            WITH CHECK (company_id = NULLIF(current_setting('app.current_company_id', true), '')::uuid);

ALTER TABLE "imports" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "imports" FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_company_scope ON "imports"
            FOR ALL
            USING (company_id = NULLIF(current_setting('app.current_company_id', true), '')::uuid)
            WITH CHECK (company_id = NULLIF(current_setting('app.current_company_id', true), '')::uuid);

ALTER TABLE "audit_events" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "audit_events" FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_company_scope ON "audit_events"
            FOR ALL
            USING (company_id = NULLIF(current_setting('app.current_company_id', true), '')::uuid)
            WITH CHECK (company_id = NULLIF(current_setting('app.current_company_id', true), '')::uuid);

ALTER TABLE "tasks" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "tasks" FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_company_scope ON "tasks"
            FOR ALL
            USING (company_id = NULLIF(current_setting('app.current_company_id', true), '')::uuid)
            WITH CHECK (company_id = NULLIF(current_setting('app.current_company_id', true), '')::uuid);

ALTER TABLE "reminder_drafts" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "reminder_drafts" FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_company_scope ON "reminder_drafts"
            FOR ALL
            USING (company_id = NULLIF(current_setting('app.current_company_id', true), '')::uuid)
            WITH CHECK (company_id = NULLIF(current_setting('app.current_company_id', true), '')::uuid);

ALTER TABLE "expenses" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "expenses" FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_company_scope ON "expenses"
            FOR ALL
            USING (company_id = NULLIF(current_setting('app.current_company_id', true), '')::uuid)
            WITH CHECK (company_id = NULLIF(current_setting('app.current_company_id', true), '')::uuid);

ALTER TABLE "import_rows" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "import_rows" FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_import_rows_scope ON "import_rows"
        FOR ALL
        USING (
            EXISTS (
                SELECT 1 FROM "imports"
                WHERE "imports"."id" = "import_rows"."import_id"
                  AND "imports"."company_id" = NULLIF(current_setting('app.current_company_id', true), '')::uuid
            )
        )
        WITH CHECK (
            EXISTS (
                SELECT 1 FROM "imports"
                WHERE "imports"."id" = "import_rows"."import_id"
                  AND "imports"."company_id" = NULLIF(current_setting('app.current_company_id', true), '')::uuid
            )
        );

UPDATE alembic_version SET version_num='0005_tenant_rls' WHERE alembic_version.version_num = '0004_auth_rate_limits';

-- Running upgrade 0005_tenant_rls -> 0006_reporting_facts

CREATE TABLE reporting_facts (
    id UUID NOT NULL, 
    company_id UUID NOT NULL, 
    financial_year_id UUID NOT NULL, 
    source_import_id UUID NOT NULL, 
    report_type VARCHAR(50) NOT NULL, 
    business_key VARCHAR(200) NOT NULL, 
    business_date DATE, 
    normalized_data JSONB NOT NULL, 
    source_row_number INTEGER NOT NULL, 
    imported_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_reporting_facts PRIMARY KEY (id), 
    CONSTRAINT uq_reporting_fact_key UNIQUE (company_id, financial_year_id, report_type, business_key), 
    CONSTRAINT fk_reporting_facts_company_id_companies FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_reporting_facts_company_id_financial_years FOREIGN KEY(company_id, financial_year_id) REFERENCES financial_years (company_id, id) ON DELETE RESTRICT, 
    CONSTRAINT fk_reporting_facts_source_import_id_imports FOREIGN KEY(source_import_id) REFERENCES imports (id) ON DELETE RESTRICT, 
    CONSTRAINT ck_reporting_facts_ck_reporting_facts_valid_report_type CHECK (report_type in ('sales_invoices', 'receipts', 'purchases', 'inventory')), 
    CONSTRAINT ck_reporting_facts_ck_reporting_facts_positive_source_row CHECK (source_row_number > 0)
);

CREATE INDEX ix_reporting_facts_company_fy_type_date ON reporting_facts (company_id, financial_year_id, report_type, business_date);

ALTER TABLE "reporting_facts" ENABLE ROW LEVEL SECURITY;

ALTER TABLE "reporting_facts" FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_company_scope ON "reporting_facts"
        FOR ALL
        USING (company_id = NULLIF(current_setting('app.current_company_id', true), '')::uuid)
        WITH CHECK (company_id = NULLIF(current_setting('app.current_company_id', true), '')::uuid);

UPDATE alembic_version SET version_num='0006_reporting_facts' WHERE alembic_version.version_num = '0005_tenant_rls';

-- Running upgrade 0006_reporting_facts -> 0007_import_reconciliation

ALTER TABLE imports ADD COLUMN reconciliation_status VARCHAR(20) DEFAULT 'pending' NOT NULL;

ALTER TABLE imports ADD COLUMN control_row_count INTEGER;

ALTER TABLE imports ADD COLUMN control_total NUMERIC(14, 2);

ALTER TABLE imports ADD COLUMN reconciled_by_user_id UUID;

ALTER TABLE imports ADD COLUMN reconciled_at TIMESTAMP WITH TIME ZONE;

ALTER TABLE imports ADD COLUMN reconciliation_summary JSONB DEFAULT '{}'::jsonb NOT NULL;

ALTER TABLE imports ADD CONSTRAINT fk_imports_reconciled_by_user_id_users FOREIGN KEY(reconciled_by_user_id) REFERENCES users (id) ON DELETE RESTRICT;

ALTER TABLE imports ADD CONSTRAINT ck_imports_ck_imports_valid_reconciliation_status CHECK (reconciliation_status in ('pending', 'matched', 'mismatch'));

UPDATE alembic_version SET version_num='0007_import_reconciliation' WHERE alembic_version.version_num = '0006_reporting_facts';

-- Running upgrade 0007_import_reconciliation -> 0008_audit_immutable

CREATE OR REPLACE FUNCTION public.lifecare_reject_audit_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog
        AS $$
        BEGIN
            RAISE EXCEPTION 'audit_events are append-only; UPDATE and DELETE are prohibited';
        END;
        $$;

CREATE TRIGGER audit_events_append_only
        BEFORE UPDATE OR DELETE ON audit_events
        FOR EACH ROW EXECUTE FUNCTION public.lifecare_reject_audit_mutation();

REVOKE ALL PRIVILEGES ON FUNCTION public.lifecare_reject_audit_mutation() FROM PUBLIC;

DO $$
        DECLARE role_name text;
        BEGIN
            FOREACH role_name IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
                    EXECUTE format('REVOKE ALL PRIVILEGES ON FUNCTION public.lifecare_reject_audit_mutation() FROM %I', role_name);
                END IF;
            END LOOP;
        END
        $$;;

UPDATE alembic_version SET version_num='0008_audit_immutable' WHERE alembic_version.version_num = '0007_import_reconciliation';

-- Running upgrade 0008_audit_immutable -> 0009_lifecare_app_grants

REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM PUBLIC;

DO $$
        DECLARE role_name text;
        BEGIN
            FOREACH role_name IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
                    EXECUTE format('REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM %I', role_name);
                END IF;
            END LOOP;
        END
        $$;;

REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC;

DO $$
        DECLARE role_name text;
        BEGIN
            FOREACH role_name IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
                    EXECUTE format('REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM %I', role_name);
                END IF;
            END LOOP;
        END
        $$;;

GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE companies, users, memberships, staff_profiles, financial_years, customers, imports, import_rows, audit_events, tasks, reminder_drafts, user_sessions, expenses, auth_rate_limits, reporting_facts TO lifecare_app;

GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO lifecare_app;

UPDATE alembic_version SET version_num='0009_lifecare_app_grants' WHERE alembic_version.version_num = '0008_audit_immutable';
RESET ROLE;
