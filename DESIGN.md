# CampusDrive Design Decisions

## Multi-tenancy

A shared database and shared schema reduce
infrastructure costs.

All tenant-owned queries use _Scope.select().
Updates and deletes use tenant-inclusive primary keys.

## Stateless Authentication

JWT contains user_id, tenant_id and role.

No server-side login sessions are maintained.

Trade-off:
Tokens remain valid until expiration.

## Password Security

Passwords are hashed with Argon2id.

Trade-off:
Password hashing requires additional CPU and memory.

## SQLite

SQLite is affordable and easy to configure.

BEGIN IMMEDIATE serializes quota checks and writes.

Trade-off:
SQLite is not designed for distributed write-heavy
deployments across independent hosts.

## Object Storage

StorageBackend defines put, get and delete.

LocalDiskBackend provides immutable object storage.

Object key:
{tenant_id}/{file_id}/v{version}

Trade-off:
Local disks on separate hosts do not share files.

## Cloud Storage Migration

Implement S3Backend using StorageBackend.

put(): Conditional S3 PutObject
get(): S3 GetObject
delete(): S3 DeleteObject

Keep the same object key format.

Inject the new backend into create_app().

Use private buckets and IAM roles.
Separate hosts also require a shared database.

## Quota Enforcement

Free plan: 100,000,000 bytes.
Pro plan: 1,000,000,000 bytes.

Quota checks and metadata updates are transactional.

Uploads exceeding quota return HTTP 413.

## Data Consistency

Database and object storage do not share a transaction.

Failed uploads attempt compensating object deletion.

Crashes may leave inaccessible orphan objects.
Production requires reconciliation and retries.

## API Design

REST resource URLs use /api/v1.

Errors use a consistent JSON response format.

## Rate Limiting

Login counters are persisted in SQLite.

Trade-off:
Tenant-wide throttling may affect legitimate users.

Production requires additional ingress limits.

## Roles and Plans

Admins create tenant users.

Admins and members manage files within their tenant.

Self-selected plans are an MVP feature.
Paid subscription billing is not implemented.

## Upload Handling

Large files are processed using bounded-size chunks.

Multipart parsing may consume temporary disk space.
Production requires request size limits and monitoring.