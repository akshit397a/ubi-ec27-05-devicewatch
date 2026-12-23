# AI/ML Evaluation Strategy

> **Phase:** 2 — System Design & Architecture  
> **Scope:** Hybrid Classifier · RAG Assistant · LangGraph Surveillance Agent  
> **Related Docs:** [classification_design.md](classification_design.md) · [rag_design.md](rag_design.md) · [agent_design.md](agent_design.md)

---

## 1. Overview (WHAT / HOW / WHY)

### WHAT
A reproducible evaluation plan defining sample sizes, metrics, acceptance thresholds, and pass/fail checks for all three AI/ML components before DeviceWatch is declared ready in Phase 10.

### HOW
We use curated, manually verified ground-truth datasets (stored in `tests/eval/` in Phases 5, 8, and 9) and run automated scoring scripts that report metrics cleanly without cherry-picking.

### WHY
AI features are unreliable unless measured. In particular, DeviceWatch's dataset is **heavily imbalanced** (`FPA` = 86.02% of adverse events, `JAK` = 0.17%), so accuracy alone could hide poor performance on smaller devices or rare failure modes.

---

## 2. Failure-Mode Classification Evaluation

| Attribute | Target / Plan |
|---|---|
| **Minimum labelled set** | **≥ 60 manually labelled narratives** (stored with ground truth in `human_reviewed_mode_id` / CSV) |
| **Sampling method** | **Stratified** across all 5 product codes (`FPA`, `LRO`, `JWH`, `JAK`, `DQY`) — e.g., at least 8–12 narratives per code where available |
| **Primary accuracy target** | **≥ 75% overall accuracy** |
| **Imbalance-aware metrics** | **Macro-averaged Precision, Recall, and F1-score**, plus **per-class confusion matrix** |
| **Comparisons reported** | Rules-only vs LLM-only vs Hybrid (rule + LLM fallback) |
| **Error analysis** | Document top 5 misclassified examples (e.g., overlapping symptoms, vague text) |

---

## 3. RAG Assistant Evaluation

| Attribute | Target / Plan |
|---|---|
| **Minimum test set** | **≥ 15 evaluation questions** |
| **Unanswerable questions** | **≥ 3 unanswerable questions** (e.g., pricing, non-tracked product codes, private patient names) |
| **Grounding / Citation accuracy** | Every answerable response cites valid `mdr_report_key` or `cfres_id` present in PostgreSQL |
| **Abstention accuracy** | Unanswerable questions must return `grounded: false` / explicit *"insufficient evidence"* (target: **100% abstention**, 0 fabricated IDs) |
| **Retrieval quality** | Manual relevance check on top-k retrieved chunks (Hit@5 / qualitative faithfulness score 1–5) |
| **Reproducibility** | Log `embedding_model`, `top_k`, similarity threshold, and `ollama_model` alongside every run |

---

## 4. LangGraph Agent Evaluation

| Test Case | Expected Result |
|---|---|
| Valid request (`LRO`, 12 months) | Calls `get_trend`, `get_recalls`, `search_narratives`, and `save_briefing_draft`; returns `status = 'draft'` |
| Citation integrity check | Every cited `mdr_report_key` and `cfres_id` exists in PostgreSQL |
| Approval bypass test | Verify agent has no publish/approve tool; verify DB rejects `status = 'published'` without reviewer metadata |
| Invalid product code (`ZZZ`) | Returns clean validation error (`400`/`422`), does not crash or create orphan draft |
| Audit trail check | `audit_logs` records agent invocation and draft creation with requesting `user_id` |

---

## 5. Evaluation Status

| Component | Status in Phase 2 | Planned Execution Phase |
|---|---|---|
| Classification (60+ narratives, ≥75%) | **Designed — not yet run** | Phase 5 |
| RAG (15+ Qs, ≥3 unanswerable) | **Designed — not yet run** | Phase 8 |
| LangGraph Agent (tool + HITL tests) | **Designed — not yet run** | Phase 9 |
| End-to-end regression suite | **Designed — not yet run** | Phase 10 |

*No benchmark numbers are fabricated in Phase 2.*
