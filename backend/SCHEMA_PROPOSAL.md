# Proposed persistence model — approval required

**Status: proposal only. No tables or migrations have been created.**

TallyPrime remains the accounting source of truth. The BI application stores imported snapshots and workflow metadata; it must not become a parallel accounting ledger.

## Operating model

Life Care's day-to-day system is designed for three user groups:

1. **Business owner — user's father:** sole business owner and final business authority.
2. **Administrator / analyst / reviewer — Vishal:** system administrator, BI analyst, import reviewer and solution architect.
3. **Office staff:** handles routine operational work through limited, task-focused screens.

There is no regular in-house accountant role. External accountants handle tax and accounting work at year-end. They do not need permanent accounts or routine access to the application. The system should provide approved year-end reports/exports for the owner to share with them when required.

## Proposed entities

| Entity | Purpose | Key safeguards |
| --- | --- | --- |
| `companies` | Company/workspace boundary | One Life Care company initially; no cross-company access |
| `users` | Login identities | No public signup; owner-controlled account creation; password hashes only |
| `memberships` | User-to-company access and role | Company-scoped role assignment; enforce least privilege |
| `financial_years` | Financial-year boundaries | Explicit start/end dates; never infer from upload timestamp |
| `imports` | Upload metadata and reconciliation status | Source report, file hash, period, uploader, row count, validation status |
| `import_rows` | Normalized source rows | Linked to import; immutable after accepted import; source row reference |
| `audit_events` | Security and business audit trail | Actor, action, entity, timestamp, request ID; avoid logging full sensitive payloads |
| `tasks` | Owner-approved follow-up work | Assignee, due date, status, source reference |
| `reminder_drafts` | Draft customer communications | Draft only; approval state; no auto-send by default |

## Proposed roles and access boundaries

### 1. Owner — user's father

- Sole business owner and final business authority.
- Sees an easy-to-use owner dashboard with key business figures, important alerts and clear next actions.
- Can view business-wide summaries, sales, stock concerns, receivables and operational status.
- Approves important business actions such as accepted data snapshots and customer reminders.
- Does not need to navigate technical settings, raw data tables or complex analytics by default.
- Owner experience should prioritize plain language, readable figures, minimal clicks and mobile-friendly layouts.

### 2. Administrator / analyst / reviewer — Vishal

- Full application administration and configuration.
- Manages staff access and permissions, imports, validation and reconciliation.
- Builds and analyses dashboards, reports and business insights.
- Reviews imported data against TallyPrime and prepares decision-ready summaries.
- Maintains the technical architecture and security controls.
- Administrative access does not change the father's status as sole business owner.

### 3. Office staff

- Access only the operational screens and records needed for assigned work.
- Can perform approved routine tasks, update task status and submit source reports where permitted.
- Cannot manage users, change permissions, alter system settings, approve their own sensitive actions or access unrestricted analytics/exports.
- Keep screens simple and focused on the staff member's daily workflow.

### External year-end accountant

- Not a regular application role and no standing account is proposed.
- Receives only owner-approved year-end reports or exports through a controlled handoff.
- No direct access to live customer or operational data by default.
- Any future temporary access would require a separate explicit decision and time limit.

The exact staff permissions and whether each staff member needs an individual login remain to be confirmed before implementation. Avoid shared credentials if individual accountability is required.

## Owner dashboard experience

The owner's default page should answer, in plain language:

1. How is the business doing?
2. What are the sales figures for the selected period?
3. Which stock items need attention?
4. Which customer balances need follow-up?
5. What important issue or action needs the owner's attention?

Keep advanced analytics, raw imports, technical settings and detailed reconciliation tools in the administrator workspace rather than the owner's default view. Do not overwhelm the owner with charts that do not support a decision.

## Import lifecycle

1. Authenticated user uploads a report for a selected company and financial year.
2. API validates file size, MIME/signature, CSV encoding and allowed report type.
3. API computes a SHA-256 hash and checks for duplicate uploads within the same company/report/period.
4. Rows are parsed into a staging import; the original file is not retained unless explicitly approved.
5. Validation report shows row counts, required columns, debit/credit totals, duplicate rows and mapping warnings.
6. Vishal, acting as the designated reviewer, compares report totals with TallyPrime and accepts or rejects the import. Owner approval can be required for selected high-impact workflows.
7. Accepted import becomes the selected source snapshot for analytics; previous accepted imports remain traceable.

No background process should silently replace an accepted import. Staff must not approve their own imports unless that permission is explicitly granted later.

## Data protection requirements

- Every business table must carry a company scope directly or through a mandatory parent relation.
- Enforce company scope in the API query layer, not only in the frontend.
- Use HTTPS, managed secret storage, encrypted database volumes/backups and least-privilege database credentials.
- Record audit events for login, upload, review, export, role change and reminder approval.
- Avoid storing the raw CSV after normalization unless retention is explicitly approved.
- Define retention, deletion, backup and restore procedures before importing real data.
- Do not log passwords, tokens, raw CSV rows, customer contact details or complete reminder bodies.
- Use synthetic/anonymised data for development and CI.
- Year-end exports for the external accountant must be explicitly generated/approved and logged.

## Decisions required before migrations

1. Approve or change the entity list and revised three-group access model.
2. Confirm whether each office staff member needs an individual login and the exact routine permissions.
3. Confirm whether raw Tally files should be discarded after validation or retained for a defined period.
4. Confirm financial-year and company boundaries.
5. Confirm whether customer phone/email fields are needed for follow-up drafts, or whether drafts remain name-only until a separate approval.
6. Confirm which year-end reports/exports the external accountant needs.
7. Confirm the hosting provider and region before storing live business data.

Only after these decisions are confirmed should SQLAlchemy models, Alembic migrations, upload endpoints and production authentication routes be implemented.
