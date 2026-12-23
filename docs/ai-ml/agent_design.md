# LangGraph Surveillance Agent Design

> **Phase:** 2 — System Design & Architecture  
> **Framework:** LangGraph (`StateGraph`) + Ollama  
> **Safety Rule:** Draft-only output. **Human approval is mandatory before publication.**  
> **Related Docs:** [ai_architecture.md](ai_architecture.md) · [approval_workflow.md](../security/approval_workflow.md) · [rbac_matrix.md](../security/rbac_matrix.md)

---

## 1. Overview (WHAT / HOW / WHY)

### WHAT
A stateful **LangGraph** agent that takes a surveillance request (e.g., *"Prepare a 12-month safety briefing for LRO"*), gathers verified trends, recalls, and narrative excerpts using **4 scoped tools**, synthesizes a structured briefing, and saves it **strictly as a `draft`** in PostgreSQL.

### HOW
Implemented as a deterministic, bounded `StateGraph` with explicit nodes and state keys. The agent has **zero access** to approval, rejection, or publish functions — it can only read analytics/evidence and call `save_briefing_draft(...)`.

### WHY
Compared to a free-form autonomous loop, LangGraph gives us:
- Predictable, debuggable step ordering.
- Bounded tool access (prevents runaway calls or unauthorized DB writes).
- Clean separation between **AI drafting** and **human publication**.

---

## 2. The 4 Scoped Agent Tools

| # | Tool Signature | Access Level | Underlying Data Source | Purpose |
|---|---|---|---|---|
| 1 | `get_trend(code, months)` | Read-only | Gold `monthly_device_trends` | Fetches monthly adverse-event and recall counts + MoM change |
| 2 | `search_narratives(code, query)` | Read-only | `pgvector` (`document_embeddings`) | Semantic search over adverse-event narratives with `mdr_report_key` citations |
| 3 | `get_recalls(code)` | Read-only | Silver `recalls` table | Fetches recalls (`cfres_id`, status, date, reason) for the device code |
| 4 | `save_briefing_draft(...)` | **Write (draft only)** | `briefings` table | Inserts a new briefing row with hardcoded `status = 'draft'` and `generated_by_agent = TRUE` |

> [!CAUTION]
> There is intentionally **no** `approve_briefing`, `publish_briefing`, or generic SQL execution tool exposed to the agent. Human approval is enforced strictly through authenticated FastAPI routes (`POST /api/v1/briefings/{id}/approve` and `/publish`) restricted to `reviewer` and `admin` roles.

---

## 3. LangGraph StateGraph Workflow

```mermaid
flowchart TD
    START([User Requests Briefing<br/>POST /api/v1/agent/briefings]) --> PARSE["Node 1: parse_request<br/>Validate product_code & months"]
    PARSE --> TREND["Node 2: fetch_trends<br/>Tool: get_trend(code, months)"]
    TREND --> REC["Node 3: fetch_recalls<br/>Tool: get_recalls(code)"]
    REC --> NAR["Node 4: gather_evidence<br/>Tool: search_narratives(code, query)"]
    NAR --> ANALYZE["Node 5: synthesize_briefing<br/>LLM writes structured Markdown<br/>+ inline citations"]
    ANALYZE --> CHECK{"Has valid citations<br/>& required sections?"}
    CHECK -->|No, retry < 2| ANALYZE
    CHECK -->|Yes| SAVE["Node 6: save_draft<br/>Tool: save_briefing_draft(...)<br/>status = 'draft'"]
    SAVE --> END_NODE([Return briefing_id<br/>status = 'draft'])
    END_NODE -.->|Separate human workflow| HITL["Reviewer / Admin<br/>Approve or Reject in UI"]
```

---

## 4. Agent State Schema

```python
class BriefingState(TypedDict):
    user_id: int
    product_code: str
    months: int
    focus_query: str
    trend_data: list[dict]
    recall_data: list[dict]
    narrative_evidence: list[dict]
    draft_markdown: str
    source_citations: list[str]
    retry_count: int
    saved_briefing_id: int | None
    error: str | None
```

---

## 5. Structured Briefing Template (Output Contract)

Every agent-generated briefing draft follows five fixed sections:
1. **Executive Summary** — 2–3 sentences covering window, product code, and main signal.
2. **Trend Analysis** — Monthly adverse-event & recall observations grounded in `get_trend`.
3. **Recall Highlights** — Key recalls referencing exact `cfres_id` and `product_res_number`.
4. **Recurring Failure Signals** — Evidence excerpts citing exact `mdr_report_key` values.
5. **Recommended Next Steps & Limitations** — Clear note that findings are draft surveillance signals requiring human verification.

---

## 6. Failure Handling & Safety Guardrails

- **Max retries:** Synthesis validation retries at most once (`retry_count < 2`).
- **Invalid product code:** Rejected before invoking the LLM (saves time and prevents hallucination).
- **Empty evidence:** Agent still writes a brief stating no matching narratives/recalls were found rather than inventing events.
- **Audit logging:** Both `AGENT_BRIEFING_REQUESTED` and `BRIEFING_DRAFT_CREATED` are recorded in `audit_logs`.
- **Database defense-in-depth:** `briefings` has a PostgreSQL `CHECK` constraint blocking `status = 'published'` unless `reviewed_by_user_id`, `reviewed_at`, and `published_at` are all non-null.
