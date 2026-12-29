# Phase 4 — Authentication and individual staff accounts

**Status updated:** 28 December 2026

This document records the authentication foundation and its current implementation status across the stacked LifeCare PR series. It is not a statement that production deployment is complete.

## Implemented

- Email/password login with Argon2 password verification and a 12-character minimum for new passwords.
- Short-lived signed access tokens bound to user, session, company and membership.
- HttpOnly access and refresh cookies; Secure cookies in production; SameSite=Lax.
- Random refresh tokens stored only as SHA-256 hashes; refresh rotation and session revocation on detected reuse.
- Server-side active user, membership, company and session checks on authenticated requests.
- Database-backed login throttling using HMAC-SHA-256 bucket identifiers derived from email/IP and IP-only scopes. The database stores only 64-character keyed hashes, not raw email addresses or IP addresses. Limits are 5 failed attempts per email/IP bucket and 60 per IP bucket per 15-minute window; blocked requests receive HTTP 429 and Retry-After.
- Global double-submit CSRF enforcement for cookie-authenticated state-changing API requests, in addition to route-level checks on sensitive authentication actions.
- Authenticated identity endpoint and owner/admin-protected account provisioning.
- Administrators can provision and manage staff accounts only; staff provisioning creates a linked staff profile.
- Staff account deactivation/reactivation. Deactivation disables the account, company membership and profile, revokes active sessions and writes an audit event. Self-deactivation and owner-account deactivation are blocked.
- PostgreSQL append-only audit protection: database trigger rejects UPDATE and DELETE on audit events.
- One-time interactive bootstrap script for the first owner account; password entry is hidden and confirmed, and it refuses to run if a user or company already exists.
- Alembic migrations for sessions and later authentication/security foundations.
- Frontend login, session identity, staff account management and logout integration.

## Not implemented / production gates

- Public signup, password reset, email invitations and MFA.
- Independent security review and operational monitoring of login throttling; trusted-proxy/IP handling must be configured correctly if deployed behind a reverse proxy.
- Production secret-manager integration and documented JWT/customer-key rotation and recovery procedures.
- Production database provisioning, least-privilege runtime credentials, TLS/network policy, encrypted backups and a witnessed restore drill.
- The Supabase staging schema is applied through Alembic revision `0011_foreign_key_indexes`; no owner account has been bootstrapped yet. No production migration or production deployment has been performed.
- No real customer data or automatic external messaging is enabled.

## Deployment notes

- Apply migrations only to a disposable development database first, after reviewing generated SQL and confirming backup/restore.
- Run `python scripts/bootstrap_owner.py` interactively only after schema migration. Enter the owner email and display name; the password is prompted privately twice. The script is one-time and refuses to run if any user/company exists.
- Set DATABASE_URL, APP_ENV, explicit HTTPS CORS_ALLOWED_ORIGINS, a random JWT_SECRET_KEY of at least 32 bytes and the versioned AES-256-GCM customer-phone keyring.
- Run the API as a non-owner, non-superuser PostgreSQL role without BYPASSRLS or TRUNCATE privileges.
- Never commit .env files, credentials, refresh tokens, customer data or Tally exports.
- Browser requests must use credentials and copy the readable CSRF cookie to X-CSRF-Token for cookie-authenticated mutations.
