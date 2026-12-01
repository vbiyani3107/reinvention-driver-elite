from __future__ import annotations

import sqlite3

import pytest

from app.orchestrator.conversation.catalogue import Catalogue
from tests.conversation.fakes import Clock, FakeAudit, FakeDeals, FakeEngine


@pytest.fixture
def catalogue() -> Catalogue:
    return Catalogue.load()


@pytest.fixture
def deals() -> FakeDeals:
    return FakeDeals()


@pytest.fixture
def engine() -> FakeEngine:
    return FakeEngine()


@pytest.fixture
def audit() -> FakeAudit:
    return FakeAudit()


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def make_service(catalogue, deals, engine, audit, clock):
    """Build a ConversationService on an in-memory database. Pass model= for model mode, engine= for a fresh engine."""
    from app.orchestrator.conversation.service import SCHEMA, ConversationService, StateStore
    from app.orchestrator.conversation.understand import KeywordUnderstander, ModelUnderstander

    def make(model=None, engine_=None):
        conn = sqlite3.connect(":memory:")
        conn.execute(SCHEMA)
        keywords = KeywordUnderstander(catalogue)
        understander = ModelUnderstander(model, catalogue, keywords) if model else keywords
        return ConversationService(engine=engine_ or engine, deals=deals, audit=audit, states=StateStore(conn, clock),
                                   catalogue=catalogue, understander=understander, now=clock)
    return make


@pytest.fixture
def service(make_service):
    return make_service()
