# Life Care BI API — Phase 3 foundation

This service is an initial secure-backend scaffold for the Life Care BI frontend. It deliberately does **not** create business tables or accept Tally uploads yet. The database schema and retention model need owner review before migrations are introduced.

## Included

- FastAPI service with health and database-readiness endpoints.
- PostgreSQL 16 service in a private Docker Compose network; no public database port.
- SQLAlchemy connection check with pre-ping.
- Exact-origin CORS configuration; wildcard origins are rejected.
- Argon2 password hashing and short-lived, issuer/audience-validated JWT helper functions.
- Production API docs disabled by default.
- Container runs as a non-root user.
- Basic endpoint tests.

## Local setup

1. Copy `.env.example` to `.env`.
2. Set a unique PostgreSQL password and a cryptographically random JWT secret of at least 32 bytes. Do not commit `.env`.
3. Export the same PostgreSQL password to your shell as `POSTGRES_PASSWORD`.
4. Set `CORS_ALLOWED_ORIGINS` to the exact frontend origin(s).
5. Run `docker compose -f docker-compose.backend.yml up --build`.
6. Check `GET /api/v1/health` and `GET /api/v1/ready`.

For local tests:

```bash
cd backend
python -m venv .venv
# Activate the environment, then:
pip install -r requirements.txt
pytest -q
```

## Security boundaries

- Never put Tally exports, backups, customer data, JWT secrets, database passwords or production environment files in Git.
- Keep PostgreSQL private; expose the API only behind HTTPS through a reverse proxy or managed platform.
- Use least-privilege accounts and owner-controlled access.
- Do not enable public signup. User provisioning and roles must be owner-controlled.
- Tokens must remain short-lived. Add refresh-token rotation and revocation before production.
- Audit every read/export/write of customer and financial data in the eventual database layer.
- Apply company and financial-year scoping to every business query.
- Encrypt backups and define retention/deletion rules before storing live records.
- TallyPrime remains the accounting source of truth. This API must not post vouchers or perform GST accounting.

## Deliberately not included yet

No SQLAlchemy business models, migrations, upload endpoints, user table, customer table, or financial ledger tables have been created. Those are schema decisions and require approval after reviewing the proposed data model and access roles. The current browser-local prototype should only be tested with synthetic or anonymised records.
