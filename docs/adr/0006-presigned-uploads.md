# ADR 0006 — Presigned uploads and storage isolation

## Status
Accepted (Phase 5)

## Context
Documents contain client financial and legal data. They must never transit the
API as multipart bodies, must never be publicly readable, and each tenant must
be unable to address another tenant's objects.

## Decision

1. **Direct-to-storage uploads.** The API issues a presigned `PUT` (15 min TTL,
   content type pinned to `application/pdf`), the browser uploads straight to
   S3, then calls `POST /documents/{id}/commit`.
2. **Two-phase document state.** `documents.status = pending_upload` until the
   commit verifies the object with `HEAD` (existence + exact byte size); then
   it becomes `queued`. This survives abandoned uploads without a queue job.
3. **Object keys are tenant-scoped:**
   `orgs/{org_id}/workspaces/{ws_id}/documents/{doc_id}/{random}-{safe_name}`.
   The key is generated server-side; user input only contributes a sanitised
   filename suffix.
4. **Checksum before upload.** The browser computes SHA-256 with WebCrypto and
   submits it with the intent. Duplicate checksums inside a workspace return
   `409 duplicate_document`. The server never trusts the hash for integrity
   beyond dedupe; Phase 6 recomputes it while parsing.
5. **Quota enforcement at intent time.** Storage is summed from
   `document_versions.size_bytes`; the limit comes from
   `subscriptions.limits.storage_bytes` or the plan default (2/50/500 GB).
   Exceeding it returns `413 storage_quota_exceeded` before any bytes move.
6. **Downloads** use a 5-minute presigned `GET`. Deletion is soft
   (`deleted_at`); hard purge of objects arrives with retention in Phase 14.
7. **Local storage** is `adobe/s3mock` on port 9090 (Docker Hub availability of
   MinIO was unreliable). Azure/AWS S3 work unchanged. A separate
   `S3_PUBLIC_ENDPOINT_URL` is used only for presigning so browsers can reach
   the store while the API talks to the container network name.
8. **Lifecycle:** invitations, member roles and workspace changes are audited
   into `audit_logs`; only owner/admin may invite, create workspaces or delete
   documents.

## Consequences
- The API never buffers document bytes, keeping memory flat and enabling large
  files.
- A stale intent leaves a `pending_upload` row and no object; a later cleanup
  job (Phase 14) will reap them.
- Upload progress is reported by XHR in the browser; the commit is idempotent.
- Cross-tenant access returns `404` (not `403`) to avoid confirming existence.
