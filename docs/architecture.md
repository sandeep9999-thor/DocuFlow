# DocuFlow — System Architecture

**Version:** 0.1  
**Status:** Initial Architecture Draft

## 1. Architecture Overview

DocuFlow will use a **Modular Monolith Architecture** with separate background workers.

This means the application will have one main backend organized into independent modules instead of many separate microservices.

Background workers will handle time-consuming document processing tasks.

## 2. Main System Components

### 2.1 Frontend

**Technology:** React + TypeScript

Responsibilities:
- Display the user interface.
- Allow users to register and log in.
- Upload PDF documents.
- Display document lists and processing status.
- Allow users to search documents and ask questions.

### 2.2 Backend API

**Technology:** Python + FastAPI

Responsibilities:
- Handle requests from the frontend.
- Authenticate users.
- Check permissions before accessing documents.
- Validate uploaded files.
- Create document and processing-job records.
- Return processing status and AI responses.

### 2.3 Database

**Technology:** PostgreSQL

Responsibilities:
- Store user accounts.
- Store document metadata.
- Store processing-job records.
- Store extracted document chunks.
- Store conversations and messages.
- Maintain relationships between users and their documents.

### 2.4 Vector Search

**Technology:** pgvector

Responsibilities:
- Store document embeddings.
- Perform semantic similarity searches.
- Retrieve relevant document chunks for AI questions.

### 2.5 Background Job System

**Technologies:** Celery + Redis

Responsibilities:
- Process PDFs without blocking API requests.
- Extract text from PDFs.
- Divide text into smaller chunks.
- Request embeddings from an AI provider.
- Store processing results.
- Retry temporary failures safely.

PostgreSQL will remain the source of truth for processing-job records. Redis will be used as the message broker, not as the permanent job database.

### 2.6 File Storage

**Initial approach:** Private local storage during development, with an object-storage-compatible design for future deployment.

Responsibilities:
- Store original PDF files.
- Keep files inaccessible through public URLs.
- Use randomly generated storage identifiers.
- Allow access only after backend authorization checks.

### 2.7 AI Provider

**Initial approach:** External AI and embedding APIs with free-tier availability where suitable.

Responsibilities:
- Generate document embeddings.
- Summarize document content.
- Answer questions using retrieved document sections.

The backend will communicate with AI services through a provider interface so that the provider can be changed later.

## 3. High-Level System Flow

### Document Upload and Processing

1. User uploads a PDF through the frontend.
2. Frontend sends the file to the backend API over HTTPS.
3. Backend authenticates the user and validates the PDF.
4. Backend stores the PDF privately.
5. Backend creates a document record and processing-job record.
6. A transactional outbox records the event in the same database transaction.
7. A dispatcher publishes the processing task to Redis.
8. A Celery worker receives the task.
9. Worker extracts text from the PDF.
10. Worker divides the text into chunks.
11. Worker requests embeddings from the AI provider.
12. Worker stores chunks and embeddings in PostgreSQL.
13. The job status is updated.
14. Frontend displays the latest processing status.

### Question Answering

1. User submits a question.
2. Backend authenticates the user.
3. Backend checks which documents the user is allowed to access.
4. Backend searches only authorized document chunks.
5. Relevant chunks are sent to the AI provider as context.
6. AI generates an answer based on the retrieved content.
7. Backend returns the answer with source references.
8. Frontend displays the answer and references.

## 4. Architecture Diagram

The following diagram represents the planned system:

```text
             USER
               |
               v
       REACT FRONTEND
               |
             HTTPS
               |
               v
        FASTAPI BACKEND
               |
       +-------+-------+
       |       |       |
       v       v       v
   AUTH     DOCUMENT  SEARCH
   MODULE   MODULE    MODULE
       |       |       |
       +-------+-------+
               |
               v
         POSTGRESQL
          + pgvector
               |
          OUTBOX EVENTS
               |
               v
         TASK DISPATCHER
               |
               v
             REDIS
               |
               v
        CELERY WORKER
               |
       +-------+-------+
       |       |       |
       v       v       v
     PDF    CHUNKING  EMBEDDING
   EXTRACT              API
       |       |       |
       +-------+-------+
               |
               v
          POSTGRESQL

       PRIVATE FILE STORAGE
               ^
               |
          ORIGINAL PDFs
```

## 5. Security Architecture

Security must be enforced at every layer.

- All API communication will use HTTPS in deployment.
- Protected endpoints will require authentication.
- Backend authorization will check document ownership.
- Database queries will be scoped to the authenticated user.
- PostgreSQL Row-Level Security may provide additional tenant isolation.
- Uploaded PDFs will be treated as untrusted input.
- Files will be stored privately.
- API keys will remain on the backend.
- Extracted document text will be treated as untrusted AI input.
- Logs must not contain passwords, API keys or sensitive document contents.

## 6. Reliability Architecture

DocuFlow must handle failures instead of assuming everything works.

### Expected failure scenarios

| Failure | Planned response |
|---|---|
| AI provider unavailable | Retry with limits and backoff |
| Worker crashes | Detect interrupted jobs and recover them |
| Duplicate task delivery | Use idempotent processing |
| Redis temporarily unavailable | Keep job records in PostgreSQL and retry dispatch |
| Invalid PDF | Reject safely |
| Processing exceeds limits | Stop processing and report failure |
| Database unavailable | Fail safely without pretending the operation succeeded |

### Job Lifecycle

```text
QUEUED
   |
   v
PROCESSING
   |
   +------> COMPLETED
   |
   +------> RETRY