"""
Test isolation: set env before any ``app`` import so SQLAlchemy binds to a dedicated SQLite file
and the background scheduler thread is disabled.
"""
from __future__ import annotations

import os
import uuid
from pathlib import Path

_root = Path(__file__).resolve().parent.parent
_test_db = _root / "test_api.db"

os.environ["DATABASE_URL"] = f"sqlite:///{_test_db.as_posix()}"
os.environ["SCHEDULER_ENABLED"] = "false"
os.environ["SECRET_KEY"] = "pytest-secret-key-not-for-production"
os.environ["BOOTSTRAP_ADMIN_EMAIL"] = "admin@example.com"
os.environ["BOOTSTRAP_ADMIN_PASSWORD"] = "AdminPass123"

if _test_db.exists():
    try:
        _test_db.unlink()
    except OSError:
        pass

from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402

Base.metadata.create_all(bind=engine)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture
def client() -> TestClient:
    with TestClient(app) as c:
        yield c


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def admin_token(client: TestClient) -> str:
    r = client.post(
        "/auth/login",
        data={"username": "admin@example.com", "password": "AdminPass123"},
    )
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.fixture
def user_token(client: TestClient) -> str:
    email = f"user_{uuid.uuid4().hex[:10]}@example.com"
    password = "UserPass1234"
    r = client.post("/auth/register", json={"email": email, "password": password})
    assert r.status_code == 201, r.text
    r = client.post("/auth/login", data={"username": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]
