# AeroTrace — Security (Phases 0 and 1)

> For the current pilot see [engineering workflows and contracts](ENGINEERING.md#api-reference) and [verified results](STATUS.md). The foundation notes below document earlier scope.

## Authentication & authorization

- **OAuth2/OIDC**: identity service issues RS256 access tokens; optional rotating opaque refresh tokens
  (hashed at rest, rotation on use, reuse rejected); `client_credentials` for service clients.
- **Zero-trust validation**: the gateway validates via JWKS; each service validates against the public
  key. Internal network is never assumed trusted.
- **RBAC**: roles `ADMIN, ENGINEER, TEST_ENGINEER, PILOT, PRODUCTION, QUALITY, MANAGER, ANALYST, VIEWER`.
  Permissions are derived from roles (ADR-0016) and expanded into the token `permissions` claim.
  The gateway enforces a coarse per-route permission; services enforce fine-grained dependencies
  (defence in depth). `ADMIN` holds `*`.

## Transport & headers (gateway)

Security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Content-Security-
Policy`), strict CORS allow-list, request-size limit (`REQUEST_MAX_BYTES`), and a Redis rate limit
(120 req/min per identity; `429` + `Retry-After`). Rate limiting fails open on Redis outage (logged).

The local Compose ports bind to loopback. Browser reload uses the rotating refresh token
without requiring a valid access token. A row lock serializes competing refreshes.
The browser keeps access tokens in memory and refresh tokens in localStorage.
The local database role has access to all four databases.

## Secrets

- No secrets in Git. `.env` is git-ignored; `secrets/` (dev RSA keys) is git-ignored.
- `.env.example` holds only local development defaults; replace before any shared deployment.

## Data & logging

- Structured JSON logs carry `request_id, trace_id, correlation_id, user_id, duration_ms`; tokens,
  passwords and secrets are never logged.
- Audit trail is append-only to application users; events are validated against the registry before use.

## Uploads (later phases)

Uploaded files are untrusted: size/extension/MIME/magic-byte checks, SHA-256 checksum, quarantine,
parser isolation, no execution path (Phase 3).

## Security scanning (Phase 0)

`bandit`, `pip-audit`, `ruff` (S rules), `npm audit` run in CI and locally. Phase 0 has no
critical/high findings; reviewed Low bandit findings are documented as `skips` in `pyproject.toml`.

## Out of scope for Phase 0

MFA, federation, per-IP limiting, mTLS between services, KMS/HSM key management, tamper-evident audit
hash chain — all Phase 10 hardening items.