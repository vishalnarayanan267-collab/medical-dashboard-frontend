# LifeCare staging deployment runbook

**Scope:** disposable staging only. Do not use real customer, staff, invoice, payment or Tally data on this free staging stack.

## Staging topology

- Frontend: existing Vercel project.
- API: FastAPI service hosted as a Vercel Python function in the same Vercel project as the Vite frontend. The `vercel.json` Services routing keeps `/api/*` same-origin.
- Database: the existing active Supabase project `hoxdifmsybhlglvnqslr`, organization `Life care medical`, region Tokyo (ap-northeast-1), Free plan.
- Browser API traffic: Vercel Services route `/api/*` directly to the FastAPI backend service; cookies and CSRF remain same-origin.
- Database identities: Supabase-managed `postgres` used only for initial setup, `lifecare_migrator` for Alembic, and `lifecare_app` for runtime.

The Supabase staging schema is now applied through Alembic revision `0012_scope_tenant_policies` (16 public tables). It contains no company or user rows yet. All app tables are owned by `lifecare_migrator`. Tenant-owned tables have forced RLS and company policies; global identity/auth tables have RLS policies scoped to `lifecare_app`; Alembic history is scoped to `lifecare_migrator`. The RLS auto-enable event trigger remains enabled but its function is SECURITY INVOKER and cannot be executed by PUBLIC, anon, authenticated or service_role. Tenant policies explicitly target `lifecare_app`; global identity/auth policies are also scoped to that role, and Alembic metadata is limited to `lifecare_migrator`. Supabase reports no security findings, missing RLS policies, RLS init-plan warnings or unindexed foreign keys. The remaining 28 unused-index notices are expected on a brand-new database with no application traffic. Its remaining notices are unused-index notices because this new staging database has no application traffic.

Vercel Hobby functions have serverless execution and usage limits. Supabase Free has compute, database size, egress and pause limits. This stack is only for a staging smoke test; it is not approved for real business data or always-on operations.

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

## 2. Copy the Supabase transaction-pooler host

1. Open project `hoxdifmsybhlglvnqslr`.
2. Click **Connect** → **Transaction pooler**.
3. Copy only the pooler hostname exactly as displayed (the `aws-...pooler.supabase.com` host). Do not derive it from the region: the cluster index cannot be inferred.
4. Use port `6543`, database `postgres`, and SSL mode `require`.
5. The shared transaction pooler is IPv4 accessible and is the correct mode for the Vercel serverless API. The direct Supabase database endpoint is IPv6-only on the Free plan, and Vercel's current serverless region cannot reach that IPv6 address.

The backend is configured with a one-connection SQLAlchemy pool per warm function instance and `prepare_threshold=None`, as required by Supabase transaction mode.

## 3. Migration status

The LifeCare schema is already applied to staging through Alembic revision `0012_scope_tenant_policies`, using `lifecare_migrator`. Do not re-run migrations on this existing staging database unless the repository contains a newer revision. For future migrations, use the session pooler (port `5432`) or a trusted IPv6-capable local route, always as `lifecare_migrator`, never as `postgres`, `service_role`, or `lifecare_app`.

On a trusted local machine with Python 3.12, future migration setup is:

```bash
python -m venv .venv
# Activate the virtual environment, then:
python -m pip install -r backend/requirements.txt
```

Use the URL format `postgresql+psycopg://lifecare_migrator.hoxdifmsybhlglvnqslr:<MIGRATOR_PASSWORD>@<SESSION_POOLER_HOST>:5432/postgres?sslmode=require` for future Alembic commands.

## 4. Create the first Owner account

Use the one-time setup screen at `/?setup=1` after the current branch preview is redeployed.

Retrieve the temporary setup code privately from Supabase Vault using the SQL Editor:

```sql
select decrypted_secret
from vault.decrypted_secrets
where name = 'lifecare-owner-bootstrap-token';
```

Copy the result directly into the setup form. Do not paste it into chat, GitHub, source files or a URL. Enter the Owner email, display name, and a unique password of at least 12 characters twice. The form sends the setup code in a protected HTTPS request header. On success, it signs the new Owner in automatically.

The API uses a PostgreSQL advisory lock and refuses the operation if any user or company already exists. Failed setup-code attempts are database rate-limited. The code is a one-time bootstrap capability, not a normal login credential.

After successful first-owner creation:
1. Remove `INITIAL_OWNER_BOOTSTRAP_TOKEN` from the Vercel Preview environment for this branch and redeploy.
2. Remove the `lifecare-owner-bootstrap-token` secret from Supabase Vault using the approved secret-retention procedure.
3. Verify `/api/v1/auth/me` returns the Owner identity and that a new unauthenticated browser session receives 401.
## 5. Connect the Vercel FastAPI service

1. The Vite frontend and FastAPI backend are deployed together in the existing Vercel project through `vercel.json` Services routing.
2. In Vercel Project → Settings → Environment Variables, set `DATABASE_URL` for Preview branch `feature/lifecare-user-offboarding` to the restricted `lifecare_app` transaction-pooler URL (port `6543`) shown above.
3. The preview already has `APP_ENV=production`, a unique `JWT_SECRET_KEY`, `CUSTOMER_PHONE_KEYS_JSON`, `CUSTOMER_PHONE_ACTIVE_KEY_VERSION=v1`, and the exact preview origin encoded in `CORS_ALLOWED_ORIGINS` as a JSON array. The JWT and phone keys were synced from Vault as encrypted variables.
4. Redeploy the branch preview after replacing `DATABASE_URL`.
5. Verify `/api/v1/health` returns 200 and `/api/v1/ready` returns 200 before attempting owner bootstrap or login.

Do not add the Supabase `postgres` password, migration-role URL, Vault credentials or any service-role key to Vercel. Only the restricted runtime database URL and encrypted phone keyring belong in the backend environment.

## 6. Bootstrap and verify Owner login

1. Once `/api/v1/ready` is healthy, run the hidden-password interactive Owner bootstrap in step 4.
2. Open the Vercel preview. Submit the Owner email/password just created.
3. Verify login, refresh, page reload, logout, failed-password handling and CSRF on state-changing requests.
4. Create synthetic Admin and Staff accounts; verify role permissions and staff offboarding.
5. Do not create real employee accounts until production hosting, restore and support procedures are approved.

## 7. Acceptance checks

- [ ] Owner can sign in and manage staff accounts.
- [ ] Admin can manage staff but cannot change owner permissions.
- [ ] Staff can access assigned office workflows but cannot see financial reports or import controls.
- [ ] Customer phone values are stored encrypted and decrypted only by authenticated API access.
- [ ] A Tally CSV is validated, staged, owner-accepted and reconciled against a matching row count and control total before reporting.
- [ ] Cross-company RLS isolation and append-only audit triggers pass integration tests.
- [ ] Health and database readiness endpoints are healthy.

## Rollback and cleanup

- Staging is disposable. Disable the Vercel preview deployment and delete the staging Supabase project only after preserving any synthetic test evidence you need.
- Do not run `bootstrap_owner.py` again on a database that already contains a user or company.
- No real business records or customer data should be uploaded.