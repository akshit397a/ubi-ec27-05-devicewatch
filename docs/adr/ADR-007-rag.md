# ADR-007: Select RAG Over Unassisted LLM Q&A

- **Status:** Accepted (Phase 2)
- **Date:** 2026-12-24

## Context
Users need to ask natural-language questions about FDA recalls and adverse events and receive trustworthy, verifiable answers.

## Problem
A standalone LLM relies on frozen pretraining knowledge and can hallucinate fake FDA recall IDs, wrong dates, or unsupported safety claims.

## Options Considered
1. **Direct LLM chat (no retrieval)** — easy to build, high hallucination risk.
2. **Model fine-tuning** — expensive, hard to update when new FDA data arrives, poor citation guarantees.
3. **Retrieval-Augmented Generation (RAG)** — retrieve exact records from `pgvector`, inject into prompt, require citations.

## Decision
Use **RAG** (LangChain + Sentence Transformers + PostgreSQL `pgvector` + Ollama).

## Reasoning
RAG grounds answers directly in our current Silver/Gold FDA records, supports instant updates when new records are ingested (no retraining), and enforces verifiable `mdr_report_key`/`cfres_id` citations.

## Advantages
- Verifiable source citations on every answer.
- Explicit abstention on unanswerable questions.
- Immediately reflects newly ingested FDA records.

## Disadvantages
- Answer quality depends on retrieval quality and chunking parameters.
- Slight latency added by embedding + vector search + context length.

## Consequences
- Phase 8 will evaluate the RAG pipeline on ≥ 15 questions including ≥ 3 unanswerable questions.
