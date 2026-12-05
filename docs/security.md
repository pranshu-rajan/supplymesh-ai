# Security Architecture & Controls

## 1. Authentication (First-Party JWT + Argon2 on Neon)
- **Password Storage**: Salted Argon2id hashing (`pwdlib[argon2]`); plaintext passwords are never logged or returned.
- **JWT Verification**: Signed with `JWT_SECRET_KEY` (HS256, minimum 32 random bytes in production). Every verification checks signature, `exp`, `iss` (`SUPPLYMESH_AUTH_ISSUER`), `aud` (`supplymesh-api`), and token type (`access` vs `refresh`).
- **Refresh Tokens**: Stored as SHA-256 hashes in Neon `refresh_tokens` with rotation on use and explicit revocation on logout.
- **Demo Mode**: `POST /api/v1/auth/demo` issues a scoped `demo_viewer` token pinned strictly to the `demo-org` organization.

## 2. Multi-Tenancy & RBAC Matrix
Users can never self-assign elevated roles. Organization creators receive `administrator` only on the newly created organization.

| Capability | Admin | SC Manager | WH Manager | Logistics Mgr | Data Analyst | Demo Viewer |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Org Settings & Members | RW | - | - | - | - | - |
| Audit Logs | R | - | - | - | - | - |
| Products & Warehouses | RW | R | R | R | R | R (demo) |
| Inventory & Movements | RW | R | RW | R | R | R (demo) |
| Suppliers & Purchase Orders | RW | RW | R | R | R | R (demo) |
| Customer Orders | RW | RW | R (pack/ship) | R | R | R (demo) |
| Shipments & Route Optimizer | RW | R | R | RW | R | R (demo) |
| ML Predict & Simulations | RW | RW | R | RW | RW | R (demo) |
| Approve Recommendations | RW | RW | - | - | - | - |
| Reports & Exports | RW | R | R | R | R | R (demo) |

## 3. Data & API Hardening
- **Tenant Isolation**: All repository methods require `organization_id: UUID` and filter explicitly; foreign-key references across different organizations raise `403`/`404` before persistence.
- **SQL Injection Prevention**: Exclusive use of SQLAlchemy 2.x parameterized queries; dynamic sorting uses explicit column whitelists.
- **CSV Upload & Export Hardening**: Strict MIME/size limits (`5 MB`), row caps, Pydantic schema validation per row, and formula-injection neutralization (`=`, `+`, `-`, `@` prefixed with `'`) on all exported CSV cells.
- **ML Artifact Safety**: Only pre-packaged, SHA-256 verified internal `.joblib` files in `MODEL_ARTIFACT_DIR` are loaded. User-uploaded serialized objects are never deserialized.
- **HTTP Security Headers & CORS**: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, strict `CORS_ORIGINS` allowlist, and rate limiting on expensive prediction/optimization/simulation routes.
