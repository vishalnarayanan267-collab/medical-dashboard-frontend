# Life Care BI API

FastAPI service for LifeCare's internal operations and reconciled business intelligence.

## Supabase deployment roles

The existing Supabase project is `hoxdifmsybhlglvnqslr` in the `Life care medical` organization. Its LifeCare schema is applied through Alembic revision `0012_scope_tenant_policies` (16 public application/system tables). There are no company/user or business records yet. The pre-existing RLS auto-enable event trigger was hardened: its function runs as SECURITY INVOKER and is not executable by anon/authenticated/service_role.

A Supabase-specific role bootstrap migration creates:
- `lifecare_migrator`: non-superuser, schema CREATE permission and owner of app objects it creates; used only for Alembic.
- `lifecare_app`: non-superuser runtime role with table SELECT/INSERT/UPDATE/DELETE and sequence access, but no CREATE, TRUNCATE, BYPASSRLS, or ownership.

The role bootstrap generated two separate random 32-byte passwords and a versioned AES-256 phone keyring inside PostgreSQL, stored them in Supabase Vault, and restricted Supabase Data API privileges. `lifecare_app` has explicit DML only on approved application tables, no TRUNCATE, no schema CREATE and no BYPASSRLS. Alembic history is not accessible to the API role; future app tables must receive explicit grants in their migration.

Use the Supabase shared **transaction pooler** for the Vercel serverless API. Copy its host from the Supabase Dashboard → Connect → Transaction pooler. Do not guess the pooler cluster hostname. Port `6543` is IPv4 accessible on the Free plan and transaction mode is suitable for serverless.

## Run migrations

Retrieve `lifecare-migrator-db-password` from Supabase Vault privately and form the SQLAlchemy URL:

```text
postgresql+psycopg://lifecare_migrator.hoxdifmsybhlglvnqslr:<password>@<session-pooler-host>:5432/postgres?sslmode=require
```

Set it as `DATABASE_URL`, then run:

```bash
cd backend
python -m pip install -r requirements.txt
python -m alembic upgrade head
```

Run this from a trusted local environment. Do not use Supabase `postgres` or `service_role` credentials for the API.

## Runtime API connection

Use `lifecare_app` with its own password from Vault:

```text
postgresql+psycopg://lifecare_app.hoxdifmsybhlglvnqslr:<password>@<transaction-pooler-host>:6543/postgres?sslmode=require
```

Set this as Vercel Preview's `DATABASE_URL`. The API must run only as `lifecare_app`.

## Security boundaries

- Keep Supabase database credentials private.
- Set `APP_ENV=production`, a unique JWT secret, exact HTTPS CORS origin, and the versioned customer phone keyring.
- The AES-256 keyring must be retrieved from Vault and configured only as Render secret environment variables.
- The API database role must remain non-owner, non-superuser and without BYPASSRLS or TRUNCATE. Serverless SQLAlchemy configuration uses one connection per warm instance and disables prepared statements for transaction pooling.
- TallyPrime remains the accounting source of truth. No ledger write-back or payment execution is provided.
- No automatic WhatsApp/SMS sending is enabled.
- Never commit `.env`, passwords, JWT secrets, phone keys, customer data or Tally exports.

## Tests

```bash
python -m pytest -q
```

Backend CI applies migrations to disposable PostgreSQL 16, creates separate restricted roles, runs integration tests as the runtime role, and builds the API Docker image.