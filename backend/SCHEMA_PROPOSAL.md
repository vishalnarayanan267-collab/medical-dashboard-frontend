# Proposed persistence model — approval required

**Status (Phase 4 branch): initial schema plus authentication/session implementation committed for review. Migrations 0001 and 0002 are not applied to any database.**

TallyPrime remains the accounting source of truth. The BI application stores imported snapshots and workflow metadata; it must not become a parallel accounting ledger.

## Operating model

Life Care's day-to-day system is designed for three user groups:

1. **Business owner — user's father:** sole business owner and final business authority.
2. **Administrator / analyst / reviewer — Vishal:** system administrator, BI analyst, import reviewer and solution architect.
3. **Office staff:** operational contributors with individual BI accounts linked to staff profiles. No shared accounts.

There is no regular in-house accountant role. External accountants handle tax and accounting work at year-end. They do not need permanent accounts or routine access to the application. The system should provide approved year-end reports/exports for the owner to share with them when required.

## Implemented initial entities (migration 0001)

| Entity | Purpose | Key safeguards |
| --- | --- | --- |
| `companies` | Company/workspace boundary | One Life Care company initially; no cross-company access |
| `users` | Login identities | No public signup; owner-controlled account creation; password hashes only |
| `memberships` | User-to-company access and role | Company-scoped role assignment; enforce least privilege |
| `staff_profiles` | Staff directory and contribution attribution | No login credentials; active/inactive status; profile changes audited |
| `financial_years` | Financial-year boundaries | Explicit start/end dates; never infer from upload timestamp |
| `imports` | Upload metadata and reconciliation status | Source report, file hash, period, uploader, row count, validation status |
| `import_rows` | Normalized source rows | Linked to import; immutable after accepted import; source row reference |
| `audit_events` | Security and business audit trail | Actor, action, entity, timestamp, request ID; avoid logging full sensitive payloads |
| `tasks` | Owner-approved follow-up work | Assignee may be a staff profile; due date, status, source reference |
| `reminder_drafts` | Draft customer communications | Draft only; approval state; no auto-send by default; restricted contact data |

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
- Manages staff profiles and permissions, imports, validation and reconciliation.
- Builds and analyses dashboards, reports and business insights.
- Reviews imported data against TallyPrime and prepares decision-ready summaries.
- Maintains the technical architecture and security controls.
- Administrative access does not change the father's status as sole business owner.

### 3. Office staff — individual BI accounts linked to profiles

- Each staff member has a profile showing name, designation, responsibilities, assigned work and recorded contributions.
- Each staff member authenticates with an individual account linked to their staff profile. Profiles describe work; memberships and permissions grant access.
- You or another authorised logged-in user records/attributes tasks and achievements to the relevant profile.
- Start with manual attribution inside LifeCare BI. This is the simplest, least coupled and easiest-to-test approach.
- Do not assume automatic integration with the separate Field Work application. A later integration can be considered after its data/API and identity mapping are reviewed.
- Contribution metrics must be based on recorded work, not invented estimates. Provide correction history for attribution changes.
- Existing Field Work app logins remain separate and unchanged.

### External year-end accountant

- Not a regular application role and no standing account is proposed.
- Receives only owner-approved year-end reports or exports through a controlled handoff.
- No direct access to live customer or operational data by default.
- Any future temporary access would require a separate explicit decision and time limit.

## Owner dashboard experience

The owner's default page should answer, in plain language:

1. How is the business doing?
2. What are the sales figures for the selected period?
3. Which stock items need attention?
4. Which customer balances need follow-up?
5. What important issue or action needs the owner's attention?

Keep advanced analytics, raw imports, technical settings and detailed reconciliation tools in the administrator workspace rather than the owner's default view. Do not overwhelm the owner with charts that do not support a decision.

## Customer contact data and reminders

- Store customer phone numbers for legitimate business follow-up reminders.
- **User decision (25 December 2026): all office staff should be able to view customer phone numbers.**
- **Implementation choice (25 December 2026): use individual, simple LifeCare BI staff accounts** rather than building an integration with the separate Field Work app. This is the smallest self-contained implementation that gives each person an auditable identity and allows access to be revoked independently.
- Keep staff profiles as the contribution directory and link each profile to its login identity. No shared staff account. Keep the Field Work app and its existing login unchanged; do not build SSO or cross-app integration in this phase.
- Staff accounts should expose only the staff workspace and customer contact details needed for follow-up; no imports, financial administration, system settings or owner-only approvals.
- Apply least-privilege access to other customer data and actions even where phone-number visibility is granted to all staff.
- Protect phone numbers in transit and at rest; use application-level encryption where supported, with encryption keys stored separately from the database.
- Do not include phone numbers in logs, analytics exports or routine audit payloads.
- Keep reminders as drafts; no automatic WhatsApp/SMS sending.
- Record draft creation, edits, approval, phone-number access where feasible, and export/action events.

## Financial-year handling

- **User decision (25 December 2026): use the Indian April–March financial year.** Each financial year runs from 1 April through 31 March.
- Store explicit start and end dates for each financial year; do not infer the year from an upload timestamp. Allow custom reporting periods without changing the underlying financial-year boundary.

## Import lifecycle and original CSV retention

1. Authenticated user uploads a report for a selected company and financial year.
2. API validates file size, MIME/signature, CSV encoding and allowed report type.
3. API computes a SHA-256 hash and checks for duplicate uploads within the same company/report/period.
4. Rows are parsed into a staging import held temporarily for validation.
5. Validation report shows row counts, required columns, debit/credit totals, duplicate rows and mapping warnings.
6. Vishal, acting as the designated reviewer, compares report totals with TallyPrime and accepts or rejects the import.
7. After successful acceptance and verification that normalized records and validation metadata have been committed, delete the original uploaded CSV and temporary copies.
8. For rejected/invalid uploads, delete temporary raw files after the validation outcome is recorded.
9. Accepted import becomes the selected source snapshot for analytics; previous accepted imports remain traceable.

**Retention decision:** discard the original uploaded Tally CSV after successful acceptance. Keep normalized records, import metadata, SHA-256 hash, validation/reconciliation results, and audit history. TallyPrime remains the source of truth; if reprocessing is required, export the report again from TallyPrime. No background process should silently replace an accepted import.

## Data protection requirements

- Every business table must carry a company scope directly or through a mandatory parent relation.
- Enforce company scope in the API query layer, not only in the frontend.
- Use HTTPS, managed secret storage, encrypted database volumes/backups and least-privilege database credentials.
- Record audit events for login, upload, review, export, role change, staff profile changes and reminder approval.
- Define retention, deletion, backup and restore procedures before importing real data.
- Do not log passwords, tokens, raw CSV rows, customer contact details or complete reminder bodies.
- Use synthetic/anonymised data for development and CI.
- Year-end exports for the external accountant must be explicitly generated/approved and logged.

## Decisions recorded from user direction

1. Staff profiles remain the contribution directory; after the 25 December 2026 decision, each staff member will also have a simple individual BI login so all-staff phone visibility can be authenticated and audited. Field Work app login remains separate.
2. Begin with manual staff contribution attribution inside LifeCare BI. Keep the separate Field Work app login as-is; defer integration unless separately approved.
3. All office staff should be able to view customer phone numbers. The authentication and audit mechanism is an implementation dependency because staff currently have profiles, not BI accounts.
4. Use the Indian April–March financial year (1 April–31 March).
5. Discard original Tally CSV uploads after successful acceptance; retain normalized data and import/audit metadata.
6. Hosting provider remains undecided; compare student offers, free tiers and recurring production costs before selection.

## Remaining decisions required before production data

1. Implement login, account provisioning, session revocation and server-side staff-only permissions; the schema is present but these controls are not.
2. Define the year-end reports/exports required by the external accountant.
3. Select the hosting provider and region after reviewing student eligibility, production-use terms, and recurring costs.
4. Define backup, restore and retention periods for normalized records and customer contact data.

The initial SQLAlchemy models and Alembic migration 0001 are committed on `feature/lifecare-security-foundation`. The migration has not been applied to any database. It defines the initial company, identity, staff, customer, financial-year, import, audit, task and reminder tables. Login, provisioning, authorization, audit enforcement, phone encryption/decryption, hosting, backup/restore retention and production operations remain incomplete. Do not load live data until these controls are implemented and reviewed.


## Phase 4 authentication implementation (review branch)

The authentication implementation is on the separate branch feature/lifecare-authentication, based on the security-foundation branch. It includes login, short-lived access tokens, hashed rotating refresh tokens, revocable server-side sessions, CSRF checks for refresh/logout, current-identity lookup, role-gated account provisioning and a one-time first-owner bootstrap script.

This is a review-stage foundation, not a production security sign-off. Distributed rate limiting, MFA, password reset/invitations, full audit-event enforcement, customer-phone encryption/key management, frontend login integration, backup/restore and production deployment remain outstanding. Do not load live customer or Tally data. The Field Work application remains separate.
