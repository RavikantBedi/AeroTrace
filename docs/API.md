# AeroTrace — API

> For the current pilot see [engineering workflows and contracts](ENGINEERING.md#api-reference) and [verified results](STATUS.md). The foundation notes below document earlier scope.

> Phase 0 and 1 public API, served by the gateway at `http://localhost:8000`. Versioned under `/api/v1`;
> OpenAPI at `/api/v1/openapi.json`.

## Authentication

`POST /oauth2/token` (form-encoded) supports:

| grant_type | inputs | result |
|---|---|---|
| `password` | `username`, `password` | access + rotating refresh token |
| `refresh_token` | `refresh_token` | new access + rotated refresh token (old one revoked) |
| `client_credentials` | `client_id`, `client_secret` | access token (service client) |

Access tokens are RS256 JWTs carrying `sub, iss, aud, exp, iat, jti, roles, permissions, email`.
Discovery: `GET /.well-known/openid-configuration`; keys: `GET /.well-known/jwks.json`.

The gateway validates tokens against the JWKS; services validate against the public key. Every
protected route requires `Authorization: Bearer <access_token>`.

## Error envelope

Every non-2xx response is `{"error":{"code","message","request_id"}}`. `request_id` is also returned in
`x-request-id` for correlation with logs.

## Endpoints

| Method | Path | Auth | Notes |
|---|---|---|---|
| POST | `/oauth2/token` | anonymous | token endpoint |
| GET | `/.well-known/jwks.json` | anonymous | signing keys |
| GET | `/.well-known/openid-configuration` | anonymous | OIDC discovery |
| POST | `/api/v1/auth/login` | anonymous | JSON `{email,password}` |
| POST | `/api/v1/auth/refresh` | rotating refresh token only | JSON `{refresh_token}` |
| POST | `/api/v1/auth/logout` | bearer | revokes refresh token (204) |
| GET | `/api/v1/auth/me` | bearer | current claims |
| POST | `/api/v1/auth/change-password` | bearer | (204) |
| GET | `/api/v1/users` | `identity:admin` | paginated |
| POST | `/api/v1/users` | `identity:admin` | create user |
| GET | `/api/v1/roles` | authenticated | role/permission reference |
| GET | `/api/v1/vehicles` | `vehicle:read` | `limit,offset,status,search` |
| POST | `/api/v1/vehicles` | `vehicle:write` | create |
| GET | `/api/v1/vehicles/{id}` | `vehicle:read` | detail |
| PATCH | `/api/v1/vehicles/{id}` | `vehicle:write` | partial update |
| DELETE | `/api/v1/vehicles/{id}` | `vehicle:write` | delete (204) |
| GET | `/api/v1/audit/events` | `audit:read` | `limit,offset,event_type` |
| GET/POST | `/api/v1/suppliers` | `supplier:read`/`supplier:write` | list / create supplier |
| GET/POST | `/api/v1/part-numbers` | `part:read`/`part:write` | list / create part number |
| POST | `/api/v1/lots` | `part:write` | create lot |
| GET/POST | `/api/v1/parts` | `part:read`/`part:write` | list (`limit,offset,search`) / create serialized part |
| GET | `/api/v1/parts/{id}` | `part:read` | part detail |
| GET/POST | `/api/v1/boms` | `bom:read`/`bom:write` | list / create BOM revision |
| GET | `/api/v1/boms/{id}` | `bom:read` | revision + lines |
| POST | `/api/v1/boms/{id}/lines` | `bom:write` | DRAFT only, quantity 1-10000, no direct self-reference |
| POST | `/api/v1/boms/{id}/validate` | `bom:read` | structural validation `{valid,line_count,errors}` |
| POST | `/api/v1/boms/{id}/release` | `bom:write` | validate + release (immutable) |
| POST | `/api/v1/inventory/install` | `part:write` | install part on a vehicle |
| POST | `/api/v1/inventory/remove` | `part:write` | remove an installed part |
| GET | `/api/v1/inventory/vehicles/{id}/parts` | `part:read` | vehicle→parts (`include_history`) |
| GET | `/api/v1/parts/{id}/vehicles` | `part:read` | part→vehicles (full history) |
| GET | `/api/v1/inventory/parts/{id}/genealogy` | `part:read` | full install history |
| POST | `/api/v1/vehicles/{id}/configurations` | `vehicle:write` | create configuration revision |
| GET | `/api/v1/vehicles/{id}/configurations` | `vehicle:read` | revision history |
| GET/PATCH | `/api/v1/configurations/{id}` | `vehicle:read`/`vehicle:write` | detail / edit DRAFT only, explicit null clears the BOM reference |
| POST | `/api/v1/configurations/{id}/snapshot` | `vehicle:write` | freeze → immutable hashed snapshot |
| GET | `/api/v1/vehicles/{id}/configuration-snapshots` | `vehicle:read` | snapshot history |
| GET | `/api/v1/configuration-snapshots/{id}` | `vehicle:read` | snapshot detail |
| GET | `/api/v1/system/health` | anonymous | service fan-out |
| GET | `/api/v1/system/info` | anonymous | environment metadata |
| GET | `/healthz`, `/readyz`, `/metrics` | — | ops (not versioned) |

## Versioning & pagination

Public surface is `/api/v1`. Paginated responses are `{items,total,limit,offset}`; `limit` is capped at
100. Failure codes include `UNAUTHORIZED, FORBIDDEN, NOT_FOUND, VALIDATION_ERROR, RATE_LIMITED,
UPSTREAM_UNAVAILABLE, INTERNAL`.