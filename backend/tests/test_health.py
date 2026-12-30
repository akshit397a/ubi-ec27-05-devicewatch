"""Phase 3 health, routing, and safety tests for the FastAPI foundation."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_check() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "devicewatch-backend"
    assert "X-Request-ID" in response.headers
    for forbidden in ("secret", "password", "database_url", "api_key"):
        assert forbidden not in str(body).lower()


def test_api_v1_health() -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["api_version"] == "v1"


def test_api_v1_status() -> None:
    response = client.get("/api/v1/status")
    assert response.status_code == 200
    assert response.json()["api_version"] == "v1"


def test_not_found_returns_standard_error_envelope() -> None:
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    body = response.json()
    assert "error" in body
    assert body["error"]["code"] == "HTTP_404"
    assert body["error"]["request_id"]


def test_settings_aliases_and_url_encoding() -> None:
    import pytest

    from app.core.config import Settings

    s = Settings(
        _env_file=None,
        ENVIRONMENT="staging",
        JWT_SECRET_KEY="a" * 40,
        JWT_ACCESS_TOKEN_EXPIRE_MINUTES=45,
        POSTGRES_DB="devicewatch",
        POSTGRES_USER="devicewatch_admin",
        POSTGRES_PASSWORD="admin@pass:word/with#chars",
        APP_DB_USER="devicewatch_app",
        APP_DB_PASSWORD="app@pass:word/with#chars",
        POSTGRES_HOST="db",
        POSTGRES_PORT=5432,
        DATABASE_URL=None,
    )
    assert s.effective_env == "staging"
    assert s.effective_secret_key == "a" * 40
    assert s.effective_token_expire_minutes == 45
    assert s.admin_database_url is not None
    assert "devicewatch_admin:admin%40pass%3Aword%2Fwith%23chars" in s.admin_database_url
    assert s.app_database_url is not None
    assert "devicewatch_app:app%40pass%3Aword%2Fwith%23chars" in s.app_database_url
    # Runtime URL prefers least-privilege app role over admin role
    assert s.effective_database_url == s.app_database_url
    assert s.require_app_database_url() == s.app_database_url

    # Missing APP_DB_PASSWORD must NOT fall back to admin or DATABASE_URL
    no_app_pw = Settings(
        _env_file=None,
        POSTGRES_USER="devicewatch_admin",
        POSTGRES_PASSWORD="admin_secret_password",
        DATABASE_URL="postgresql+psycopg://devicewatch_admin:admin_secret_password@db:5432/devicewatch",
        APP_DB_USER="devicewatch_app",
        APP_DB_PASSWORD=None,
    )
    assert no_app_pw.app_database_url is None
    assert no_app_pw.effective_database_url is None
    with pytest.raises(RuntimeError, match="APP_DB_USER and APP_DB_PASSWORD"):
        no_app_pw.require_app_database_url()

    with pytest.raises(ValueError, match="SECRET_KEY"):
        Settings(_env_file=None, ENVIRONMENT="production", CORS_ORIGINS="http://localhost:5173")

    with pytest.raises(ValueError, match="Wildcard CORS"):
        Settings(
            _env_file=None,
            APP_ENV="production",
            SECRET_KEY="b" * 40,
            CORS_ORIGINS="*",
        )

