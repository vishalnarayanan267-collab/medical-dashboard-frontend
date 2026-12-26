# Phase 4 — Authentication and individual staff accounts

## Implemented in this branch
- Email/password login against existing user records.
- Argon2 password verification and a 12-character minimum for provisioned passwords.
- Short-lived signed access tokens bound to user, session, company and membership.
- HttpOnly access and refresh cookies; Secure cookies in production; SameSite=Lax.
- CSRF double-submit validation for refresh and logout.
- Random refresh tokens stored only as SHA-256 hashes; refresh rotation and session revocation on detected reuse.
- Server-side active user, membership, company and session checks on authenticated requests.
- Authenticated identity endpoint and owner/admin-protected account provisioning.
- Administrators can provision staff only; staff provisioning creates a linked staff profile.
- One-time bootstrap script for the first owner account; it refuses to run if a user or company already exists.
- Alembic migration 0002 for revocable sessions.

## Not implemented / production gates
- No public signup, password reset, email invitations or MFA.
- No robust distributed login rate limiting or account lockout.
- No phone-number encryption/decryption service or managed key integration.
- No complete audit-event enforcement.
- No frontend login integration in this commit.
- No live database provisioned and no migration applied.
- No production deployment, real customer data, or automatic external messaging.

## Deployment notes
- Apply migrations only to a disposable development database first, after reviewing generated SQL.
- Run the owner bootstrap script only after migration on a fresh database, using one-time environment variables; remove them immediately afterward.
- Set DATABASE_URL, APP_ENV, explicit HTTPS CORS_ALLOWED_ORIGINS and a random JWT_SECRET_KEY of at least 32 bytes.
- Never commit .env files, credentials, refresh tokens, customer data or Tally exports.
- Frontend must send credentials with requests and copy the readable CSRF cookie to X-CSRF-Token for refresh/logout.
