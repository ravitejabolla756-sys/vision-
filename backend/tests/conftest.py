from __future__ import annotations

import os
from collections.abc import Generator

os.environ.setdefault("VISIONGUARD_ENV", "development")
os.environ.setdefault("BACKEND_DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("BACKEND_REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("BACKEND_OBJECT_STORAGE_ENDPOINT", "http://localhost:9000")
os.environ.setdefault("BACKEND_OBJECT_STORAGE_ACCESS_KEY", "visionguardminio")
os.environ.setdefault("BACKEND_OBJECT_STORAGE_SECRET_KEY", "visionguardminiosecret")
os.environ.setdefault("BACKEND_OBJECT_STORAGE_BUCKET", "visionguard-local")
os.environ.setdefault("BACKEND_DEV_RESET_ALLOWED", "true")
os.environ.setdefault("BACKEND_SEED_OWNER_EMAIL", "owner@demo.visionguard.local")
os.environ.setdefault(
    "BACKEND_AUTH_SECRET_KEY",
    "local-test-auth-secret-key-which-is-at-least-thirty-two-bytes",
)
os.environ.setdefault("NEXT_PUBLIC_APP_URL", "http://localhost:3000")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import reset_settings_cache
from app.db import Base
from app.db.session import get_engine, reset_engine_cache
from app.main import app


@pytest.fixture(autouse=True)
def reset_backend_state() -> Generator[None, None, None]:
    reset_settings_cache()
    reset_engine_cache()
    yield
    reset_settings_cache()
    reset_engine_cache()


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    session = factory()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture
def app_schema() -> Generator[None, None, None]:
    engine = get_engine()
    Base.metadata.create_all(engine)
    try:
        yield
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()
