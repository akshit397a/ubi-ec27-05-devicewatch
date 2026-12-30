"""Runtime SQLAlchemy engine and session management (least-privilege only).

Always uses `settings.require_app_database_url()` (`devicewatch_app`).
Never falls back to `DATABASE_URL` or admin/bootstrap credentials, and never
logs connection strings or passwords.
"""

from collections.abc import Generator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def get_runtime_engine() -> Engine:
    """Lazily create the runtime SQLAlchemy engine using `devicewatch_app` credentials."""
    global _engine, _session_factory
    if _engine is None:
        dsn = settings.require_app_database_url()
        _engine = create_engine(
            dsn,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10,
            pool_recycle=1800,
            connect_args={"connect_timeout": 5},
        )
        _session_factory = sessionmaker(
            bind=_engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )
    return _engine


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a runtime DB session with safe rollback/close."""
    if _session_factory is None:
        get_runtime_engine()
    assert _session_factory is not None
    session = _session_factory()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
