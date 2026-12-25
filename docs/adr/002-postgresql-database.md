# ADR 002: Use PostgreSQL as the Primary Database

**Status:** Accepted  
**Date:** 2026-12-25

## 1. Context

DocuFlow needs to store:

- User accounts.
- Uploaded document metadata.
- Processing jobs.
- Extracted document chunks.
- AI embeddings.
- Conversations and messages.
- Security audit events.

These records have relationships and require consistent data management.

## 2. Decision

We will use PostgreSQL as the primary relational database.

We will use the pgvector extension for storing and searching document embeddings.

## 3. Alternatives Considered

### Option A: PostgreSQL

Advantages:
- Relational data management.
- Transactions and foreign keys.
- Strong consistency features.
- Supports complex queries.
- pgvector integration.

Disadvantages:
- Requires schema design.
- Schema changes need migrations.
- Some operations require careful indexing and query optimization.

### Option B: MongoDB

Advantages:
- Flexible document structure.
- Convenient for certain unstructured data.
- Schema flexibility.

Disadvantages:
- Our application has many relational data requirements.
- We would still need to design ownership and consistency rules.
- PostgreSQL already provides the relational and vector capabilities we need.

## 4. Reason for Choosing

DocuFlow relies on relationships between users, documents, processing jobs and conversations.

PostgreSQL provides a suitable foundation for these relationships, transactions and data integrity.

The pgvector extension also allows us to keep vector search in the same database initially.

## 5. Consequences

Positive:
- One primary database.
- Strong relational integrity.
- Transaction support.
- Integrated vector storage.

Negative:
- Database schema and migrations require planning.
- Vector search performance will need testing as data grows.

## 6. Review Conditions

We will reconsider this decision if future scale or specialized workloads justify additional storage systems.

For the initial version, PostgreSQL is accepted.