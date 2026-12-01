from __future__ import annotations

import pytest

from app.config import Settings


@pytest.fixture
def settings() -> Settings:
    return Settings(db_path=":memory:", llm_provider="none")


from app.store.db import connect
from app.store.deal_store import DealStore


@pytest.fixture
def store(settings) -> DealStore:
    return DealStore(connect(settings.db_path, settings.data_dir, settings.seed_dir))


from app.mocks.m365 import Directory


@pytest.fixture
def directory(store, settings) -> Directory:
    return Directory(store.conn, settings.seed_dir / "approvers.json")
