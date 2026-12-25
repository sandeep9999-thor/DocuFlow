# ADR 004: Use Private File Storage

**Status:** Accepted  
**Date:** 2026-12-25

## 1. Context

DocuFlow allows users to upload private PDF documents.

Uploaded files must be protected against unauthorized access.

The storage solution must support local development and future production deployment.

## 2. Decision

We will use private local filesystem storage during initial development.

The application will use a storage abstraction so that an object-storage provider can be introduced later without changing document-processing logic.

## 3. Storage Security

- Uploaded files must not be stored in publicly accessible directories.
- Generate random storage identifiers.
- Never trust user-provided filenames as storage paths.
- Validate files before processing.
- Enforce upload size limits.
- Verify document ownership before allowing downloads.
- Prevent path traversal attacks.
- Do not expose internal storage paths through API responses.

## 4. Alternatives Considered

### Option A: Private local storage

Advantages:
- Simple development setup.
- No initial cloud storage cost.
- Easy local debugging.

Disadvantages:
- Files are tied to the server's filesystem.
- Scaling across multiple servers requires additional storage design.
- Backups and disk capacity need management.

### Option B: Cloud object storage

Advantages:
- Designed for storing large numbers of files.
- Better separation from application servers.
- Supports scalable storage.

Disadvantages:
- Requires provider configuration.
- May introduce ongoing costs.
- Requires secure access and credential management.

## 5. Reason for Choosing

Private local storage is sufficient for initial development.

A storage abstraction will help us transition to object storage when production deployment requires it.

## 6. Consequences

Positive:
- Simple initial implementation.
- No mandatory cloud storage expense.
- Private file handling from the beginning.

Negative:
- Local storage requires backup and capacity management.
- Production deployment will need a suitable persistent storage solution.

## 7. Review Conditions

Revisit this decision before deploying a multi-instance production environment.

For initial development, private local storage is accepted.