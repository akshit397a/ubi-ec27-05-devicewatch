# Database Deployment & Recovery Guide (PostgreSQL 16 + pgvector)

> **Environment:** Docker Compose (`devicewatch-db` with persistent named volume `devicewatch_pgdata`)

## 1. Initial Deployment Order (Admin / Bootstrap Role)

1. Confirm `devicewatch-db` is healthy: `docker compose ps`
2. Apply initial Alembic migration (single source of truth `docs/database/schema.sql`):
   ```powershell
   $env:POSTGRES_HOST = "127.0.0.1"
   .\.venv\Scripts\alembic.exe -c backend\alembic.ini upgrade head
   ```
3. Seed reference data (idempotent):
   ```powershell
   Get-Content docs\database\seed.sql -Raw | docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1'
   ```
4. Apply least-privilege role & grants script (idempotent; never resets passwords):
   ```powershell
   Get-Content docs\database\roles.sql -Raw | docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1'
   ```
5. Set `devicewatch_app` password interactively inside `psql` (never commit to Git):
   ```powershell
   docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
   # Inside psql: \password devicewatch_app
   ```
6. Add `APP_DB_USER=devicewatch_app` and `APP_DB_PASSWORD=<password>` to local `.env`, then restart `backend`.

## 2. Backup & Restore

```powershell
# Logical backup (save on D:\)
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' > D:\DevBackups\devicewatch_backup.dump

# Restore into a target DB (ONLY after verifying target)
Get-Content D:\DevBackups\devicewatch_backup.dump -AsByteStream | docker compose exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --no-acl'
```

## 3. Safety Rules

- **Never** run `docker compose down -v` routinely — it destroys `devicewatch_pgdata`.
- `alembic downgrade` on `0001_initial_schema` drops all 14 tables and is for **isolated test databases only**.
- Every future Alembic migration must explicitly grant the minimum required privileges on any new table or sequence to `devicewatch_app`.
