# LifeCare staging deployment runbook

**Scope:** disposable staging only. Do not use real customer, staff, invoice, payment or Tally data on this free staging stack.

## Staging topology

- Frontend: existing Vercel project.
- API: Render Free Docker web service in Singapore, declared in `render.yaml`; auto-deploy waits for CI checks.
- Database: the existing active Supabase project `hoxdifmsybhlglvnqslr`, organization `Life care medical`, region Tokyo (ap-northeast-1), Free plan.
- Browser API traffic: Vercel same-origin rewrite in `vercel.json` proxies `/api/*` to the Render API.
- Database identities: Supabase-managed `postgres` used only for initial setup, `lifecare_migrator` for Alembic, and `lifecare_app` for runtime.

The Supabase staging schema is now applied through Alembic revision `0012_scope_tenant_policies` (16 public tables). It contains no company or user rows yet. All app tables are owned by `lifecare_migrator`. Tenant-owned tables have forced RLS and company policies; global identity/auth tables have RLS policies scoped to `lifecare_app`; Alembic history is scoped to `lifecare_migrator`. The RLS auto-enable event trigger remains enabled but its function is SECURITY INVOKER and cannot be executed by PUBLIC, anon, authenticated or service_role. Tenant policies explicitly target `lifecare_app`; global identity/auth policies are also scoped to that role, and Alembic metadata is limited to `lifecare_migrator`. Supabase reports no security findings, missing RLS policies, RLS init-plan warnings or unindexed foreign keys. The remaining 28 unused-index notices are expected on a brand-new database with no application traffic. Its remaining notices are unused-index notices because this new staging database has no application traffic.

Render Free services sleep after 15 minutes idle and can take about a minute to wake. Supabase Free has compute, database size, egress and pause limits. This stack is only for a staging smoke test; it is not approved for real business data or always-on operations.

## 1. Database roles and secrets are provisioned

The role-setup migration creates two dedicated non-superuser roles and stores their credentials in Supabase Vault:
- `lifecare-migrator-db-password`
- `lifecare-app-db-password`
- `lifecare-customer-phone-keyring`

The two role passwords are different random 32-byte hex values. The phone keyring is a versioned JSON object with a 32-byte AES-256 key. These secrets are not printed in GitHub commits or chat.

In Supabase Dashboard → SQL Editor, retrieve the values privately:

```sql
select name, decrypted_secret
from vault.decrypted_secrets
where name in (
  'lifecare-migrator-db-password',
  'lifecare-app-db-password',
  'lifecare-customer-phone-keyring'
)
order by name;
```

Do not paste query results into chat or commit them. Copy them directly into a password manager / Render secret settings. Keep the Vault entries as the protected source of truth.

## 2. Copy the Supabase session-pooler host

1. Open project `hoxdifmsybhlglvnqslr`.
2. Click **Connect** → **Session pooler**.
3. Copy the pooler hostname exactly as shown. Do not derive it from the region.
4. Use port `5432`, database `postgres`, and SSL mode `require`.

Render's Free service is IPv4-only. Supabase documentation recommends the shared session pooler for persistent backends on IPv4-only networks; direct connections are IPv6 unless the project has a paid IPv4 add-on. Session mode supports prepared statements and the database session features needed by common PostgreSQL drivers.

## 3. Apply application migrations as lifecare_migrator

Construct this SQLAlchemy URL using the password from Vault and the pooler host:

```text
postgresql+psycopg://lifecare_migrator.hoxdifmsybhlglvnqslr:<MIGRATOR_PASSWORD>@<POOLER_HOST>:5432/postgres?sslmode=require
```

On a trusted local machine with Python 3.12:

```bash
python -m venv .venv
# Activate the virtual environment, then:
python -m pip install -r backend/requirements.txt
```

Set `DATABASE_URL` to the migration URL, then:

```bash
cd backend
python -m alembic upgrade head
python -m alembic current
cd ..
```

The initial schema and migrations through `0011_foreign_key_indexes` have already been applied to this staging project using `lifecare_migrator`. The command below is for a fresh/recreated database or to confirm no pending Alembic migrations; it should report the current version as `0011_foreign_key_indexes`. Do not run migrations as `postgres`, `service_role`, or `lifecare_app`.

## 4. Create the first Owner account

Use the runtime database URL in a trusted local terminal. Run the bootstrap script interactively so the password is hidden and confirmed:

```bash
export DATABASE_URL='postgresql+psycopg://lifecare_app.hoxdifmsybhlglvnqslr:<APP_PASSWORD>@<POOLER_HOST>:5432/postgres?sslmode=require'
cd backend
python scripts/bootstrap_owner.py
```

Enter your owner email and display name when prompted. Set the password twice at the hidden prompts; use at least 12 characters. The company name and slug default to `Life Care Medical Agency` and `life-care-medical-agency`. No password is echoed or put in shell history.

The bootstrap script refuses to run if any user or company already exists. It has not yet been run on this staging database; the `users` and `companies` tables are empty. Do not run it again after the first Owner is created. Keep the runtime `DATABASE_URL` out of shell history where possible, and unset it after the bootstrap operation.
## 5. Deploy the API on Render

1. Open Render and choose **New → Blueprint**.
2. Connect this GitHub repository and select branch `feature/lifecare-user-offboarding`.
3. Render should detect `render.yaml` and create `lifecare-bi-api-vishal`.
4. Set these prompted environment variables:
   - `DATABASE_URL`: the restricted `lifecare_app` SQLAlchemy URL only.
   - `CUSTOMER_PHONE_KEYS_JSON`: the exact JSON value from Vault.
   - `CORS_ALLOWED_ORIGINS`: the exact HTTPS Vercel origin used for the frontend (no path or trailing slash).
5. `JWT_SECRET_KEY` is generated by Render's Blueprint.
6. Let Render deploy after the branch CI checks pass.
7. Confirm `/api/v1/health` and `/api/v1/ready` return success.

Do not add the Supabase `postgres` password, migration-role URL, Vault credentials or API keys to the Render service. Only the restricted runtime database URL and phone keyring belong there.

## 6. Connect and verify Vercel

1. Confirm the existing Vercel project is linked to this repository.
2. Deploy the same branch / preview with the committed `vercel.json` rewrite.
3. Open the frontend preview and submit the Owner email/password created in step 4.
4. Verify login, refresh, page reload, logout, failed-password handling and CSRF on state-changing requests.
5. Create synthetic Admin and Staff accounts; verify each role's permissions and staff offboarding.
6. Do not create real employee accounts until production hosting, restore and support procedures are approved.

## 7. Acceptance checks

- [ ] Owner can sign in and manage staff accounts.
- [ ] Admin can manage staff but cannot change owner permissions.
- [ ] Staff can access assigned office workflows but cannot see financial reports or import controls.
- [ ] Customer phone values are stored encrypted and decrypted only by authenticated API access.
- [ ] A Tally CSV is validated, staged, owner-accepted and reconciled against a matching row count and control total before reporting.
- [ ] Cross-company RLS isolation and append-only audit triggers pass integration tests.
- [ ] Health and database readiness endpoints are healthy.

## Rollback and cleanup

- Staging is disposable. Stop the Render service and delete the staging Supabase project only after preserving any synthetic test evidence you need.
- Do not run `bootstrap_owner.py` again on a database that already contains a user or company.
- No real business records or customer data should be uploaded.