# LifeCare Office — System Design & Security Baseline

**Status:** Architecture baseline for implementation review. This document is not evidence of a production-secure deployment.
**Date:** 25 December 2026
**Scope:** Internal office system for LifeCare Medical Agency, Madurai. Not a public customer portal or commercial SaaS.

## 1. Goals and non-goals
### Goals
- Give the owner a simple, mobile-friendly business overview.
- Give the administrator/analyst controlled import, reconciliation, reporting and access-management capabilities.
- Give each office staff member an individual account linked to a staff profile.
- Let all authenticated office staff view customer phone numbers for legitimate business follow-up, while restricting financial administration and system controls.
- Keep TallyPrime as the accounting source of truth. BI stores accepted snapshots and operational workflow metadata only.
- Make sensitive reads, exports and writes attributable to an individual user.
### Non-goals
- Public signup, public customer accounts or public-facing SaaS.
- Automatic Tally posting, voucher creation or GST accounting.
- Automatic WhatsApp/SMS sending.
- SSO or shared identity with the separate Field Work app.
- AI agents with permission to alter transactions or send messages.

## 2. Trust boundaries
1. **Browser:** untrusted. UI hiding is convenience, never authorization.
2. **API:** the only trusted application boundary for authentication, role checks, company scope, validation and audit events.
3. **PostgreSQL:** private network only; no public database port. Runtime DB identity has only the permissions required by the service.
4. **File staging:** private, short-lived, size-limited, non-executable storage. Raw Tally files are deleted after accepted normalized data and metadata are verified.
5. **Secrets/KMS:** database credentials, signing keys and contact-encryption keys live outside source control and outside database rows.
6. **External services:** Vercel preview, hosting, monitoring and future messaging providers are separate trust boundaries. No real data is sent until their terms and data flows are reviewed.

## 3. Target architecture
```text
Office users --HTTPS--> React/Vite internal UI --HTTPS + secure session--> FastAPI
                                                                    |
                  +-------------------------------------------------+
                  | Authentication / session lifecycle             |
                  | Authorization (role + company + resource)        |
                  | Validation / rate limits / business services      |
                  | Audit event writer                               |
                  +----------------------+--------------------------+
                                         |
                     +-------------------+-------------------+
                     |                                       |
              private PostgreSQL                     private import staging
                     |
              managed secret store / KMS

TallyPrime --human-reviewed CSV export--> import staging
```
The current Vercel preview is a UI preview, not an authenticated office system. Use synthetic/anonymised data only. Never connect it to production credentials or real customer records.

## 4. Identity and access model
### Roles
- **Owner:** user's father; sole business owner and final business authority. Simple business dashboard and owner approvals.
- **Administrator/analyst/reviewer:** Vishal; manages accounts, imports, validation, reconciliation, reports and technical settings.
- **Staff:** individual account linked to one staff profile; limited operational workspace.
### Permission rules
- No public signup. Accounts are created, activated, disabled and reset through an owner/administrator-controlled process.
- No shared accounts. Every action maps to one human identity.
- Staff can view customer phone numbers for legitimate follow-up. Staff cannot import data, manage users, change roles, access system settings, approve imports or perform owner-only actions.
- Every API endpoint enforces permissions server-side. The frontend only reflects permissions already enforced by the API.
- Every business query is scoped to the authenticated user's company membership. A company ID supplied by the browser is never proof of access.
- A disabled account or revoked membership loses access on the next session validation.
### Session strategy
- Prefer short-lived access credentials and rotating, revocable refresh sessions.
- Store browser credentials in Secure, HttpOnly, SameSite cookies; do not put long-lived tokens in localStorage.
- Persist refresh-session hashes, expiry, rotation/reuse detection and revocation state.
- JWT signature validation alone is insufficient for revocation; validate active user and membership/session state on protected requests.
- Require re-authentication for high-impact actions such as changing roles, bulk exports or rotating secrets.

## 5. Data model boundaries
Proposed entities: companies, users, memberships, staff_profiles, financial_years, imports, import_rows, audit_events, tasks and reminder_drafts.
- Every business record has mandatory company scope, directly or through a mandatory parent relation.
- Use foreign keys, unique constraints and database checks for invariants; do not rely on frontend validation.
- Financial years use explicit dates: 1 April through 31 March. Reporting periods are separate filters.
- Accepted import snapshots are immutable. Corrections create a new import/version with traceability.
- TallyPrime remains the source of truth; never silently overwrite an accepted snapshot.
- Phone numbers are encrypted at rest where supported; keys are stored separately. Do not put phone numbers in logs, telemetry or routine audit payloads.
- Use synthetic/anonymised data in development and CI.

## 6. Import pipeline
1. Authenticated administrator uploads an allowed Tally report type.
2. Enforce request/file-size limits before parsing; validate extension, content signature, encoding and CSV structure.
3. Compute SHA-256 and detect duplicate report/period imports within the company.
4. Parse into private temporary staging; reject malformed or unexpected columns.
5. Produce validation/reconciliation results: row counts, required fields, duplicate rows, debit/credit totals and mapping warnings.
6. Designated reviewer compares totals with TallyPrime and explicitly accepts or rejects.
7. Persist normalized rows, source metadata, hash, validation result and audit event in one controlled acceptance operation.
8. Verify durable commit, then delete original CSV and temporary copies. Rejected raw uploads are deleted after recording the outcome.
9. Never activate an import for analytics before acceptance.

## 7. Security controls
### Application
- HTTPS only in production; exact-origin CORS allowlist; no wildcard origins.
- Argon2id password hashes; never store or log plaintext passwords.
- Short sessions, refresh rotation, revocation and login throttling.
- Strong authorization checks at router/service/query boundaries.
- Strict input schemas, parameterized SQL, output encoding and safe file parsing.
- Server-generated request IDs; never reflect arbitrary client-supplied IDs into logs.
- Security headers and no-store cache policy on API responses.
- Generic client errors; diagnostics must not contain secrets or customer data.
### Infrastructure
- PostgreSQL on a private network with no public port.
- Separate runtime and migration DB identities; least privilege.
- Secrets in managed secret storage; rotate signing and encryption keys.
- Encrypt database storage and backups; test restore, not just backup creation.
- Restrict production access to named maintainers; MFA on source control, hosting and cloud accounts.
- Keep production data out of preview deployments, CI logs, Git history and developer laptops.
### Audit
Record actor ID, company ID, action, resource type/ID, timestamp, request ID and outcome for login attempts, contact-data access where feasible, exports, import lifecycle, role changes, staff profile changes and reminder approvals. Never record raw CSV rows, passwords, tokens, phone numbers or reminder bodies.

## 8. Operational safeguards
- Separate development, preview and production environments and credentials.
- Production deployment requires a protected branch, reviewed pull request, passing CI, database migration review and explicit release step.
- Backups must be encrypted, access-controlled and periodically restore-tested.
- Define retention and deletion periods before loading live records.
- Monitor failed logins, repeated authorization denials, import failures, unusual exports and database readiness.
- Maintain an incident checklist: disable affected account, revoke sessions, preserve security logs, assess exposed data, rotate compromised secrets and notify the owner.

## 9. Implementation sequence and release gates
| Stage | Deliverable | Release gate |
| --- | --- | --- |
| A | Architecture, threat model, secure headers, request correlation and tests | CI passes |
| B | SQLAlchemy models + Alembic migrations for company, user, membership and staff profile | Schema review; migration/rollback tests |
| C | Owner-created accounts, login, session rotation/revocation and password reset | Auth/authorization tests |
| D | Company-scoped services, audit events and least-privilege staff permissions | Negative access tests |
| E | Tally staging, validation, reviewer acceptance and deletion workflow | Reconciliation + failure-recovery tests |
| F | Backup/restore, monitoring, deployment hardening and security review | Owner sign-off; production readiness checklist |

**Do not import real customer or financial data until stages B–F and the production security review are complete.**