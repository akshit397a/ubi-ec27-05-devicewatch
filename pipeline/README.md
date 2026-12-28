# DeviceWatch Data Pipeline

Implements the Bronze–Silver–Gold architecture documented in [docs/architecture/data_pipeline.md](../docs/architecture/data_pipeline.md):

- `bronze/` — openFDA raw JSON ingestion (windowed pagination, retry/backoff, manifests)
- `silver/` — validation, date standardization, nested array normalization, deduplication, quarantine
- `gold/` — analytics-ready monthly trends and summaries
- `classification/` — hybrid keyword rule engine + Ollama LLM fallback
- `embeddings/` — Sentence Transformers chunking & `pgvector` loader
