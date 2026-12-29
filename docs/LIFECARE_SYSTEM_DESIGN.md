# LifeCare Medical Agency — System Design and Security Blueprint

**Status:** Implemented engineering baseline; production deployment not yet approved | **Updated:** 28 December 2026

## Product boundary
LifeCare is a single-company internal operating system for office workflows and read-only business intelligence. TallyPrime remains the accounting source of truth. The app must not silently post ledger entries, move money, or send customer messages.

## Runtime architecture

```mermaid
flowchart TB
  Staff[Owner and staff] --> Web[React dashboard]
  Web -->|HTTPS, cookies, CSRF| API[FastAPI API]
  API --> Auth[Authentication, authorization and CSRF]
  API --> Ops[Tasks and expense claims]
  API --> Customers[Encrypted customer master]
  API --> Imports[CSV validation and staging]
  Auth --> DB[(PostgreSQL + RLS)]
  Ops --> DB
  Customers --> DB
  Imports --> DB
  API --> Audit[Append-only audit events]
  Audit --> DB
  Tally[TallyPrime] -. manual CSV export .-> Imports
  Imports --> Review[Owner acceptance]
  Review --> Reconcile[Tally row-count and total match]
  Reconcile --> Facts[Canonical reporting facts]
  Facts --> BI[Read-only reports]
  BI -. future, gated .-> AI[Future AI assistant]
```

- Frontend: React + Vite; same-origin API path.
- Backend: FastAPI, SQLAlchemy 2, Pydantic and Alembic.
- Database: PostgreSQL 16 in CI; production provider not selected.
- Authentication: Argon2, short-lived access JWT, opaque rotating refresh tokens, HttpOnly cookies, global CSRF validation, HMAC-keyed PostgreSQL login throttling, session revocation and staff offboarding.
- Field Work remains a separate product and login boundary until an explicit integration is designed.

## Tenant isolation
Every authenticated request derives its company from the signed access token. The SQLAlchemy session stores that company identifier and applies it as a transaction-local PostgreSQL setting on every transaction. RLS policies restrict staff profiles, customers, financial years, imports, import rows, audit events, tasks, reminders, expenses and reporting facts. Tenant policies wrap the transaction-local company setting in a scalar SELECT so PostgreSQL can evaluate it once as an InitPlan. Import rows inherit company scope through their parent import batch.

Global identity/authentication tables (users, companies, memberships, user_sessions and auth_rate_limits) keep RLS enabled with policies explicitly targeted to the `lifecare_app` backend role; tenant business-table policies are also explicitly scoped to `lifecare_app`; they are not row-filtered by tenant because login and refresh must resolve identity before a tenant context is established. The backend must always constrain membership/session queries by user and company. `alembic_version` is role-scoped to `lifecare_migrator` only and has no API grant. This is an intentional single-company-first trust boundary; multi-company expansion requires a renewed identity/RLS design. Production runtime credentials must be a non-owner, non-superuser role without BYPASSRLS. Never run the API as the migration owner.

Database credentials are split into three roles: `lifecare_bootstrap` is used only for initial role/database setup; `lifecare_migrator` is a non-superuser database/schema owner used only for Alembic migrations; and `lifecare_app` is the API runtime role. The API role has no ownership, superuser, BYPASSRLS, schema-creation or TRUNCATE privileges; it receives table DML and sequence privileges only for the explicit application objects granted by migration `0009_lifecare_app_grants`. The migration role has no blanket default DML grant to the API role, so Alembic metadata and future system tables are not automatically exposed. Every future application-table migration must explicitly grant only the required operations to `lifecare_app`. CI asserts the API role cannot modify `alembic_version`, create schema objects or bypass RLS, while it can perform required application DML; a separate disposable-database admin connection is used only to truncate test fixtures.

## Roles
| Role | Permissions |
|---|---|
| Owner | Company oversight, staff administration, financial-year setup, import acceptance/rejection and approvals |
| Admin | Office administration, staff and task management |
| Reviewer | Operational review and import submission/validation; no owner-only acceptance |
| Staff | Own assigned tasks, permitted status changes and own expense claims |

Backend authorization is authoritative; hiding a button in React is not a security control.

## Financial data lifecycle
1. Authorized staff select a financial year and report type.
2. They map exact source headers to canonical fields; no Tally column mapping is assumed.
3. The API validates CSV encoding, header shape, file size, row count, required fields, date ranges and numeric precision.
4. SHA-256 duplicate detection prevents repeat processing in the same company/report/FY scope.
5. Any invalid row fails the batch; no normalized rows are stored.
6. Fully valid rows are stored as normalized staging data only; the original upload is not retained as a durable file.
7. The owner accepts or rejects the staged batch. Acceptance only authorizes reconciliation; it does not publish figures. Rejection discards normalized rows while retaining audit metadata.
8. The owner enters the matching Tally control row count and total. A mismatch keeps the batch out of reporting; the owner may correct the control values and retry.
9. Only an exact row-count match and a total match within ₹0.01 promotes normalized rows into canonical reporting facts. This still does not post ledger entries to Tally.

Supported staging types: sales invoices, receipts, purchase invoices and inventory snapshots.

## Security baseline
Implemented in the current branch family: Argon2 passwords; session-bound access tokens; refresh rotation and replay revocation; HttpOnly/SameSite cookies; global CSRF on cookie-authenticated mutations; HMAC-keyed database-backed login throttling; role and company checks; PostgreSQL RLS; append-only audit events; staff account deactivation with session revocation; explicit CSV mapping and fail-closed validation; owner-controlled Tally reconciliation; AES-256-GCM customer phone encryption and company-scoped customer APIs.

Required before real business data: production secrets manager and key rotation/re-encryption; reviewed RLS and least-privilege database roles; TLS and network restrictions; encrypted backups and a witnessed restore drill; monitoring/alerting; dependency and authorization review; retention/offboarding procedures; incident response.

## Production gates
- Engineering preview: synthetic data only; CI migrations and API/frontend tests pass.
- Business-data pilot: verify Tally mappings from anonymised exports; document voucher, tax, return, opening-balance and allocation rules; validate reconciliation with the owner/accountant.
- Production: choose hosting/region/cost owner; configure secrets, TLS, monitoring, backups, restore and recovery; review migrations; bootstrap owner securely; train staff and obtain operational sign-off.

## Current limitations
- Only owner-reconciled import batches are promoted to canonical financial facts. Accepted-but-unreconciled or mismatched batches remain excluded from financial reports.
- Forecasting is deliberately disabled until sufficient reconciled monthly history exists and a forecast model has been back-tested. The AI assistant is a non-connected placeholder and has no customer or transaction data access.
- No live Tally API/write-back, payment execution, automatic WhatsApp/SMS sending or production cloud deployment exists.
- Login throttling is database-backed and shared across application instances; deployment behind a proxy must preserve a trusted client-IP boundary rather than blindly trusting user-supplied forwarding headers.
- Do not upload real LifeCare customer, employee, phone or financial data to preview/CI environments.

## Customer phone key operations

The API uses a JSON keyring injected through `CUSTOMER_PHONE_KEYS_JSON` and an active version set by `CUSTOMER_PHONE_ACTIVE_KEY_VERSION`. Each key must be base64-encoded 32-byte AES-256 material. The production configuration validator refuses startup when the active key is absent or malformed.

The encryption service uses AES-256-GCM with a fresh 12-byte nonce per encryption and authenticated associated data containing the company ID and key version. The database stores nonce+ciphertext and the key version; plaintext is returned only through the authenticated customer API. Audit metadata never contains phone values.

For rotation, inject both the old and new key versions, set the new active version, take and verify a backup, run `python scripts/rotate_customer_phone_keys.py --company-id <UUID>` as a dry run, review the counts, then run with `--apply`. Retain the old key until every row has been re-encrypted and restore/recovery has been tested. Never print, commit or send keys to ChatGPT.


## Canonical reporting facts

When the owner reconciles an accepted import against Tally control row count and total (within ₹0.01), normalized rows are promoted transactionally into `reporting_facts`. The fact key is the invoice/receipt/purchase voucher number, or item code plus snapshot date for inventory. A later accepted import for the same key updates the existing fact rather than double-counting it. The reports API reads only these owner-reconciled facts and remains company-scoped by PostgreSQL RLS.

The overview reports sales invoiced, open receivables, receipts, purchases and the latest dated inventory snapshot. Sales are grouped by invoice date; receivables are derived from the mapped outstanding amount and due date. No forecast targets, reorder thresholds, tax treatment or ledger postings are inferred. These totals remain subject to reconciliation with Tally.


## Staff account lifecycle

Owner/admin account management supports deactivation and reactivation without deleting identity or audit history. Deactivation sets the user and company membership inactive, disables the linked staff profile, revokes active sessions, and records an audit event. The owner can reactivate a staff account; the employee must sign in again. An administrator can manage staff accounts only, and users cannot deactivate their own account. The API requires CSRF validation on provisioning and status changes.
