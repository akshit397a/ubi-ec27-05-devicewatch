# RAG Safety Assistant Design

> **Phase:** 2 — System Design & Architecture  
> **Stack:** LangChain · Sentence Transformers (`all-MiniLM-L6-v2`) · PostgreSQL + `pgvector` · Ollama  
> **Related Docs:** [ai_architecture.md](ai_architecture.md) · [evaluation_strategy.md](evaluation_strategy.md) · [schema.sql](../database/schema.sql)

---

## 1. Overview (WHAT / HOW / WHY)

### WHAT
A Retrieval-Augmented Generation (RAG) assistant accessible via `POST /api/v1/assistant/chat` that answers natural-language questions about FDA recalls and adverse events **grounded strictly in retrieved DeviceWatch database records**, always returning source record IDs (`mdr_report_key` or `cfres_id`).

### HOW
1. **Offline Indexing:** Extract text from `event_narratives` and `recalls`, split into overlapping chunks, embed with **Sentence Transformers** (`all-MiniLM-L6-v2`, 384 dimensions), and store in `document_embeddings` (`pgvector` with HNSW cosine index).
2. **Online Q&A:** Embed the user's question with the same model, retrieve top-k chunks with optional `product_code` / date pre-filters, construct a strict grounded prompt via **LangChain**, and generate a cited response with **Ollama**.

### WHY
Plain LLMs hallucinate medical statistics, recall numbers, and fake FDA report IDs. RAG forces the LLM to read **actual verified excerpts** from our database before answering, and enables transparent citation checking by students and reviewers.

---

## 2. End-to-End RAG Pipeline Diagram

```mermaid
flowchart LR
    subgraph Index["Offline Indexing Pipeline"]
        SRC["FDA Records<br/>(event_narratives + recalls)"] --> EXT["Text Extraction<br/>(Clean & Prefix Metadata)"]
        EXT --> CHK["Chunking<br/>(~500 chars, 80 overlap)"]
        CHK --> EMB["Sentence Transformers<br/>(all-MiniLM-L6-v2, 384d)"]
        EMB --> DB["PostgreSQL pgvector<br/>(document_embeddings)"]
    end

    subgraph Query["Online Query Pipeline (/api/v1/assistant/chat)"]
        Q["User Question<br/>(+ optional product_code)"] --> QEMB["Embed Question<br/>(same model)"]
        QEMB --> RET["pgvector Cosine Search<br/>(top-k = 5, threshold filter)"]
        DB --> RET
        RET --> CTX["Context Construction<br/>(Tag each chunk w/ ID)"]
        CTX --> GEN["LangChain + Ollama<br/>(Strict Grounding Prompt)"]
        GEN --> OUT["Answer + Source Citations<br/>+ Grounded Flag"]
    end
```

---

## 3. Indexing & Chunking Decisions

| Parameter | Initial Proposed Value | Reasoning |
|---|---|---|
| **Source records** | Cleaned `event_narratives` + `recalls` (`reason_for_recall`, `product_description`) | Covers both adverse-event evidence and recall explanations |
| **Chunk size** | `500` characters (~100–120 tokens) | Matches short FDA narrative blocks and fits cleanly inside local LLM context |
| **Chunk overlap** | `80` characters | Prevents losing meaning at sentence boundaries |
| **Embedding model** | `sentence-transformers/all-MiniLM-L6-v2` (384 dims) | Fast on CPU, compact storage, strong semantic similarity baseline |
| **Metadata prefix** | Prepend `[code=FPA | type=adverse_event | id=19876543 | date=2025-05-01]` | Improves grounding and lets users/LLMs see context in every snippet |
| **Deduplication** | Skip re-embedding when `text_hash` + `embedding_model` already exist | Saves compute on incremental runs |

*Assumption note:* Exact chunk size and `top_k` will be tuned during Phase 8 evaluation against the 15+ question benchmark.

---

## 4. Citation Format & Abstention Rules

Every chunk inserted into the prompt carries an explicit source label:
```text
[SOURCE: adverse_event | mdr_report_key=19876543 | product_code=FPA | date=2025-05-01]
The patient reported the device powered off unexpectedly due to battery depletion...
```

The system prompt enforces four strict rules:
1. **Use only provided sources.** Do not use outside medical trivia or invented statistics.
2. **Cite every factual claim** inline using `[mdr_report_key:<id>]` or `[cfres_id:<id>]`.
3. **Abstain when unsupported.** If retrieved chunks are empty, below the similarity threshold (e.g., cosine similarity `< 0.35`), or do not answer the question, respond:
   > *"I do not have enough evidence in the available FDA records to answer this question."* and set `grounded: false`.
4. **Return structured citations** in JSON so the React UI renders clickable `CitationChip` badges linking straight to the record detail view.

---

## 5. Handling Unanswerable Questions

Examples of questions the assistant must **refuse to fabricate** (included in our 15-question eval set, which contains ≥ 3 unanswerable questions):
- Questions about **device pricing, stock price, or sales revenue** (not in openFDA recall/event data).
- Questions about **product codes outside `{FPA, LRO, JWH, JAK, DQY}`** (not ingested in DeviceWatch).
- Questions about **patient names or private hospital identities** (redacted/absent in public FDA data).
