# CampusDrive — Architecture and Design Decisions

## 1. Multi-tenancy

CampusDrive uses a shared database and shared schema.

Every tenant-owned table includes tenant_id.

Centralized tenant filtering is implemented through
_Scope.select() in repository.py.

Composite primary and foreign keys help prevent
cross-tenant associations.

Trade-off:
Shared infrastructure reduces cost but requires
strict tenant isolation at the application layer.

## 2. Stateless Authentication

JWT contains user_id, tenant_id and role.

No server-side login sessions are maintained.

Passwords are hashed with Argon2id.

Trade-off:
JWTs remain valid until expiration.
Immediate authentication token revocation is not
implemented.

## 3. Database

SQLite is used for affordable local development.

BEGIN IMMEDIATE serializes quota checks and writes.

Trade-off:
SQLite serializes writes and is unsuitable for
independent distributed database instances.

Production deployments require a shared
transactional database.

## 4. Object Storage

StorageBackend defines put, get and delete.

LocalDiskBackend implements immutable file storage.

Object key format:
{tenant_id}/{file_id}/v{version}

File metadata is stored separately in SQLite.

Trade-off:
Local disk storage is simple but does not provide
distributed storage across independent hosts.

## 5. AWS S3 Migration

Implement S3Backend using StorageBackend.

put(): Conditional S3 PutObject.
get(): S3 GetObject.
delete(): S3 DeleteObject.

Use the same object key structure.

Inject S3Backend into create_app().

Use private buckets, encryption and IAM roles.

No application-specific AWS credentials should
be committed to GitHub.

## 6. File Versioning

Uploading the same filename within a tenant creates
a new immutable version.

The files table tracks the latest version.

The file_versions table tracks historical versions.

File content is never overwritten.

Trade-off:
Immutable versions improve recovery and auditing
but increase storage consumption.

## 7. Version Restoration

Restoring an old version creates a new version
containing the historical content.

Earlier versions remain unchanged.

Trade-off:
Restoring creates an additional copy, which counts
toward storage quota.

## 8. Quota Enforcement

Free plan: 100,000,000 bytes.
Pro plan: 1,000,000,000 bytes.

All historical versions count toward usage.

Version uploads and restoration are quota-checked
inside database write transactions.

Deleting a file reclaims its version storage quota.

Uploads exceeding quota return HTTP 413.

## 9. Share Link Signing

Share tokens are signed using HMAC-SHA256.

Each share token contains:

- Link ID
- Tenant ID
- File ID
- Version
- Expiration timestamp

A dedicated signing key is derived from the
environment-provided JWT secret.

Signature validation does not require a database
lookup.

Trade-off:
Signed tokens are not encrypted.
Token contents can be decoded.

Rotating the underlying secret invalidates
previously issued JWTs and share tokens.

## 10. Share Link Expiration

Share links expire automatically.

The maximum configured share lifetime is seven days.

Expired links return HTTP 410.

Share links require an authenticated user belonging
to the issuing tenant.

Anonymous public sharing is not supported.

Trade-off:
Requiring tenant authentication preserves isolation
but prevents sharing with external anonymous users.

## 11. Share Link Revocation

Revoked links are stored in the revoked_links table.

Only revoked links are persisted.

Each link has a unique link ID.

Revoking one link does not invalidate other links
for the same file version.

Trade-off:
Signature validation is stateless, but revocation
requires a persistent database lookup.

Revocation blocks subsequent redemption requests.
Already-started downloads are not cancelled.

Expired revocation records require periodic cleanup
in a production deployment.

## 12. REST API Semantics

All endpoints use the /api/v1 prefix.

201: Resource or version created.
204: Resource deleted or link revoked.
401: Invalid or missing authentication.
403: Insufficient role permissions.
404: Resource not found or cross-tenant access.
410: Expired or revoked share link.
413: Storage quota exceeded.
422: Request validation failed.
429: Rate limit exceeded.

## 13. Stage 1 Data Migration

Existing Stage 1 files are registered in the
file_versions table as version 1.

The migration is idempotent and tenant-scoped.

Existing bytes are not charged twice.

A created_at value of zero indicates an unknown
original creation timestamp.

Trade-off:
This migration is intentionally limited to
the Stage 1 schema. Production deployments need
versioned database migrations.

## 14. Data Consistency

Database transactions and object storage operations
are not a single distributed transaction.

Failed uploads attempt compensating object deletion.

Deletion commits metadata before removing objects.

Trade-off:
Crashes or storage errors may leave inaccessible
orphan objects.

Production requires reconciliation and retries.

## 15. Rate Limiting

Login rate limits are persisted in SQLite.

Rate limits are shared across application instances
using the same database.

Trade-off:
Tenant-wide throttling may temporarily affect
legitimate users.

Additional ingress rate limits are required
for production.

## 16. Roles and Subscription Plans

Admins create tenant users.

Admins and members manage tenant-owned files
and share links.

Plans are self-selected for the MVP.

Paid billing and institutional identity
verification are not implemented.

## 17. Upload Handling and Deployment

File content is processed in bounded-size chunks.

Multipart parsing can temporarily consume disk space.

Production requires request size limits,
timeouts, malware scanning, TLS, secure secret
management, backups and monitoring.

Share tokens must not be exposed through
access logs or proxy logs.

Independent cloud hosts must share persistent
database and object storage services.