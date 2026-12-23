# Hybrid Failure-Mode Classification Design

> **Phase:** 2 — System Design & Architecture  
> **Target Dataset:** Adverse-event narratives (`event_narratives.narrative_text`)  
> **Evaluation Target:** ≥ 60 manually labelled narratives, ≥ 75% accuracy  
> **Related Docs:** [ai_architecture.md](ai_architecture.md) · [evaluation_strategy.md](evaluation_strategy.md) · [database_schema.md](../database/database_schema.md)

---

## 1. Overview (WHAT / HOW / WHY)

### WHAT
A two-stage **hybrid classifier** that assigns each adverse-event narrative to a standardized failure-mode category, records confidence and method (`rule`, `llm`, or `hybrid`), and supports human-reviewed overrides.

### HOW
1. **Stage 1 — Keyword Rule Engine:** Fast, deterministic pattern matching over cleaned narrative text.
2. **Stage 2 — LLM Fallback (Ollama):** Invoked only when Stage 1 produces low confidence (`< 0.75`), zero matches, or conflicting multi-category hits.
3. **Human Review:** Reviewers can inspect predictions and save ground-truth labels in `event_classifications.human_reviewed_mode_id`.

### WHY
Running an LLM on **380,989 adverse events** on a student laptop would take days. Rules handle clear, repetitive phrasing (e.g., `"battery drained"`, `"alarm failed to sound"`) in milliseconds at zero cost, while the LLM handles nuanced, typo-ridden, or indirect narratives where rigid keywords fall short.

---

## 2. Proposed Failure-Mode Taxonomy

*Stored in the `failure_modes` table. Exact keywords will be refined after inspecting real Silver narratives in Phase 5.*

| Code | Name | Description / Typical Indicators |
|---|---|---|
| `POWER_BATTERY` | Power / Battery Failure | Battery drain, failure to charge, sudden shutdown, power loss |
| `SOFTWARE_FIRMWARE` | Software / Firmware Defect | Freeze, reboot loop, error code, firmware crash, wrong calculation |
| `SENSOR_ACCURACY` | Sensor / Measurement Error | Inaccurate reading, drift, calibration failure, false low/high value |
| `ALARM_ALERT` | Alarm / Notification Failure | Silent alarm, missed alert, delayed notification |
| `MECHANICAL_STRUCTURAL` | Mechanical / Physical Damage | Crack, fracture, broken clip/housing, detached part, leak |
| `ELECTRICAL_SHORT` | Electrical / Thermal Issue | Spark, overheating, burn, short circuit, shock |
| `CONNECTIVITY_COMM` | Connectivity / Communication | Bluetooth drop, signal loss, failed data transmission |
| `PACKAGING_LABELING` | Packaging / Labeling Defect | Missing label, damaged sterile barrier, wrong IFU |
| `USE_ERROR_OPERATOR` | Use / Operator Error | Misuse, setup error, wrong setting entered by user/clinician |
| `UNKNOWN_OTHER` | Unknown / Ambiguous | Insufficient detail, narrative missing, or outside taxonomy |

---

## 3. Classification Workflow Diagram

```mermaid
flowchart TD
    IN["Cleaned Narrative Text<br/>(from event_narratives)"] --> R["Stage 1: Keyword Rule Engine<br/>(ruleset v1.0)"]
    R --> S{"Single clear match<br/>& confidence >= 0.75?"}
    S -->|Yes| SAVE_R["Save to event_classifications<br/>method = 'rule'"]
    S -->|No / Conflict / Empty| L["Stage 2: Ollama LLM Classifier<br/>(structured JSON output)"]
    L --> V{"Valid taxonomy code<br/>returned?"}
    V -->|Yes| SAVE_L["Save to event_classifications<br/>method = 'llm' or 'hybrid'"]
    V -->|No / Parse Error| UNK["Assign UNKNOWN_OTHER<br/>confidence = 0.0, flag for review"]
    SAVE_R --> HR["Optional Human Review<br/>(Reviewer / Admin)"]
    SAVE_L --> HR
    UNK --> HR
    HR --> GT["Update human_reviewed_mode_id<br/>& reviewed_by_user_id"]
```

---

## 4. Confidence Scoring & Handling Ambiguity

| Scenario | Assigned Method | Confidence Logic |
|---|---|---|
| Multiple strong keywords from **one** category | `rule` | `0.85–0.95` based on matched distinct pattern count |
| Single weak keyword match | `rule` → escalated if `< 0.75` | `0.50–0.70` |
| Conflicting matches across 2+ categories | Escalate to `llm` (`hybrid`) | LLM selects primary mode with self-reported + schema-validated confidence |
| Narrative empty / `"N/A"` / `"no information"` | `rule` (short-circuit) | `UNKNOWN_OTHER`, confidence `0.00` (do **not** waste LLM call) |
| LLM returns invalid JSON or unknown code | Fallback | Retry once; else `UNKNOWN_OTHER`, confidence `0.00`, logged as parse failure |

---

## 5. Handling Class Imbalance

From Phase 1 research, **`FPA` accounts for 86.02% of all adverse events** (327,724 of 380,989), while **`JAK` has only 635 events (0.17%)**. Therefore:
- The **60+ manually labelled evaluation set** must use **stratified sampling** across all 5 product codes (not pure random sampling, which would contain ~52 FPA events and 0 JAK events).
- Report **macro-averaged precision, recall, and F1-score** alongside overall accuracy (target **≥ 75%**) so rare failure modes and small-volume devices are not hidden by `FPA` dominance.
