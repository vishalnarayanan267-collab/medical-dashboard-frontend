# Life Care BI API

FastAPI service for the LifeCare internal office and reconciled business-intelligence system.

## Local deployment foundation

The API must **never** connect as the PostgreSQL bootstrap/migration owner. PostgreSQL row-level security is part of the tenant boundary; a superuser or a role with BYPASSRLS can bypass it.

1. Copy the repository-root `.env.example` to `.env`.
2. Replace every placeholder. Generate distinct database passwords with `openssl rand -hex 32`, a JWT secret with `openssl rand -hex 32`, and a customer phone key with `openssl rand -base64 32`.
3. Keep `.env` out of Git and do not use real customer data in local or preview environments.
4. Start PostgreSQL: `docker compose -f docker-compose.backend.yml up -d db`.
5. Create the restricted API role: `docker compose -f docker-compose.backend.yml --profile setup run --rm role-init`.
6. Apply reviewed migrations using the separate migration-owner credential: `docker compose -f docker-compose.backend.yml --profile setup run --rm migrate`.
7. Start the API: `docker compose -f docker-compose.backend.yml up -d api`.
8. Verify `GET /api/v1/health` and `GET /api/v1/ready` through the approved local reverse proxy.

The role bootstrap grants the API role only CONNECT, schema USAGE, table SELECT/INSERT/UPDATE/DELETE and sequence USAGE/SELECT/UPDATE. It does not grant superuser, database/schema creation, role creation, BYPASSRLS or TRUNCATE. Default privileges are configured for future objects created by the migration owner. Migrations run separately as the owner; the API uses only `lifecare_app`.

The setup profile is deliberately explicit: Compose does not silently run schema migrations on every API restart. On an existing database volume, rerun role bootstrap after reviewing the role and grants; it is idempotent and resets the runtime role password to the configured value.

## Security boundaries

- Keep PostgreSQL on a private network; do not expose its port publicly.
- Place the API behind HTTPS and configure exact CORS origins.
- Set `APP_ENV=production`, `JWT_SECRET_KEY`, `CUSTOMER_PHONE_KEYS_JSON` and `CUSTOMER_PHONE_ACTIVE_KEY_VERSION` before production-mode startup.
- The customer phone keyring is secret material. Store it in a secrets manager for real deployment; do not place it in Git, issue comments, logs or ChatGPT.
- Use a non-owner, non-superuser API role without BYPASSRLS.
- TallyPrime remains the accounting source of truth. No ledger write-back or payment execution is provided.
- No automatic WhatsApp/SMS sending is enabled.

## Tests

```bash
cd backend
python -m venv .venv
# Activate the environment, then:
pip install -r requirements.txt
pytest -q
```

Backend CI applies migrations to disposable PostgreSQL 16, creates a separate restricted runtime role, and runs API integration tests against that role.
