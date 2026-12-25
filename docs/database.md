# DocuFlow — Database Design

**Version:** 0.1  
**Status:** Initial Database Design

## 1. Database Overview

DocuFlow will use PostgreSQL as its primary relational database.

The pgvector extension will support vector storage and semantic similarity searches.

The database will store:
- User accounts.
- Uploaded document metadata.
- Processing jobs.
- Extracted document chunks.
- Vector embeddings.
- Conversations and messages.
- Security audit events.
- Background task events.

## 2. Planned Database Tables

### 2.1 users

Stores registered user information.

| Column | Purpose |
|---|---|
| id | Unique user identifier |
| email | User email address |
| password_hash | Securely hashed password |
| created_at | Account creation time |
| updated_at | Last account update |

### 2.2 documents

Stores information about uploaded PDF documents.

| Column | Purpose |
|---|---|
| id | Unique document identifier |
| user_id | Owner of the document |
| original_filename | Original uploaded filename |
| storage_key | Private storage identifier |
| file_size | File size in bytes |
| mime_type | Detected file type |
| status | Current document status |
| created_at | Upload time |

### 2.3 processing_jobs

Tracks background document processing.

| Column | Purpose |
|---|---|
| id | Unique job identifier |
| document_id | Related document |
| status | Current job status |
| attempts | Number of processing attempts |
| last_error_code | Safe error classification |
| next_retry_at | Scheduled retry time |
| started_at | Processing start time |
| completed_at | Processing completion time |
| created_at | Job creation time |

### 2.4 document_chunks

Stores extracted document text in smaller sections.

| Column | Purpose |
|---|---|
| id | Unique chunk identifier |
| document_id | Related document |
| chunk_index | Position in the document |
| content | Extracted text |
| page_number | Original PDF page |
| embedding | Vector representation of text |
| created_at | Record creation time |

### 2.5 conversations

Stores user question-and-answer sessions.

| Column | Purpose |
|---|---|
| id | Unique conversation identifier |
| user_id | Conversation owner |
| title | Conversation title |
| created_at | Creation time |

### 2.6 messages

Stores individual messages.

| Column | Purpose |
|---|---|
| id | Unique message identifier |
| conversation_id | Related conversation |
| role | User or assistant |
| content | Message content |
| created_at | Message creation time |

### 2.7 audit_logs

Stores important security and account events.

| Column | Purpose |
|---|---|
| id | Unique event identifier |
| user_id | Related user, if applicable |
| event_type | Type of event |
| resource_id | Related resource, if applicable |
| created_at | Event time |

Audit logs must not contain passwords, API keys or sensitive document contents.

### 2.8 outbox_events

Stores events that must be published to the background job system.

| Column | Purpose |
|---|---|
| id | Unique event identifier |
| event_type | Type of event |
| payload | Event data |
| status | Pending or published |
| created_at | Event creation time |
| published_at | Publication time |

## 3. Table Relationships

- One user can own multiple documents.
- One user can have multiple conversations.
- One document can have multiple processing jobs over its lifecycle.
- One document can contain multiple text chunks.
- One conversation can contain multiple messages.
- One user can have multiple audit events.

## 4. Database Security

- Every user-owned resource must be associated with an owner.
- Queries must enforce ownership checks.
- PostgreSQL Row-Level Security (RLS) may provide additional isolation.
- Passwords must never be stored as plain text.
- Database credentials must remain private.
- Use parameterized queries or a secure ORM.
- Apply appropriate database constraints and indexes.

## 5. Data Integrity

- Use primary keys to identify records uniquely.
- Use foreign keys to maintain relationships.
- Use unique constraints for fields such as user email.
- Use transactions for operations that must succeed or fail together.
- Prevent duplicate logical processing jobs.
- Preserve document and job status consistency.

## 6. Vector Search

DocuFlow will use pgvector to store embeddings alongside document chunks.

When a user asks a question:

1. Convert the question into an embedding.
2. Search for similar document chunks.
3. Restrict retrieval to documents the user is authorized to access.
4. Send relevant content to the AI provider.
5. Return the answer with source references.

Vector similarity is not an authorization mechanism. Access control must happen independently.

## 7. Important Design Decisions

- PostgreSQL is the primary database.
- pgvector handles vector storage and similarity search.
- Redis is not the source of truth for processing jobs.
- Job records remain in PostgreSQL.
- Outbox events help reliably dispatch background tasks.
- Database relationships enforce data integrity.

## 8. Design Status

This is an initial logical database design.

Exact SQL types, constraints, indexes, deletion policies and migration scripts will be finalized during implementation.