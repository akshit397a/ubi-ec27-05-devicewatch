"""Application configuration loaded from environment variables."""

from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

_REPO_ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    """Centralized settings for DeviceWatch backend.

    Strict database separation:
      - `admin_database_url`: Alembic migrations & controlled admin tasks ONLY.
      - `app_database_url`: FastAPI least-privilege runtime (`devicewatch_app`).
      - `effective_database_url`: Strictly returns `app_database_url` — NEVER
        falls back to `DATABASE_URL` or admin/bootstrap credentials.
    """

    model_config = SettingsConfigDict(
        env_file=(".env", str(_REPO_ROOT_ENV)),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    # Application
    app_env: str | None = Field(default=None, alias="APP_ENV")
    app_name: str = Field(default="DeviceWatch API", alias="APP_NAME")
    app_version: str = Field(default="0.1.0", alias="APP_VERSION")
    environment: str | None = Field(default=None, alias="ENVIRONMENT")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    # Backend server & security
    backend_host: str = Field(default="0.0.0.0", alias="BACKEND_HOST")
    backend_port: int = Field(default=8000, alias="BACKEND_PORT")
    secret_key: str | None = Field(default=None, alias="SECRET_KEY")
    jwt_secret_key: str | None = Field(default=None, alias="JWT_SECRET_KEY")
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    access_token_expire_minutes: int | None = Field(
        default=None,
        alias="ACCESS_TOKEN_EXPIRE_MINUTES",
    )
    jwt_access_token_expire_minutes: int | None = Field(
        default=None,
        alias="JWT_ACCESS_TOKEN_EXPIRE_MINUTES",
    )
    cors_origins: str = Field(default="http://localhost:5173", alias="CORS_ORIGINS")

    # Database — shared target
    postgres_db: str = Field(default="devicewatch", alias="POSTGRES_DB")
    postgres_host: str = Field(default="localhost", alias="POSTGRES_HOST")
    postgres_port: int = Field(default=5432, alias="POSTGRES_PORT")

    # Database — admin role (Alembic migrations & maintenance ONLY)
    admin_database_url_override: str | None = Field(default=None, alias="ADMIN_DATABASE_URL")
    postgres_user: str = Field(default="devicewatch_admin", alias="POSTGRES_USER")
    postgres_password: str | None = Field(default=None, alias="POSTGRES_PASSWORD")

    # Database — runtime least-privilege role (FastAPI application ONLY)
    app_database_url_override: str | None = Field(default=None, alias="APP_DATABASE_URL")
    app_db_user: str = Field(default="devicewatch_app", alias="APP_DB_USER")
    app_db_password: str | None = Field(default=None, alias="APP_DB_PASSWORD")

    # Optional future-phase integrations & openFDA ingestion settings
    openfda_api_key: str | None = Field(default=None, alias="OPENFDA_API_KEY")
    openfda_base_url: str = Field(default="https://api.fda.gov", alias="OPENFDA_BASE_URL")
    openfda_request_timeout: float = Field(default=30.0, alias="OPENFDA_REQUEST_TIMEOUT")
    openfda_max_retries: int = Field(default=5, alias="OPENFDA_MAX_RETRIES")
    openfda_batch_size: int = Field(default=100, alias="OPENFDA_BATCH_SIZE")
    openfda_date_window_days: int = Field(default=30, alias="OPENFDA_DATE_WINDOW_DAYS")
    ollama_base_url: str = Field(default="http://localhost:11434", alias="OLLAMA_BASE_URL")
    ollama_model: str = Field(default="llama3.1:8b", alias="OLLAMA_MODEL")
    embedding_model: str = Field(default="all-MiniLM-L6-v2", alias="EMBEDDING_MODEL")

    def _build_pg_url(self, username: str, password: str) -> str:
        return URL.create(
            drivername="postgresql+psycopg",
            username=username,
            password=password,
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        ).render_as_string(hide_password=False)

    @property
    def effective_env(self) -> str:
        """Normalized active environment name."""
        return (self.app_env or self.environment or "development").strip().lower()

    @property
    def effective_secret_key(self) -> str:
        """Returns SECRET_KEY, falling back to JWT_SECRET_KEY, then dev-only default."""
        configured = self.secret_key or self.jwt_secret_key
        if configured:
            return configured
        return "dev-only-change-in-env"

    @property
    def effective_token_expire_minutes(self) -> int:
        """Returns ACCESS_TOKEN_EXPIRE_MINUTES, falling back to legacy alias or 60."""
        if self.access_token_expire_minutes is not None:
            return self.access_token_expire_minutes
        if self.jwt_access_token_expire_minutes is not None:
            return self.jwt_access_token_expire_minutes
        return 60

    @property
    def admin_database_url(self) -> str | None:
        """URL-encoded SQLAlchemy DSN for Alembic migrations / admin tasks only."""
        if self.admin_database_url_override:
            return self.admin_database_url_override
        if not self.postgres_password:
            return None
        return self._build_pg_url(self.postgres_user, self.postgres_password)

    @property
    def app_database_url(self) -> str | None:
        """URL-encoded SQLAlchemy DSN for FastAPI least-privilege runtime role."""
        if self.app_database_url_override:
            return self.app_database_url_override
        if not self.app_db_password:
            return None
        return self._build_pg_url(self.app_db_user, self.app_db_password)

    @property
    def effective_database_url(self) -> str | None:
        """Strictly returns runtime `app_database_url` (NO admin or DATABASE_URL fallback)."""
        return self.app_database_url

    def require_app_database_url(self) -> str:
        """Return runtime DB URL or raise a safe error without exposing secrets."""
        url = self.app_database_url
        if not url:
            raise RuntimeError(
                "Runtime database credentials are not configured. "
                "Set APP_DB_USER and APP_DB_PASSWORD (or APP_DATABASE_URL). "
                "FastAPI will never fall back to admin credentials."
            )
        return url

    @property
    def cors_origins_list(self) -> list[str]:
        """Parsed list of allowed CORS origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @model_validator(mode="after")
    def validate_production_safety(self) -> "Settings":
        """Block unsafe defaults when running in production."""
        if self.effective_env == "production":
            if "*" in self.cors_origins_list:
                raise ValueError("Wildcard CORS origin '*' is not permitted in production.")
            if (
                not (self.secret_key or self.jwt_secret_key)
                or self.effective_secret_key.startswith(("dev-only", "replace_with_"))
                or len(self.effective_secret_key) < 32
            ):
                raise ValueError("SECRET_KEY must be a random string of >= 32 chars in production.")
        return self


settings = Settings()
