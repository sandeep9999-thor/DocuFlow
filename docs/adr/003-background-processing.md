# ADR 003: Use Celery and Redis for Background Processing

**Status:** Accepted  
**Date:** 2026-12-25

## 1. Context

DocuFlow performs time-consuming operations such as:

- PDF text extraction.
- Text chunking.
- Embedding generation.
- Document indexing.
- AI-assisted processing.

These operations should not block normal API requests.

The application also needs retry mechanisms and recovery from worker failures.

## 2. Decision

We will use Celery for background task execution and Redis as the initial message broker.

A separate worker process will execute document-processing tasks.

PostgreSQL will remain the source of truth for job records.

## 3. Alternatives Considered

### Option A: Celery + Redis

Advantages:
- Supports asynchronous task execution.
- Supports retries.
- Supports multiple workers.
- Integrates with Python applications.

Disadvantages:
- Requires additional infrastructure.
- Requires careful configuration and monitoring.
- Task delivery can happen more than once.

### Option B: Process tasks directly inside API requests

Advantages:
- Simple initial implementation.
- No separate worker required.

Disadvantages:
- Long-running requests.
- Poor failure isolation.
- Difficult recovery.
- Can reduce API responsiveness.

## 4. Reason for Choosing

DocuFlow needs reliable asynchronous document processing.

Celery provides task execution and retry capabilities.

Redis provides communication between the backend and workers.

This separation keeps normal API requests responsive while documents are processed.

## 5. Reliability Strategy

The system will implement:

- Persistent processing-job records in PostgreSQL.
- A transactional outbox for reliable task dispatch.
- Bounded retries with exponential backoff and jitter.
- Idempotent task processing.
- Worker heartbeat or lease-based recovery.
- Detection of interrupted jobs.
- Clear terminal failure states.

The design will assume at-least-once task delivery rather than claiming exactly-once execution.

## 6. Consequences

Positive:
- API requests remain responsive.
- Workers can process multiple documents.
- Temporary failures can be retried.
- Worker processes can be scaled independently.

Negative:
- Additional infrastructure is required.
- Duplicate task delivery must be handled.
- Job lifecycle management becomes more complex.

## 7. Review Conditions

This decision may be reviewed if workload requirements or operational constraints change.

For the initial version, Celery and Redis are accepted.