# Ingestion Execution Guide (CLI)

Run from `D:\DeviceWatch\backend` with `APP_DB_USER` and `APP_DB_PASSWORD` configured in `D:\DeviceWatch\.env` (add `OPENFDA_API_KEY` for large backfills). On the host against Docker PostgreSQL, set `$env:POSTGRES_HOST = "127.0.0.1"`.

```powershell
$env:POSTGRES_HOST = "127.0.0.1"
cd D:\DeviceWatch\backend

# Controlled smoke test (5 records)
..\.venv\Scripts\python.exe -m app.pipeline ingest --source recalls --product-code JAK --start 2024-01-01 --end 2024-12-31 --max-records 5
..\.venv\Scripts\python.exe -m app.pipeline ingest --source adverse_events --product-code JAK --start 2024-01-01 --end 2024-12-31 --max-records 5

# Full product-code backfill (recalls / events / both)
..\.venv\Scripts\python.exe -m app.pipeline ingest --source recalls --product-code FPA
..\.venv\Scripts\python.exe -m app.pipeline ingest --source adverse_events --product-code FPA --window-days 14 --batch-size 100
..\.venv\Scripts\python.exe -m app.pipeline ingest --source all --all-product-codes

# Incremental run (starts 7 days before latest completed window_end)
..\.venv\Scripts\python.exe -m app.pipeline ingest --source all --all-product-codes --incremental

# Resume or retry failed/partial runs
..\.venv\Scripts\python.exe -m app.pipeline resume --run-id <RUN_ID>
..\.venv\Scripts\python.exe -m app.pipeline retry-failed --source all
```

> **Note:** Never run ingestion with admin/bootstrap DB credentials — the CLI uses `get_runtime_engine()` (`devicewatch_app`) exclusively.
