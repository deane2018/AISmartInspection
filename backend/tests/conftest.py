import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

DB_PATH = Path(__file__).parent / ".test-inspection.db"
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{DB_PATH.as_posix()}"
os.environ["APP_ENV"] = "test"
os.environ["AUTO_CREATE_TABLES"] = "true"
os.environ["AUTO_SEED"] = "true"
os.environ["EMBEDDED_SCHEDULER"] = "false"
os.environ["EMBEDDED_WORKER"] = "false"
os.environ["INTEGRATION_MOCK_MODE"] = "true"
os.environ["JWT_SECRET"] = "test-only-secret-with-at-least-32-characters"
os.environ["INITIAL_ADMIN_PASSWORD"] = "ChangeMe123!"

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    if DB_PATH.exists():
        DB_PATH.unlink()
    with TestClient(app) as test_client:
        yield test_client
    if DB_PATH.exists():
        DB_PATH.unlink()


@pytest.fixture
def admin_headers(client: TestClient) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "ChangeMe123!"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}

