# ADR-008: Select LangGraph for Surveillance Agent Orchestration

- **Status:** Accepted (Phase 2)
- **Date:** 2026-12-24

## Context
DeviceWatch generates structured surveillance briefings by combining monthly trends (`get_trend`), recalls (`get_recalls`), and narrative evidence (`search_narratives`), then saving a draft (`save_briefing_draft`).

## Problem
A single monolithic LLM prompt cannot reliably decide when to query SQL vs vector search vs validate citations, while an unconstrained autonomous agent loop risks unpredictable behavior or runaway tool calls.

## Options Considered
1. **Single prompt chain** — rigid, hard to handle validation/retries cleanly.
2. **Unconstrained ReAct loop** — harder to debug, less predictable tool ordering.
3. **LangGraph (`StateGraph`)** — explicit typed state, deterministic node flow, bounded retries, scoped tools.

## Decision
Use **LangGraph** with 4 scoped tools.

## Reasoning
LangGraph models our briefing workflow as a clear, inspectable graph with explicit state transitions and a bounded retry check for citation completeness — ideal for a regulated-domain student project where explainability matters.

## Advantages
- Clear node-by-node execution flow and typed state.
- Easy to enforce that only `save_briefing_draft` writes to the DB.
- Integrates naturally with existing LangChain components.

## Disadvantages
- Adds a framework dependency (`langgraph`) with a small learning curve.
- Slightly more boilerplate than a plain Python function for linear steps.

## Consequences
- Agent logic lives in `backend/app/services/agent_service.py` (Phase 9) following [agent_design.md](../ai-ml/agent_design.md).
