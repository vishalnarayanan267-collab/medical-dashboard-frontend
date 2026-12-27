# LifeCare MVP — Local Development Runbook

This branch connects the office dashboard to the LifeCare authentication API and verifies the backend against disposable PostgreSQL in CI.

## Safety boundaries

- Use synthetic data during development and preview.
- Do not import real customer records, bank details, Tally exports or employee personal data into CI or a public preview.
- TallyPrime remains the accounting source of truth.
- The dashboard currently displays illustrative sample analytics. The warning shown in the UI is intentional; those figures are not LifeCare business results.
- The CSV Upload Center uses browser local storage, which is not encrypted. Use synthetic/sample CSVs only. Do not upload real Tally exports, customer/employee personal data, phone numbers or financial records until an approved server-side import pipeline, encryption/key management and access controls are implemented.
- No live database, production hosting, automatic WhatsApp/SMS sending or financial transaction permissions are configured by this branch.

## Backend setup

1. Start a local PostgreSQL database. For example, use a disposable local container with a development-only password.
2. From the `backend/` directory, create a virtual environment and install `requirements.txt`.
3. Configure environment variables in your shell (never commit a `.env` file):

   - `APP_ENV=development`
   - `DATABASE_URL=postgresql+psycopg://<local-user>:<local-password>@localhost:5432/<local-database>`
   - `JWT_SECRET_KEY=<random-secret-at-least-32-bytes>`
   - `CORS_ALLOWED_ORIGINS=http://localhost:5173`

4. Apply the reviewed schema to the disposable local database with `python -m alembic upgrade head`.
5. Only after confirming the database is empty and disposable, use the guarded `scripts/bootstrap_owner.py` flow to create the first owner. Follow the script's required environment variables; do not paste credentials into source files or chat.
6. Start the API with `python -m uvicorn app.main:app --reload --port 8000`.

## Frontend setup

1. From the repository root, run `npm ci`.
2. Start the Vite app with `npm run dev`.
3. Vite proxies `/api/*` to `http://127.0.0.1:8000` by default. Set `LIFECARE_API_PROXY_TARGET` when the local API uses another address.
4. The browser uses cookie-based authentication and the CSRF double-submit token. The API's readable CSRF cookie is scoped to `/`; access and refresh tokens remain HttpOnly, with the refresh cookie restricted to the auth path.

## Production deployment gate

Do not deploy this preview as a production office system until a hosting topology is selected and tested. The intended frontend/API arrangement should preserve a same-origin reverse-proxy path (or use a separately reviewed cross-site cookie and CSRF configuration). Production still requires TLS, explicit CORS origins, managed secrets, backups and restore tests, distributed login rate limiting, audit-event enforcement, customer-phone encryption/key management, real-data import reconciliation, and owner approval of the initial account.

## CI verification

- Backend CI uses a disposable PostgreSQL 16 service, applies all Alembic migrations, and runs unit plus authentication and office workflow integration tests.
- Frontend CI installs the lockfile with `npm ci`, runs lint, and builds the production bundle.
- CI credentials are test-only values and must never be reused outside CI.


## Server-side CSV import workflow

The import API accepts CSV files up to 8 MiB and 10,000 rows for sales invoices, receipts, purchases and inventory snapshots. A user must explicitly map exact source headers to canonical fields; no assumed Tally column mapping is applied. The API validates the entire file, rejects invalid batches without storing normalized rows, and stores only mapped normalized fields for fully valid batches. The original upload is not retained as a durable business file. Exact duplicate file hashes are blocked within the company/report/financial-year scope.

An owner can accept or reject a validated batch. Acceptance means the normalized rows are approved for staging only; it does not post ledger entries, alter Tally, or populate live financial charts. The Tally mapping must still be confirmed against an actual export schema using synthetic/anonymised data before real data use. Production data use also requires reviewed database encryption/key management, backup/restore, hosting and access controls.
