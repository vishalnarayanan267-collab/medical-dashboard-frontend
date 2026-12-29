SET ROLE lifecare_migrator;
-- Running upgrade 0010_supabase_rls_runtime -> 0011_foreign_key_indexes

CREATE INDEX ix_expenses_company_staff_fk ON expenses (company_id, staff_profile_id);

CREATE INDEX ix_expenses_submitted_by_user ON expenses (submitted_by_user_id);

CREATE INDEX ix_expenses_approved_by_user ON expenses (approved_by_user_id);

CREATE INDEX ix_imports_company_finyear_fk ON imports (company_id, financial_year_id);

CREATE INDEX ix_imports_uploaded_by_user ON imports (uploaded_by_user_id);

CREATE INDEX ix_imports_accepted_by_user ON imports (accepted_by_user_id);

CREATE INDEX ix_imports_reconciled_by_user ON imports (reconciled_by_user_id);

CREATE INDEX ix_reminders_company_customer_fk ON reminder_drafts (company_id, customer_id);

CREATE INDEX ix_reminders_created_by_user ON reminder_drafts (created_by_user_id);

CREATE INDEX ix_reminders_approved_by_user ON reminder_drafts (approved_by_user_id);

CREATE INDEX ix_reporting_facts_source_import_fk ON reporting_facts (source_import_id);

CREATE INDEX ix_tasks_company_assignee_fk ON tasks (company_id, assigned_staff_profile_id);

CREATE INDEX ix_tasks_created_by_user ON tasks (created_by_user_id);

CREATE INDEX ix_user_sessions_user_company_fk ON user_sessions (user_id, company_id);

CREATE INDEX ix_user_sessions_company_membership_fk ON user_sessions (company_id, membership_id);

UPDATE alembic_version SET version_num='0011_foreign_key_indexes' WHERE alembic_version.version_num = '0010_supabase_rls_runtime';
RESET ROLE;
