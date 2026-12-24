# Proposed persistence model — approval required

**Status: proposal only. No tables or migrations have been created.**

TallyPrime remains the accounting source of truth. The BI application stores imported snapshots and workflow metadata; it must not become a parallel accounting ledger.

## Proposed entities

| Entity | Purpose | Key safeguards |
| --- | --- | --- |
| `companies` | Company/workspace boundary | One Life Care company initially; no cross-company access |
| `users` | Login identities | No public signup; owner-created accounts; password hashes only |
| `memberships` | User-to-company access and role | Company-scoped role assignment |
| `financial_years` | Financial-year boundaries | Explicit start/end dates; never infer from upload timestamp |
| `imports` | Upload metadata and reconciliation status | Source report, file hash, period, uploader, row count, validation status |
| `import_rows` | Normalized source rows | Linked to import; immutable after accepted import; source row reference |
| `audit_events` | Security and business audit trail | Actor, action, entity, timestamp, request ID; avoid logging full sensitive payloads |
| `tasks` | Owner-approved follow-up work | Assignee, due date, status, source reference |
| `reminder_drafts` | Draft customer communications | Draft only; approval state; no auto-send by default |

## Proposed roles to confirm

- **Owner:** user and access management, approve imports and reminders, see all company data.
- **Operations staff:** upload source reports and work assigned follow-ups.
- **Accountant / reviewer:** reconcile imports and view financial summaries.
- **Analyst:** view approved aggregated dashboards; no raw customer exports by default.

The exact role names and permissions need the business owner's approval before implementation.

## Import lifecycle

1. Authenticated user uploads a report for a selected company and financial year.
2. API validates file size, MIME/signature, CSV encoding and allowed report type.
3. API computes a SHA-256 hash and checks for duplicate uploads within the same company/report/period.
4. Rows are parsed into a staging import; the original file is not retained unless explicitly approved.
5. Validation report shows row counts, required columns, debit/credit totals, duplicate rows and mapping warnings.
6. An authorised reviewer compares the report totals with TallyPrime and accepts or rejects the import.
7. Accepted import becomes the selected source snapshot for analytics; previous accepted imports remain traceable.

No background process should silently replace an accepted import.

## Data protection requirements

- Every business table must carry a company scope directly or through a mandatory parent relation.
- Enforce company scope in the API query layer, not only in the frontend.
- Use HTTPS, managed secret storage, encrypted database volumes/backups and least-privilege database credentials.
- Record audit events for login, upload, review, export, role change and reminder approval.
- Avoid storing the raw CSV after normalization unless retention is explicitly approved.
- Define retention, deletion, backup and restore procedures before importing real data.
- Do not log passwords, tokens, raw CSV rows, customer contact details or complete reminder bodies.
- Use synthetic/anonymised data for development and CI.

## Decisions required before migrations

1. Approve or change the entity list.
2. Confirm who needs accounts and the exact role permissions.
3. Confirm whether raw Tally files should be discarded after validation or retained for a defined period.
4. Confirm financial-year and company boundaries.
5. Confirm whether customer phone/email fields are needed for follow-up drafts, or whether drafts remain name-only until a separate approval.
6. Confirm the hosting provider and region before storing live business data.

Only after these decisions are confirmed should SQLAlchemy models, Alembic migrations, upload endpoints and production authentication routes be implemented.
