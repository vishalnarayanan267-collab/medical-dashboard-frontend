# Life Care BI API

FastAPI service for LifeCare's internal operations and reconciled business intelligence.

## Supabase deployment roles

The existing Supabase project is `hoxdifmsybhlglvnqslr` in the `Life care medical` organization. The project currently has no application tables. Its pre-existing RLS auto-enable event trigger was hardened: the function now runs as SECURITY INVOKER and is not executable by anon/authenticated/service_role.

A Supabase-specific role bootstrap migration creates:
- `lifecare_migrator`: non-superuser, schema CREATE permission and owner of app objects it creates; used only for Alembic.
- `lifecare_app`: non-superuser runtime role with table SELECT/INSERT/UPDATE/DELETE and sequence access, but no CREATE, TRUNCATE, BYPASSRLS, or ownership.

The bootstrap creates both passwords randomly inside PostgreSQL and stores them, plus a versioned AES-256 phone keyring, in Supabase Vault. It revokes the Supabase Data API roles' privileges on app tables and sets safe default privileges for future objects created by `lifecare_migrator`.

Use the Supabase shared **session pooler** connection string for Render because Render's free service is IPv4-only. Copy the pooler host from the Supabase Dashboard → Connect → Session pooler. Do not guess the pooler cluster hostname.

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
postgresql+psycopg://lifecare_app.hoxdifmsybhlglvnqslr:<password>@<session-pooler-host>:5432/postgres?sslmode=require
```

Set this as Render's `DATABASE_URL`. The API must run only as `lifecare_app`.

## Security boundaries

- Keep Supabase database credentials private.
- Set `APP_ENV=production`, a unique JWT secret, exact HTTPS CORS origin, and the versioned customer phone keyring.
- The AES-256 keyring must be retrieved from Vault and configured only as Render secret environment variables.
- The API database role must remain non-owner, non-superuser and without BYPASSRLS or TRUNCATE.
- TallyPrime remains the accounting source of truth. No ledger write-back or payment execution is provided.
- No automatic WhatsApp/SMS sending is enabled.
- Never commit `.env`, passwords, JWT secrets, phone keys, customer data or Tally exports.

## Tests

```bash
python -m pytest -q
```

Backend CI applies migrations to disposable PostgreSQL 16, creates separate restricted roles, runs integration tests as the runtime role, and builds the API Docker image.