# ADR-002: Select pgvector for Semantic Vector Storage

- **Status:** Accepted (Phase 2)
- **Date:** 2026-12-24

## Context
DeviceWatch's RAG assistant and LangGraph agent (`search_narratives`) require semantic similarity search over chunked FDA adverse-event narratives and recall reasons.

## Problem
We need vector storage that supports metadata filtering (e.g., `product_code = 'FPA'`, date range) without introducing unnecessary cloud cost or extra database infrastructure.

## Options Considered
1. **Dedicated cloud vector DB (e.g., Pinecone)** — managed service, requires API keys and internet.
2. **Separate self-hosted vector DB (e.g., Qdrant / Chroma / Milvus)** — extra container and sync logic.
3. **pgvector extension inside PostgreSQL** — vectors live right next to relational tables.

## Decision
Use **pgvector** inside PostgreSQL 16 (`document_embeddings` table with HNSW cosine index).

## Reasoning
Keeping relational records and embeddings in one database avoids dual-write consistency bugs, eliminates paid cloud dependencies, and simplifies Docker Compose for a student assignment. No latency benchmark was run against Qdrant/Pinecone in Phase 2.

## Advantages
- Single database backup, container, and connection pool.
- Seamless SQL joins and `WHERE` pre-filtering with `product_code` and `event_date`.
- Free, local, and reproducible.

## Disadvantages
- At tens of millions of vectors, dedicated vector DBs can offer easier horizontal sharding.
- HNSW index builds consume extra RAM compared to flat scans.

## Consequences
- `schema.sql` enables `CREATE EXTENSION IF NOT EXISTS vector;`.
- Changing the embedding model dimension requires updating `VECTOR(384)` before re-indexing.
