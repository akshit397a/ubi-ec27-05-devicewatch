# AI/ML Intelligence Layer Architecture

> **Phase:** 2 — System Design & Architecture  
> **Sub-designs:** [classification_design.md](classification_design.md) · [rag_design.md](rag_design.md) · [agent_design.md](agent_design.md) · [evaluation_strategy.md](evaluation_strategy.md)

---

## 1. Overview (WHAT / HOW / WHY)

### WHAT
DeviceWatch's AI/ML layer adds three tightly scoped, evidence-grounded intelligence capabilities on top of the Silver and Gold FDA datasets:
1. **Hybrid Failure-Mode Classification:** Categorizes adverse-event narratives using fast keyword rules first, escalating ambiguous cases to an LLM.
2. **RAG Safety Assistant:** Answers natural-language user questions using LangChain, Sentence Transformers, PostgreSQL `pgvector`, and Ollama — **always citing FDA record IDs**.
3. **LangGraph Surveillance Agent:** Uses 4 scoped tools to analyze trends/recalls/narratives and save structured **draft** briefings for human approval.

### HOW
All three capabilities share **PostgreSQL + pgvector** as the single source of truth and **Ollama** as the local/configurable LLM runtime. No cloud-only vendor lock-in is required.

### WHY
Medical-device surveillance cannot tolerate black-box hallucinations or unreviewed automation. Pairing deterministic rules/SQL aggregations with grounded retrieval and mandatory human review gives users **speed, transparency, and safety**.

---

## 2. High-Level AI/ML Architecture Diagram

```mermaid
flowchart TB
    subgraph Data["PostgreSQL 16 + pgvector"]
        SLV["event_narratives & recalls<br/>(Silver)"]
        GLD["Gold Monthly Trends<br/>(Aggregates)"]
        CLF_DB["event_classifications<br/>(Rule / LLM / Human Labels)"]
        VEC["document_embeddings<br/>(pgvector HNSW)"]
    end

    subgraph Cap1["1. Hybrid Failure-Mode Classifier"]
        RULE["Keyword Rule Engine<br/>(Deterministic, Fast)"]
        GATE{"Confidence >= 0.75?"}
        LLM_C["Ollama LLM Classifier<br/>(JSON Output)"]
        HR["Human Review UI<br/>(Ground Truth)"]
    end

    subgraph Cap2["2. RAG Safety Assistant"]
        ST["Sentence Transformers<br/>(all-MiniLM-L6-v2)"]
        LC["LangChain Retriever<br/>(Metadata Filter + Top-k)"]
        PROMPT["Grounded Prompt<br/>(Citations + Abstain Rule)"]
        OLL["Ollama LLM"]
    end

    subgraph Cap3["3. LangGraph Surveillance Agent"]
        STATE["StateGraph Workflow"]
        T1["get_trend(code, months)"]
        T2["search_narratives(code, query)"]
        T3["get_recalls(code)"]
        T4["save_briefing_draft(...)"]
        HITL["Human Approval Gate<br/>(Backend Enforced)"]
    end

    SLV --> RULE
    RULE --> GATE
    GATE -->|Yes| CLF_DB
    GATE -->|No| LLM_C
    LLM_C --> CLF_DB
    CLF_DB --> HR
    HR --> CLF_DB

    SLV --> ST
    ST --> VEC
    LC <--> VEC
    LC --> PROMPT
    PROMPT --> OLL

    STATE --> T1
    STATE --> T2
    STATE --> T3
    T1 <--> GLD
    T2 <--> VEC
    T3 <--> SLV
    STATE --> OLL
    STATE --> T4
    T4 -->|status='draft' only| HITL
```

---

## 3. Shared AI Design Guardrails

| Guardrail | How It Is Enforced |
|---|---|
| **Source grounding** | Every RAG answer and briefing must cite `mdr_report_key` or `cfres_id`. |
| **Abstention over guessing** | Prompts explicitly instruct the LLM to say *"Insufficient evidence in retrieved FDA records"* when context does not support an answer. |
| **No auto-publication** | The LangGraph agent only has `save_briefing_draft`; approval/publish endpoints require `reviewer`/`admin` JWTs. |
| **Version traceability** | Every classification stores `model_or_ruleset_version`; every briefing stores `agent_model_version`. |
| **Configurability** | LLM model name and Ollama URL are loaded from environment variables (`OLLAMA_BASE_URL`, `OLLAMA_MODEL`). |
