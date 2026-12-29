"""Alembic migration environment (Phase 4 preparation — no migrations run yet).

Uses ONLY the admin database connection (`settings.admin_database_url`) so
schema migrations run under `devicewatch_admin`, never the runtime `devicewatch_app` role.
"""

from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context
from app.core.config import settings

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Populate metadata once SQLAlchemy ORM models are added in Phase 4
target_metadata = None


def _get_admin_url() -> str:
    url = settings.admin_database_url
    if not url:
        raise RuntimeError(
            "Admin database URL is not configured. Set ADMIN_DATABASE_URL or POSTGRES_* in .env."
        )
    return url


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    context.configure(
        url=_get_admin_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode using the admin DB role."""
    admin_url = _get_admin_url()
    # Escape '%' so configparser does not fail on URL-encoded passwords (e.g. %40)
    config.set_main_option("sqlalchemy.url", admin_url.replace("%", "%%"))

    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
