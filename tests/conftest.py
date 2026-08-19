"""Test fixtures.

The suite runs against an in-memory SQLite database so the tests need no
PostgreSQL server. The environment is configured *before* the application is
imported, because the engine is created at import time.
"""

import os
from collections.abc import Generator

import pytest

os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"
os.environ["BASE_URL"] = "http://testserver"

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app import database  # noqa: E402
from app.database import Base  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    """Yield a TestClient bound to a fresh in-memory database."""
    # StaticPool keeps every session on the same in-memory connection.
    engine = database.create_engine(
        os.environ["DATABASE_URL"],
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    database.SessionLocal.configure(bind=engine)
    Base.metadata.create_all(bind=engine)

    with TestClient(app) as test_client:
        yield test_client

    Base.metadata.drop_all(bind=engine)
