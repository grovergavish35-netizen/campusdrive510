# CampusDrive

A multi-tenant SaaS file vault for college clubs
and departments.

## Technology Stack

- Python 3.11
- FastAPI
- SQLite
- SQLAlchemy
- JWT
- Argon2
- Pytest

## Features

- Shared-schema multi-tenancy
- Stateless JWT authentication
- Role-based access control
- File upload, listing, downloading and deletion
- Tenant storage quotas
- Pluggable object storage
- Persistent login rate limiting

## Plans

| Plan | Storage |
|------|---------|
| Free | 100 MB |
| Pro | 1 GB |

## Architecture

```text
Client
  |
FastAPI REST API
  |
JWT Authentication
  |
TenantRepository
  |
  +---- SQLite Database
  |
  +---- StorageBackend
             |
        LocalDiskBackend
```

## Local Setup

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
$env:CAMPUSDRIVE_JWT_SECRET = python -c "import secrets; print(secrets.token_urlsafe(48))"
python -m uvicorn campusdrive.main:create_app --factory --reload
```

Open http://127.0.0.1:8000/docs

## Testing

```powershell
python -m pytest -v
```

## Development Roadmap

- Stage 1: SaaS foundation
- Stage 2: Versioning and expiring share links
- Stage 3: Comprehensive security tests and documentation