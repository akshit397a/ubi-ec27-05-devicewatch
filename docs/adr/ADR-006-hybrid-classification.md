# ADR-006: Select Hybrid Rule-Based and LLM Classification

- **Status:** Accepted (Phase 2)
- **Date:** 2026-12-24

## Context
Adverse-event narratives (`380,989` reports) must be categorized into standardized failure modes for trend analysis and surveillance dashboards.

## Problem
Pure keyword rules miss nuanced wording and typos, while running a local LLM over every single report is too slow and expensive on student hardware.

## Options Considered
1. **Keyword rules only** — fast and transparent, weak on ambiguous narratives.
2. **LLM only (Ollama)** — flexible, very slow across hundreds of thousands of rows.
3. **Hybrid (Keyword rules first + LLM fallback)** — combines speed with semantic flexibility.

## Decision
Use a **hybrid rule-based + LLM classification** strategy.

## Reasoning
Deterministic rules handle high-confidence, repetitive cases instantly, while Ollama is invoked only when rules are ambiguous, conflicting, or empty-confidence. Storing `classification_method` and `confidence_score` keeps every prediction transparent and auditable. No accuracy benchmark exists yet; Phase 5 will compare rules-only vs LLM-only vs hybrid on ≥ 60 stratified manually labelled narratives (target ≥ 75% accuracy).

## Advantages
- Dramatically lower compute time than LLM-only classification.
- Full traceability of matched rules or LLM version per record.
- Human review overrides feed future rule/prompt improvements.

## Disadvantages
- Two code paths (rules engine + LLM prompt parser) to maintain and test.
- Requires defining clear confidence thresholds.

## Consequences
- `event_classifications` stores `classification_method` (`rule`, `llm`, `hybrid`), `confidence_score`, `model_or_ruleset_version`, and optional `human_reviewed_mode_id`.
