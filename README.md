# CampusDrive

A multi-tenant SaaS file vault designed for college
clubs, student organizations and academic departments.

CampusDrive provides secure tenant-isolated file
management, immutable version history, storage quotas
and expiring share links.

## Technology Stack

- Python 3.11
- FastAPI
- SQLAlchemy 2
- SQLite
- JWT
- Argon2id
- HMAC-SHA256
- Pytest
- Git and GitHub

## Problem Statement

College clubs and departments frequently manage
documents across disconnected storage systems.

This can lead to:

- Accidental file overwrites
- Uncontrolled document access
- Missing version history
- Poor storage management
- Difficult document recovery

CampusDrive addresses these problems through
a centralized, tenant-isolated file vault.

## Features

### Multi-tenancy

- Shared database and shared schema
- Mandatory tenant_id on tenant-owned records
- Centralized tenant filtering
- Cross-tenant access rejection

### Authentication and Authorization

- Stateless JWT authentication
- Argon2id password hashing
- Admin and member roles
- Persistent login rate limiting

### File Management

- Upload files
- List files
- Download files
- Delete files
- Immutable file versions
- Historical version downloads
- Restore previous versions

### Storage Management

- Transactional quota enforcement
- Historical versions count toward usage
- Pluggable storage abstraction
- Local disk storage implementation
- S3-compatible architectural extension point

### Secure Share Links

- HMAC-SHA256 signed tokens
- Configurable expiration
- Version-specific links
- Persistent revocation
- Same-tenant authentication requirement

## Subscription Plans

| Plan | Storage Quota |
|------|---------------|
| Free | 100 MB |
| Pro | 1 GB |

Quotas use decimal byte units.

Plan selection simulates SaaS subscription tiers.
Payment and billing processing are not implemented.

## System Architecture

```text
+------------------------------+
|        API Client            |
| Swagger / Future Frontend     |
+--------------+---------------+
               |
               v
+------------------------------+
|      FastAPI REST API        |
|          /api/v1             |
+--------------+---------------+
               |
               v
+------------------------------+
|      JWT Authentication      |
|  user_id, tenant_id, role    |
+--------------+---------------+
               |
        +------+------+
        |             |
        v             v
+-------------+  +----------------+
| Tenant      |  | Share          |
| Repository  |  | Repository     |
|             |  |                |
| Files       |  | HMAC tokens    |
| Versions    |  | Expiration     |
| Quotas      |  | Revocation     |
+------+------+  +-------+--------+
       |                 |
       +--------+--------+
                |
                v
+------------------------------+
|      Tenant Scope Layer      |
|        _Scope.select()       |
+--------------+---------------+
               |
               v
+------------------------------+
|       SQLite Database        |
|                              |
| tenants                      |
| users                        |
| files                        |
| file_versions                |
| login_limits                 |
| revoked_links                |
+------------------------------+

       File content operations
                  |
                  v
+------------------------------+
|        StorageBackend        |
|     put / get / delete       |
+--------------+---------------+
               |
               v
+------------------------------+
|       LocalDiskBackend       |
|                              |
| tenant_id/file_id/v{version}  |
+------------------------------+

Future implementation:
StorageBackend -> AWS S3 Backend
```

## SaaS and Cloud Computing Concept Mapping

| Concept | File | Function or Class |
|---------|------|-------------------|
| SaaS subscription plans | campusdrive/models.py | Plan.quota_bytes |
| Tenant provisioning | campusdrive/repository.py | TenantDirectory.register() |
| Shared-schema multi-tenancy | campusdrive/models.py | User, FileRecord, FileVersion |
| Centralized tenant isolation | campusdrive/repository.py | _Scope.select() |
| Tenant resource authorization | campusdrive/repository.py | _Scope.file(), _Scope.version() |
| Stateless authentication | campusdrive/security.py | issue_token(), decode_token() |
| Role-based access control | campusdrive/main.py | create_app().admin() |
| Password security | campusdrive/security.py | hash_password(), verify_password() |
| REST architecture | campusdrive/main.py | create_app() |
| Object storage abstraction | campusdrive/storage.py | StorageBackend |
| Local object storage | campusdrive/storage.py | LocalDiskBackend.put(), get(), delete() |
| Cloud storage object keys | campusdrive/storage.py | object_key() |
| Storage quota enforcement | campusdrive/repository.py | TenantRepository._check_quota() |
| Transaction management | campusdrive/repository.py | write_transaction() |
| File versioning | campusdrive/repository.py | TenantRepository.upload_version() |
| Version restoration | campusdrive/repository.py | TenantRepository.restore_version() |
| HMAC token signing | campusdrive/share_tokens.py | issue_share_token() |
| Stateless signature validation | campusdrive/share_tokens.py | verify_share_token() |
| Share link expiration | campusdrive/share_tokens.py | verify_share_token() |
| Persistent share revocation | campusdrive/share_repository.py | ShareRepository.revoke() |
| Share redemption | campusdrive/share_repository.py | ShareRepository.redeem() |
| Rate limiting | campusdrive/repository.py | TenantRepository.login_user() |
| Database migration | campusdrive/repository.py | backfill_versions() |

## Database Schema

| Table | Responsibility |
|-------|----------------|
| tenants | Tenant information, plan and used storage |
| users | Tenant-owned users and roles |
| files | Current file metadata |
| file_versions | Immutable version metadata |
| login_limits | Persistent login rate counters |
| revoked_links | Revoked share link identifiers |

The tenants table is the only table without a
tenant_id column.

## Object Storage Structure

```text
data/
├── campusdrive.db
└── objects/
    └── tenant_uuid/
        └── file_uuid/
            ├── v1
            ├── v2
            └── v3
```

Uploading an existing filename creates a new
version under the original file ID.

## REST API Reference

All endpoints use the /api/v1 prefix.

| Method | Endpoint | Purpose |
|--------|----------|---------|
| POST | /tenants | Register tenant |
| POST | /auth/token | Authenticate user |
| GET | /tenants/me | View tenant and quota |
| POST | /users | Create tenant user |
| POST | /files | Upload or create version |
| GET | /files | List tenant files |
| GET | /files/{file_id} | File metadata |
| GET | /files/{file_id}/content | Download latest version |
| DELETE | /files/{file_id} | Delete file and versions |
| GET | /files/{file_id}/versions | List version history |
| GET | /files/{file_id}/versions/{version}/content | Download specific version |
| POST | /files/{file_id}/versions/{version}/restore | Restore version |
| POST | /files/{file_id}/versions/{version}/share-links | Create share link |
| GET | /share-links/{token}/content | Redeem share link |
| DELETE | /share-links/{token} | Revoke share link |

## HTTP Status Codes

| Status | Meaning |
|--------|---------|
| 200 | Request successful |
| 201 | Resource created |
| 204 | Resource deleted or revoked |
| 401 | Invalid or missing authentication |
| 403 | Insufficient permissions |
| 404 | Resource not found |
| 409 | Tenant or user conflict |
| 410 | Share link expired or revoked |
| 413 | Storage quota exceeded |
| 422 | Request validation failed |
| 429 | Login rate limit exceeded |
| 503 | Storage unavailable |

Example JSON error:

```json
{
  "error": {
    "code": "quota_exceeded",
    "message": "Upload exceeds tenant storage quota"
  }
}
```

## Installation

### Clone repository

```powershell
git clone https://github.com/grovergavish35-netizen/campusdrive510.git

cd campusdrive510
```

### Create Python environment

```powershell
py -3.11 -m venv .venv

.\.venv\Scripts\Activate.ps1
```

### Install dependencies

```powershell
pip install -r requirements-dev.txt
```

### Configure JWT secret

```powershell
$env:CAMPUSDRIVE_JWT_SECRET = python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Use a persistent, securely managed secret when
tokens must survive application restarts.

### Start server

```powershell
python -m uvicorn campusdrive.main:create_app --factory --reload --no-access-log
```

Open the Swagger documentation:

http://127.0.0.1:8000/docs

## Example Workflow

### Register tenant

POST /api/v1/tenants

```json
{
  "slug": "hacknova",
  "name": "Hacknova Coding Club",
  "plan": "free",
  "admin": {
    "email": "admin@example.com",
    "password": "DemoPassword123"
  }
}
```

These credentials are for demonstration only.

### Login

POST /api/v1/auth/token

```json
{
  "tenant_slug": "hacknova",
  "email": "admin@example.com",
  "password": "DemoPassword123"
}
```

Copy the access token and use the Swagger
Authorize button.

Authenticated API requests use:

Authorization: Bearer YOUR_TOKEN

### Upload and version files

Upload report.pdf using POST /api/v1/files.

Upload the same filename again to create version 2.

Use the version history endpoint to view both versions.

### Restore a version

POST /api/v1/files/{file_id}/versions/1/restore

Restoration creates a new version containing the
selected historical content.

### Create share link

POST /api/v1/files/{file_id}/versions/1/share-links

```json
{
  "expires_in": 3600
}
```

The link is valid for one hour and references
version 1 specifically.

A valid JWT from the issuing tenant is required
when redeeming the link.

### Revoke share link

DELETE /api/v1/share-links/{token}

Subsequent redemption returns HTTP 410 while
the share token remains validly signed.

## Automated Testing

Run the complete test suite:

```powershell
python -m pytest -v
```

Test coverage includes:

- File lifecycle
- Tenant isolation
- Admin and member permissions
- Password and JWT security
- Concurrent uploads
- Quota enforcement
- Immutable file versions
- Historical downloads
- Version restoration
- Expired share links
- Tampered share tokens
- Persistent link revocation
- Cross-instance persistence
- Legacy database migration
- Invalid inputs

## Security Model

Tenant context originates from verified JWT claims.

Protected routes receive tenant-scoped repositories
rather than raw SQLAlchemy sessions.

Share tokens are signed using HMAC-SHA256.

Cross-tenant resource access returns HTTP 404.

Revocation records are persisted in the database.

## Production Limitations

CampusDrive is a functional SaaS backend prototype.

Production deployment would additionally require:

- A shared production database
- Cloud object storage
- HTTPS
- Institutional account verification
- Paid subscription billing
- Malware scanning
- Backups and monitoring
- Versioned database migrations
- Ingress request size and rate limits
- Storage reconciliation
- Secure token and log handling

See DESIGN.md for architecture trade-offs.

## Future Roadmap

- React dashboard
- AWS S3 integration
- PostgreSQL migration
- Storage analytics
- Usage reports
- Tenant invitations
- Search and pagination
- Audit logs

## Author

Gavish Grover

B.Tech Computer Science and Engineering

GitHub:
https://github.com/grovergavish35-netizen